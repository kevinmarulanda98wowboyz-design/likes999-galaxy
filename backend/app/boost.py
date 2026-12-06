"""«Potenciar cuenta»: estado y envío de likes con créditos reales.

This is a presentation layer over machinery that already exists:

* the charge, the daily cap and the cooldown live in :mod:`app.credits`;
* the request lifecycle, deduplication and provider dispatch live in
  :func:`app.public_portal.submit_request`;
* the history rows come from :mod:`app.history`.

Nothing here creates a second balance, a second ledger or a second request
table. The module only reads those sources and reports them honestly: a
``simulated`` send is never presented as delivered, and a provider
acknowledgement is never a confirmation.

``detected_region`` is the single UID → region helper. ``app.main`` delegates to
it so the HTML console and the React app cannot disagree about a UID.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from . import credits
from . import history as history_mod
from .config import settings
from .db import User
from .providers.profile import ResolutionStatus
from .validation import ValidationError, normalize_region, normalize_uid

#: Extra rows kept for the compact history list on the page.
HISTORY_LIMIT = 8


def detected_region(uid: object) -> str:
    """Region the resolver is sure about, or ``""`` when it is not.

    Only ``RESUELTA`` yields a code. Ambiguity, an unknown UID or a resolver
    failure all return ``""``: the request is then stored as "not declared",
    exactly like the public lookup, where a region is never guessed.
    """
    from .providers import active_resolver

    try:
        norm = normalize_uid(uid)
    except ValidationError:
        return ""
    try:
        result = active_resolver().resolve(norm)
    except Exception:
        # A detection source being down must not break the send: it continues
        # without a region, which is a valid state.
        return ""
    if result.status is ResolutionStatus.RESUELTA and result.region:
        try:
            return normalize_region(result.region)
        except ValidationError:
            return ""
    return ""


def pool_ready() -> tuple[bool, str]:
    """Whether the measurement pool could dispatch right now (fail-closed).

    Es la puerta de *entrega* del modo MEDICION: endpoints capturados, pool con
    guests reclamables y canario verde. El contrato registrado
    (``provider_authorization``) es otra puerta distinta: la del cobro.
    """
    try:
        from .guests.adapter import dispatch_enabled
        from .guests.provider import GuestPoolProvider

        if not dispatch_enabled():
            return (False, "despacho_deshabilitado")
        return GuestPoolProvider().gate()
    except Exception as exc:
        return (False, f"sin_pool:{type(exc).__name__}")


def provider_state() -> dict:
    """What the dispatch gate is configured to do, in plain terms.

    ``real_delivery`` requires both the global dry run off **and** an adapter
    that the gate would actually let dispatch (``dispatch_allowed``): a name in
    the settings is not authorization. Even then, a delivery is only shown as
    confirmed when a measured counter backs it; the UI keeps that distinction
    and this flag never replaces it.
    """
    from . import public_portal

    name = str(settings.active_provider or "")
    dry = bool(settings.dry_run)
    authorized = public_portal.has_authorized_provider()
    pool_ok, _pool_reason = pool_ready()
    real = (not dry) and (authorized or pool_ok)
    if dry:
        note = (
            "Modo simulado: la solicitud se registra y se cobra, pero no se "
            "envia nada a Free Fire."
        )
    elif pool_ok:
        note = (
            "Entrega real medida: el pool de medicion despacha y el contador "
            "del perfil se lee antes y despues. Solo se marca confirmada si "
            "sube; si no sube, se devuelven los creditos."
        )
    elif not authorized:
        note = (
            "No hay proveedor autorizado para entregar: la solicitud se "
            "registra y se cobra, pero no se envia nada a Free Fire."
        )
    else:
        note = (
            "Proveedor autorizado. La entrega solo se marca confirmada cuando "
            "el contador medido sube."
        )
    return {
        "name": name or "ninguno",
        "dry_run": dry,
        "real_delivery": real,
        "note": note,
    }


def state(session: Session, user: User) -> dict:
    """Everything the page needs, read from the canonical sources."""
    can, reason, remaining = credits.can_send(user)
    uid = str(user.game_uid or "")
    return {
        "balance": int(user.credits_balance or 0),
        "uid": uid,
        "region": detected_region(uid) if uid else "",
        "policy": {
            "cost": int(settings.send_cost_credits),
            "likes": int(settings.send_likes),
            "cooldown_seconds": int(settings.send_cooldown_seconds),
            "max_per_day": int(settings.max_sends_per_day),
            "currency": "creditos GRIID",
        },
        "sends_today": credits.sends_used_today(user),
        "cooldown_remaining": remaining,
        "can_send": can,
        "reason": reason,
        "provider": provider_state(),
        "history": history_mod.for_user(session, user, limit=HISTORY_LIMIT),
    }


def send(
    session: Session,
    user: User,
    *,
    uid: object = "",
    idempotency_key: str = "",
) -> dict:
    """Charge and register one request, reusing :func:`app.credits.send_likes`.

    The region is detected here so the stored request carries the same value
    the console would store. A ``CreditError`` propagates unchanged: the
    caller maps its ``status_code`` and ``code`` to the API response.
    """
    target = str(uid or "").strip() or str(user.game_uid or "")
    region = detected_region(target)
    return credits.send_likes(
        session,
        user,
        uid=target,
        region=region,
        idempotency_key=idempotency_key,
    )


__all__ = [
    "HISTORY_LIMIT",
    "detected_region",
    "pool_ready",
    "provider_state",
    "send",
    "state",
]
