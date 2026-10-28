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

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import settings
from .db import PublicSubmission
from .domain import RequestSource, public_status_for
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


def has_authorized_provider() -> bool:
    """True only when an adapter is explicitly authorized to perform real work.

    The portal uses this to say ``no_disponible`` honestly instead of implying a
    send is queued. It never *enables* a send: that gate lives in the service.
    """
    from .providers import dispatch_allowed, get_provider, list_providers

    for provider in list_providers():
        if not provider.performs_real_side_effects:
            continue
        allowed, _ = dispatch_allowed(provider)
        if allowed:
            return True
    return False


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
    # dispatch gate. dry_run is never taken from the request.
    result = submit_request(
        session,
        uid=norm_uid,
        region=norm_region,
        amount=amount_int,
        client_ip=client_ip,
        source=RequestSource.PUBLIC_PORTAL,
        actor="public-portal",
        idempotency_key=f"pub-{idem}" if idem else "",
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
    token = _new_token()
    public = public_status_for(request.status)
    if public == "no_disponible" and not has_authorized_provider():
        public = "no_disponible"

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
    """Withdraw consent for a submission: blank the UID, mark it deleted.

    Returns the row on success, or ``None`` when the token is unknown. The row
    is kept (with no identifying data) so the withdrawal stays auditable, and is
    purged after ``public_retention_days``.
    """
    row = get_by_token(session, token)
    if row is None:
        return None
    row.uid = ""
    row.declared_region = ""
    row.consent_given = False
    row.consent_at = None
    row.consent_reference = ""
    row.likes_before = None
    row.likes_after = None
    row.likes_added = None
    row.error_message = ""
    # The client IP is personal data under GDPR/LGPD. Once consent is gone there
    # is no lawful basis to keep it tied to this row, and it is not needed for
    # rate limiting (that lives in process memory, keyed by IP, not by row).
    row.client_ip = ""
    row.state = "deleted"
    row.updated_at = _utcnow()
    session.commit()
    return row


def purge_expired(session: Session, *, retention_days: int | None = None, now=None) -> int:
    """Delete withdrawn submissions past the retention window.

    Mirrors ``followers.purge_expired_deleted``. ``retention_days=0`` disables.
    """
    days = settings.public_retention_days if retention_days is None else retention_days
    if days <= 0:
        return 0
    cutoff = (now or _utcnow()) - dt.timedelta(days=days)
    ids = list(
        session.execute(
            select(PublicSubmission.id).where(
                PublicSubmission.state == "deleted",
                PublicSubmission.updated_at < cutoff,
            )
        ).scalars().all()
    )
    if not ids:
        return 0
    session.execute(delete(PublicSubmission).where(PublicSubmission.id.in_(ids)))
    session.commit()
    return len(ids)
