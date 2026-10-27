"""FOLLOWER LAB: voluntary participant registry.

Design posture
--------------
* **Consent is required and revocable.** A record cannot be created without an
  explicit ``consent`` flag; withdrawal sets the record to ``deleted`` and
  clears the consent fields, and the row is then hidden from every listing.
* **Minimum data.** The only identifier kept is the public in-game UID. No
  password, cookie, session or personal data is requested or stored.
* **Declared vs verified region are different things.** The user's declaration
  is never promoted to a verified region by inference.
* **No guessing regions.** A region must come from the allowlist; the service
  never fills one in.
* **Bounded queries.** Every listing is paginated and capped, with an optional
  filter, so a large table cannot be walked in one request.
* **Retention is bounded.** Withdrawal clears every identifying field at once.
  The residual ``deleted`` row is kept only to make the withdrawal auditable,
  and only for ``settings.follower_retention_days``; after that
  :func:`purge_expired_deleted` removes the row and its events for good.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import Follower, FollowerEvent
from .validation import ValidationError, normalize_region, normalize_uid

#: Hard ceiling on page size, independent of what a client asks for.
MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 25

#: Allowed states.
STATES = ("active", "paused", "deleted")


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class FollowerError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class FollowerPage:
    items: list[Follower]
    total: int
    page: int
    page_size: int

    def to_dict(self) -> dict:
        return {
            "items": [f.to_dict() for f in self.items],
            "total": self.total,
            "page": self.page,
            "page_size": self.page_size,
            "pages": (self.total + self.page_size - 1) // self.page_size if self.page_size else 0,
        }


def _event(session: Session, follower: Follower, kind: str, detail: str = "") -> None:
    session.add(FollowerEvent(follower_id=follower.id, kind=kind, detail=detail))


def _clamp_page(page: object, page_size: object) -> tuple[int, int]:
    try:
        p = int(page)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        p = 1
    try:
        size = int(page_size)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        size = DEFAULT_PAGE_SIZE
    p = max(1, p)
    size = max(1, min(MAX_PAGE_SIZE, size))
    return p, size


def register_follower(
    session: Session,
    *,
    uid: object,
    region: object,
    consent: object,
    nickname: object = "",
    consent_reference: str = "",
    actor: str = "",
) -> Follower:
    """Create a follower record.

    Raises :class:`FollowerError` for anything that should be a clean 4xx:
    missing consent, bad UID, unsupported region, or a duplicate.
    """
    if consent is not True:
        # Accept only an explicit boolean True; "yes"/1 are not consent.
        raise FollowerError(
            "consentimiento_requerido",
            "Se requiere consentimiento explicito para registrar un seguidor.",
        )

    try:
        norm_uid = normalize_uid(uid)
    except ValidationError as exc:
        raise FollowerError(exc.code, exc.message)

    try:
        norm_region = normalize_region(region)
    except ValidationError as exc:
        raise FollowerError(exc.code, exc.message)

    # Deduplicate on (uid, declared_region), ignoring deleted records so a
    # withdrawn participant can register again later if they wish.
    existing = session.execute(
        select(Follower).where(
            Follower.uid == norm_uid,
            Follower.declared_region == norm_region,
            Follower.state != "deleted",
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise FollowerError(
            "seguidor_duplicado",
            f"Ya existe un seguidor activo con UID {norm_uid} en la region {norm_region}.",
        )

    follower = Follower(
        uid=norm_uid,
        declared_region=norm_region,
        nickname=str(nickname or "")[:64],
        state="active",
        consent_given=True,
        consent_at=_utcnow(),
        consent_reference=str(consent_reference or "")[:64],
        validation_state="pendiente",
    )
    session.add(follower)
    try:
        session.flush()
    except IntegrityError:
        # The partial unique index caught a concurrent insert that the
        # read-then-write check above could not see. Report it the same way as
        # the sequential duplicate so callers see one behaviour.
        session.rollback()
        raise FollowerError(
            "seguidor_duplicado",
            f"Ya existe un seguidor activo con UID {norm_uid} en la region {norm_region}.",
        )
    _event(session, follower, "registrado", f"region declarada {norm_region}")
    session.commit()
    return follower


def get_follower(session: Session, follower_id: int) -> Follower | None:
    return session.get(Follower, follower_id)


def validate_uid(
    session: Session,
    follower: Follower,
    *,
    resolver=None,
) -> Follower:
    """Try to validate a follower's UID against the active read-only resolver.

    Honesty rules
    -------------
    * Only a resolver that declares ``is_authoritative`` may produce the
      definitive states ``validado`` or ``no_encontrado``. The offline test
      catalog is not authoritative, so it can never claim that a real UID does
      not exist.
    * A non-authoritative resolver leaves the state at ``pendiente``.
    * An ambiguous or inconclusive answer is never treated as valid.
    * A malformed UID is ``invalido`` regardless of any resolver: that is a
      pure syntax judgement, not a claim about the game servers.
    * ``verified_region`` is only set when the resolver returns a single
      confirmed region *and* it is authoritative. It is never guessed.
    """
    from .providers import active_resolver

    resolver = resolver or active_resolver()

    try:
        normalize_uid(follower.uid)
    except ValidationError as exc:
        follower.validation_state = "invalido"
        follower.validation_detail = exc.message
        follower.updated_at = _utcnow()
        _event(session, follower, "validacion", f"invalido: {exc.code}")
        session.commit()
        return follower

    result = resolver.resolve(follower.uid)

    if getattr(result, "status", None) is None:
        state, detail = "pendiente", "El resolver no devolvio un estado."
    else:
        status_value = result.status.value
        if status_value == "resuelta":
            if resolver.is_authoritative:
                state, detail = "validado", f"Confirmado por {result.source or resolver.key}."
                if result.region:
                    follower.verified_region = result.region
            else:
                state, detail = (
                    "pendiente",
                    "Perfil encontrado, pero el resolver activo no es una fuente "
                    "autorizada; no se marca como validado.",
                )
        elif status_value == "no_encontrado":
            if resolver.is_authoritative:
                state, detail = "no_encontrado", "La fuente autorizada no lo encontro."
            else:
                state, detail = (
                    "pendiente",
                    "El resolver activo no es autorizado: 'no encontrado' no se "
                    "puede afirmar sobre un UID real.",
                )
        elif status_value == "uid_invalido":
            state, detail = "invalido", result.detail or "UID invalido."
        else:
            # ambigua, indeterminada, error: never a positive result.
            state, detail = "pendiente", f"Sin confirmar ({status_value})."

    follower.validation_state = state
    follower.validation_detail = detail[:200]
    follower.updated_at = _utcnow()
    _event(session, follower, "validacion", state)
    session.commit()
    return follower


def list_followers(
    session: Session,
    *,
    page: object = 1,
    page_size: object = DEFAULT_PAGE_SIZE,
    state: str = "",
    region: str = "",
    uid: str = "",
    uid_exact: bool = False,
) -> FollowerPage:
    """Paginated listing with optional filters. Never returns deleted rows.

    ``uid`` filters on digits only. By default it is a substring match; pass
    ``uid_exact=True`` to require the whole UID. The admin panel uses the exact
    mode: a substring search on a short prefix returns many rows, which is a
    low-effort way to walk the table.
    """
    p, size = _clamp_page(page, page_size)

    conditions = [Follower.state != "deleted"]
    if state:
        if state not in STATES:
            raise FollowerError("estado_invalido", f"Estado desconocido: {state}.")
        conditions.append(Follower.state == state)
    if region:
        conditions.append(Follower.declared_region == str(region).strip().upper())
    if uid:
        # Partial match, but only on digits. A filter that contains no digit
        # (e.g. "%" or "_") cannot match a numeric UID, so it must return
        # nothing rather than fall through to "no filter" and list everything.
        digits = "".join(ch for ch in str(uid).strip() if ch.isdigit())
        if not digits:
            conditions.append(Follower.uid == "\x00imposible")
        elif uid_exact:
            # Strip leading zeros the same way ``normalize_uid`` does, so a
            # search for "0123..." matches the stored "123...".
            conditions.append(Follower.uid == str(int(digits)))
        else:
            conditions.append(Follower.uid.like(f"%{digits}%"))

    total = session.execute(
        select(func.count(Follower.id)).where(*conditions)
    ).scalar() or 0

    rows = (
        session.execute(
            select(Follower)
            .where(*conditions)
            .order_by(Follower.id.desc())
            .offset((p - 1) * size)
            .limit(size)
        )
        .scalars()
        .all()
    )
    return FollowerPage(items=list(rows), total=total, page=p, page_size=size)


def set_state(session: Session, follower: Follower, state: str, *, actor: str = "") -> Follower:
    """Change a follower's state (active/paused). Deleting goes via withdraw."""
    if state not in ("active", "paused"):
        raise FollowerError(
            "estado_invalido",
            "Solo se puede pasar a 'active' o 'paused'; para eliminar, retira el consentimiento.",
        )
    if follower.state == "deleted":
        raise FollowerError(
            "seguidor_eliminado",
            "El registro fue eliminado por retirada de consentimiento y no puede reactivarse.",
        )
    previous = follower.state
    follower.state = state
    follower.updated_at = _utcnow()
    _event(session, follower, f"estado:{previous}->{state}", actor)
    session.commit()
    return follower


