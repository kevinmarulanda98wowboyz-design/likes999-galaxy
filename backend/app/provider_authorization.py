"""Registro de autorizacion del proveedor (T-03).

``checkout_enabled()`` solo se enciende con una fila ``authorization='contracted'``
que tenga ``contract_ref`` y ``evidence_ref`` y un canario verde de menos de
24 horas. ``authorized=True`` en un adaptador no es condicion de nada: el
contrato es un registro, no un flag.

Fail-closed: sin fila, solo ``tolerated``, contrato incompleto o canario
caducado dejan el cobro apagado.
"""

from __future__ import annotations

import datetime as dt

AUTHORIZATION_TOLERATED = "tolerated"
AUTHORIZATION_CONTRACTED = "contracted"
AUTHORIZATIONS = (AUTHORIZATION_TOLERATED, AUTHORIZATION_CONTRACTED)

#: Un canario mas viejo que esto no autoriza cobro.
CANARY_MAX_AGE = dt.timedelta(hours=24)
#: Tolerancia de reloj para no rechazar un canario recien escrito.
CLOCK_SKEW = dt.timedelta(minutes=5)

REASON_NO_ROW = "sin_registro"
REASON_TOLERATED = "solo_tolerado"
REASON_INCOMPLETE = "contrato_incompleto"
REASON_STALE = "canario_caducado"
REASON_INVALID_DATE = "canario_invalido"
REASON_VALID = "contratado"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _parse(value: object) -> dt.datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        moment = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def _store():
    from .supply.store import get_supply_store

    return get_supply_store()


def register(
    provider_id: str,
    *,
    kind: str = "provider",
    authorization: str = AUTHORIZATION_TOLERATED,
    contract_ref: str = "",
    evidence_ref: str = "",
    canary_green_at: object = None,
    now: dt.datetime | None = None,
) -> dict:
    """Registra el estado de autorizacion. No inventa referencias."""
    provider_id = str(provider_id or "").strip()
    if not provider_id:
        raise ValueError("provider_id es obligatorio")
    if authorization not in AUTHORIZATIONS:
        raise ValueError("authorization debe ser 'tolerated' o 'contracted'")
    moment = canary_green_at
    if moment is None and authorization == AUTHORIZATION_CONTRACTED:
        moment = now or _utcnow()
    if isinstance(moment, str):
        parsed = _parse(moment)
        if parsed is None:
            raise ValueError("canary_green_at no es una fecha ISO-8601")
        moment = parsed
    canary = ""
    if moment is not None:
        if not isinstance(moment, dt.datetime):
            raise ValueError("canary_green_at debe ser datetime o ISO-8601")
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=dt.timezone.utc)
        canary = moment.astimezone(dt.timezone.utc).isoformat()
    return _store().upsert_registration(
        {
            "id": provider_id,
            "kind": kind,
            "authorization": authorization,
            "contract_ref": str(contract_ref or ""),
            "evidence_ref": str(evidence_ref or ""),
            "canary_green_at": canary,
        }
    )


def verify(provider_id: str | None = None, *, now: dt.datetime | None = None) -> tuple[bool, str]:
    """Comprueba el contrato y la frescura del canario. Fail-closed."""
    rows = _store().list_registrations()
    if provider_id:
        rows = [row for row in rows if row.get("id") == provider_id]
    if not rows:
        return False, REASON_NO_ROW

    moment = now or _utcnow()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    moment = moment.astimezone(dt.timezone.utc)

    saw_contracted = False
    saw_complete = False
    saw_canary = False
    for row in rows:
        if row.get("authorization") != AUTHORIZATION_CONTRACTED:
            continue
        saw_contracted = True
        if not (row.get("contract_ref") and row.get("evidence_ref")):
            continue
        saw_complete = True
        green = _parse(row.get("canary_green_at"))
        if green is None:
            continue
        saw_canary = True
        age = moment - green
        if -CLOCK_SKEW <= age <= CANARY_MAX_AGE:
            return True, REASON_VALID

    if saw_complete and saw_canary:
        return False, REASON_STALE
    if saw_complete:
        return False, REASON_INVALID_DATE
    if saw_contracted:
        return False, REASON_INCOMPLETE
    return False, REASON_TOLERATED


def any_valid(*, now: dt.datetime | None = None) -> tuple[bool, str]:
    return verify(None, now=now)


__all__ = [
    "AUTHORIZATIONS",
    "AUTHORIZATION_CONTRACTED",
    "AUTHORIZATION_TOLERATED",
    "CANARY_MAX_AGE",
    "REASON_INCOMPLETE",
    "REASON_INVALID_DATE",
    "REASON_NO_ROW",
    "REASON_STALE",
    "REASON_TOLERATED",
    "REASON_VALID",
    "any_valid",
    "register",
    "verify",
]
