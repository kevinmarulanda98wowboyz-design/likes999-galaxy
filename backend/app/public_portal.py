"""Public portal service: submissions addressed by an opaque tracking token.

Threat model
------------
The portal is unauthenticated. Anyone can create a submission, and anyone who
holds a tracking token can read exactly that submission. The design assumes an
attacker who:

* knows a valid UID and wants to read someone else's history;
* tries to enumerate ids (``/status/1``, ``/status/2``, ...);
* tries to guess tokens;
* tries to make the system dispatch a real like.

Countermeasures
---------------
* **No sequential ids are ever exposed.** Lookup is by token only.
* **Tokens are 256-bit random and only their SHA-256 is stored.** A database
  leak does not yield usable tokens, and the plaintext token is shown once.
* **Lookups are constant-work and constant-response.** A missing token and a
  deleted one both return the same "not found" outcome, so the response does not
  reveal whether a token ever existed.
* **Real dispatch stays blocked.** This service only ever calls
  ``submit_request``, which enforces the Phase-3 authorization gate. There is no
  parameter here that can flip it to a real send.
* **Consent is explicit and revocable.** Withdrawal blanks the UID immediately.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import privacy
from .config import settings
from .db import LikeRequest, PublicSubmission
from .domain import RequestSource, RequestStatus, public_status_for
from .service import submit_request
from .validation import ValidationError, normalize_region, normalize_uid

#: Bytes of entropy in a tracking token (32 bytes -> 43 urlsafe chars).
TOKEN_BYTES = 32

#: Public statuses that count as "nothing was sent", used by the portal copy.
NOTHING_SENT = ("no_disponible", "rechazada", "error")


class PublicError(Exception):
    """A client-facing error with a stable code."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def _rejection_status(code: str) -> int:
    """HTTP status that faithfully reflects a rejection reason.

    A limit or cooldown is ``429``, a repeated idempotency key is ``409``, a
    missing authorized provider is ``503``; anything else is a plain ``400``.
    """
    if code in {
        "duplicado_en_espera",
        "limite_uid",
        "limite_ip",
        "limite_global",
        "TARGET_COOLDOWN_ACTIVE",
    }:
        return 429
    if code == "idempotencia_duplicada":
        return 409
    if code in {"proveedor_no_autorizado", "proveedor_no_configurado"}:
        return 503
    return 400


def count_delivered_last_24h(session: Session, *, now: dt.datetime | None = None) -> int:
    """Likes de solicitudes **confirmadas** en las ultimas 24 h (todas las cuentas).

    Es una cifra de presentacion para ``/planes``: solo cuenta lo verificado
    (``confirmado``), nunca lo aceptado ni lo simulado. Un 0 se muestra como 0.
    """
    moment = now or dt.datetime.now(dt.timezone.utc)
    cutoff = moment - dt.timedelta(hours=24)
    total = session.execute(
        select(func.coalesce(func.sum(LikeRequest.likes_added), 0)).where(
            LikeRequest.status == RequestStatus.CONFIRMADO.value,
            LikeRequest.updated_at >= cutoff,
        )
    ).scalar_one()
    return int(total or 0)


def has_authorized_provider() -> bool:
    """True only when a provider contract is registered and current.

    Un solo gate: ``provider_authorization.any_valid()``. Un adaptador que se
    declare autorizado no basta, y un contrato registrado no despacha nada por
    si solo. El portal usa esto para decir ``no_disponible`` con honestidad.
    """
    try:
        from .provider_authorization import any_valid

        ok, _ = any_valid()
    except ImportError:
        # El portal minimo (Termux) no lleva el registro de proveedores: sin
        # registro no hay contrato verificable, asi que no hay proveedor.
        return False
    return ok


def count_accepted_today(session: Session, uid: str, *, now=None) -> int:
    """Accepted submissions for ``uid`` in the rolling 24 h window.

    Counts the *portal* rows (the participant's own view of "today"), including
    the one just created. Only ``active`` rows count: a withdrawn submission was
    erased, so it must not inflate the figure. This is a presentation count — the
    enforcing limit still lives in :func:`app.service._check_limits`.
    """
    if not uid:
        return 0
    moment = now or _utcnow()
    cutoff = moment - dt.timedelta(hours=24)
    count = session.execute(
        select(func.count(PublicSubmission.id)).where(
            PublicSubmission.uid == uid,
            PublicSubmission.state == "active",
            PublicSubmission.created_at >= cutoff,
        )
    ).scalar()
    return int(count or 0)