def withdraw_consent(session: Session, follower: Follower, *, actor: str = "") -> Follower:
    """Withdraw consent and erase the record's data.

    The row is kept in ``deleted`` state so the withdrawal itself stays
    auditable, but every field that identifies the participant is cleared and
    the record is excluded from all listings. ``uid`` is cleared too: it is the
    one value that links the row to a person, and keeping it would defeat the
    withdrawal. Re-registration is allowed afterwards (the dedup check ignores
    deleted rows), so clearing it costs nothing.
    """
    _event(session, follower, "consentimiento_retirado", actor)
    follower.uid = ""
    follower.declared_region = ""
    follower.consent_given = False
    follower.consent_at = None
    follower.consent_reference = ""
    follower.nickname = ""
    follower.verified_region = ""
    follower.validation_state = "pendiente"
    follower.validation_detail = "Registro eliminado por retirada de consentimiento."
    follower.last_likes = None
    follower.last_likes_source = ""
    follower.last_observed_at = None
    follower.state = "deleted"
    follower.updated_at = _utcnow()
    session.commit()
    return follower


def record_observation(
    session: Session,
    follower: Follower,
    *,
    likes: int,
    source: str,
    observed_at: dt.datetime | None = None,
) -> Follower:
    """Update the last *observed* counter for a follower.

    Only an observed value from a named source may be stored; a provider's
    self-reported number must never be passed here.
    """
    if follower.state == "deleted":
        raise FollowerError(
            "seguidor_eliminado", "No se registran observaciones de un registro eliminado."
        )
    if not isinstance(likes, int) or isinstance(likes, bool) or likes < 0:
        raise FollowerError("contador_invalido", "El contador debe ser un entero no negativo.")
    if not source:
        raise FollowerError(
            "fuente_requerida",
            "Toda observacion debe indicar su fuente; no se guardan valores sin procedencia.",
        )
    follower.last_likes = likes
    follower.last_likes_source = str(source)[:64]
    follower.last_observed_at = observed_at or _utcnow()
    follower.updated_at = _utcnow()
    _event(session, follower, "observacion", f"{likes} desde {source}")
    session.commit()
    return follower


def follower_events(session: Session, follower_id: int, *, limit: int = 100) -> list[FollowerEvent]:
    limit = max(1, min(500, int(limit)))
    return list(
        session.execute(
            select(FollowerEvent)
            .where(FollowerEvent.follower_id == follower_id)
            .order_by(FollowerEvent.id.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )


def stats(session: Session) -> dict:
    """Small aggregate for the admin panel; excludes deleted records."""
    active = session.execute(
        select(func.count(Follower.id)).where(Follower.state == "active")
    ).scalar() or 0
    paused = session.execute(
        select(func.count(Follower.id)).where(Follower.state == "paused")
    ).scalar() or 0
    deleted = session.execute(
        select(func.count(Follower.id)).where(Follower.state == "deleted")
    ).scalar() or 0
    return {
        "active": active,
        "paused": paused,
        "deleted": deleted,
        "allowed_regions": list(settings.allowed_regions),
    }


def purge_expired_deleted(
    session: Session,
    *,
    retention_days: int | None = None,
    now: dt.datetime | None = None,
) -> int:
    """Permanently remove withdrawn records past the retention window.

    Retention policy
    ----------------
    Withdrawing consent clears every identifying field immediately (see
    :func:`withdraw_consent`). The residual row is kept only so the withdrawal
    itself stays auditable, and only for ``follower_retention_days``. After
    that window the row and all of its events are deleted outright.

    Returns the number of follower rows purged. ``retention_days=0`` purges
    nothing (automatic purging disabled), matching the config contract.
    """
    days = settings.follower_retention_days if retention_days is None else retention_days
    if days <= 0:
        return 0

    cutoff = (now or _utcnow()) - dt.timedelta(days=days)

    expired_ids = list(
        session.execute(
            select(Follower.id).where(
                Follower.state == "deleted",
                Follower.updated_at < cutoff,
            )
        )
        .scalars()
        .all()
    )
    if not expired_ids:
        return 0

    # Events first: they reference the follower row.
    session.execute(
        delete(FollowerEvent).where(FollowerEvent.follower_id.in_(expired_ids))
    )
    session.execute(delete(Follower).where(Follower.id.in_(expired_ids)))
    session.commit()
    return len(expired_ids)