def create_submission(
    session: Session,
    *,
    uid: object,
    region: object,
    consent: object,
    amount: object = 0,
    client_ip: str = "",
    idempotency_key: str = "",
) -> tuple[PublicSubmission, str]:
    """Create a submission and return ``(row, plaintext_token)``.

    The plaintext token is returned exactly once and never persisted.
    """
    if consent is not True:
        # Strict: only the boolean literal True. Anything else is absent consent.
        raise PublicError(
            "consentimiento_requerido",
            "Se requiere consentimiento explicito para registrar la solicitud.",
            400,
        )

    try:
        norm_uid = normalize_uid(uid)
        norm_region = normalize_region(region)
    except ValidationError as exc:
        raise PublicError(exc.code, exc.message, 400)

    amount_int = 0
    if amount not in (None, "", 0):
        try:
            amount_int = int(amount)
        except (TypeError, ValueError):
            raise PublicError("cantidad_invalida", "La cantidad debe ser un entero.", 400)
        if amount_int < 0 or amount_int > 1000:
            raise PublicError("cantidad_invalida", "La cantidad debe estar entre 0 y 1000.", 400)

    # Idempotency: a repeated key returns the existing submission untouched, so
    # a retry cannot create a second request. The token is NOT returned again
    # (we cannot: only its hash is stored); the caller must keep the first one.
    idem = str(idempotency_key or "").strip()[:64]
    if idem:
        prior = session.execute(
            select(PublicSubmission).where(
                PublicSubmission.consent_reference == f"idem:{idem}"
            )
        ).scalars().first()
        if prior is not None:
            raise PublicError(
                "idempotencia_duplicada",
                "Ya existe una solicitud con esta clave. Conserva el token original.",
                409,
            )

    # Run the real pipeline. It validates again, applies limits and enforces the
    # dispatch gate. dry_run is never taken from the request. The strict 24 h
    # per-UID cooldown is passed explicitly: the public route advertises it, so
    # it must actually be enforced here and not only by the shorter dedup window.
    result = submit_request(
        session,
        uid=norm_uid,
        region=norm_region,
        amount=amount_int,
        client_ip=client_ip,
        source=RequestSource.PUBLIC_PORTAL,
        actor="public-portal",
        idempotency_key=f"pub-{idem}" if idem else "",
        uid_cooldown_seconds=settings.target_cooldown_seconds,
    )

    request = result.request
    # The pre-check above races under concurrency: two callers can both pass it
    # and reach submit_request, where the lock collapses the second one. Mirror
    # that outcome here so a retry never yields a second public row.
    if result.rejection_code == "idempotencia_duplicada":
        raise PublicError(
            "idempotencia_duplicada",
            "Ya existe una solicitud con esta clave. Conserva el token original.",
            409,
        )
    # A rejected submission is not a success. It must not create a portal row
    # (which would keep the UID and IP alive outside any withdrawal) and must not
    # mint a tracking token for a request that was never accepted.
    if not result.accepted:
        raise PublicError(
            result.rejection_code or "solicitud_rechazada",
            result.rejection_message or "La solicitud no fue aceptada.",
            _rejection_status(result.rejection_code),
        )

    token = _new_token()
    public = public_status_for(request.status)

    row = PublicSubmission(
        token_hash=_hash_token(token),
        uid=norm_uid,
        declared_region=norm_region,
        status=public,
        requested_amount=amount_int,
        provider=request.provider,
        provider_outcome=request.provider_outcome,
        verification_outcome=request.verification_outcome,
        likes_before=request.likes_before,
        likes_after=request.likes_after,
        likes_added=request.likes_added,
        error_code=request.error_code,
        error_message=request.error_message,
        request_id=request.id,
        consent_given=True,
        consent_at=_utcnow(),
        consent_reference=f"idem:{idem}" if idem else "",
        client_ip=client_ip,
    )
    session.add(row)
    session.commit()
    return row, token


def get_by_token(session: Session, token: str) -> PublicSubmission | None:
    """Look up a submission by tracking token.

    Returns ``None`` for an unknown token, an empty token, or a withdrawn one.
    The caller cannot tell these apart, which is the point.
    """
    if not token or not isinstance(token, str):
        return None
    token = token.strip()
    # Reject anything that is not plausibly a token, before touching the DB.
    if not (16 <= len(token) <= 128):
        return None
    row = session.execute(
        select(PublicSubmission).where(
            PublicSubmission.token_hash == _hash_token(token)
        )
    ).scalars().first()
    if row is None or row.state == "deleted":
        return None
    return row


def withdraw(session: Session, token: str) -> PublicSubmission | None:
    """Withdraw consent: erase every personal field tied to this submission.

    Delegates to :func:`app.privacy.erase_submission`, which clears the portal
    row *and* the internal request row *and* any linked counter reading, as one
    transaction. Returns the row on success, or ``None`` when the token is
    unknown. Idempotent: a repeated withdrawal leaves the same erased state.
    """
    row = get_by_token(session, token)
    if row is None:
        return None
    privacy.erase_submission(session, row)
    session.commit()
    return row


def purge_expired(session: Session, *, retention_days: int | None = None, now=None) -> int:
    """Delete portal submissions past the retention window.

    Thin wrapper over :func:`app.privacy.purge_public_submissions` so the portal
    keeps one retention rule, defined in one place. ``retention_days=0`` disables.
    """
    return privacy.purge_public_submissions(
        session, retention_days=retention_days, now=now
    )
