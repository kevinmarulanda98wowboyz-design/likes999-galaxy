"""T-09 — canario horario y puerta del cobro.

Un canario es **un like a un UID propio** seguido de una lectura del contador
por la via independiente. Si el contador no sube, el canario esta **rojo**:

* ``checkout_enabled()`` se apaga (aunque exista un contrato vigente), porque no
  hay evidencia de que la entrega funcione;
* los pedidos nuevos quedan en ``aceptado`` (el adaptador no despacha).

El registro se guarda con ``authorization='tolerated'``, ``contract_ref`` vacio
y ``evidence_ref`` al propio canario: tolerated **no** enciende el cobro.
"""

from __future__ import annotations

import datetime as dt
import time
from dataclasses import dataclass

from .. import provider_authorization
from .counter import CounterUnavailable, NotIndependentRoute
from .worker import GuestPoolWorker

CANARY_PROVIDER_ID = "ff-guests"
#: Un canario verde mas viejo que esto ya no vale.
CANARY_MAX_AGE = dt.timedelta(hours=24)
CLOCK_SKEW = dt.timedelta(minutes=5)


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


def _registration() -> dict | None:
    from ..supply.store import get_supply_store

    for row in get_supply_store().list_registrations():
        if row.get("id") == CANARY_PROVIDER_ID:
            return row
    return None


def canary_green(*, now: dt.datetime | None = None) -> bool:
    """True solo con un canario verde y fresco. Sin registro, False.

    T-14 (M1): una base ilegible o un registro corrupto devuelven ``False``;
    la puerta de cobro y el despacho nunca reciben una excepcion desde aqui.
    """
    try:
        row = _registration()
    except Exception:
        return False
    if row is None:
        return False
    if not str(row.get("evidence_ref") or "").startswith("canary:green:"):
        return False
    green = _parse(row.get("canary_green_at"))
    if green is None:
        return False
    moment = now or _utcnow()
    age = moment - green
    return -CLOCK_SKEW <= age <= CANARY_MAX_AGE


@dataclass(frozen=True)
class CanaryResult:
    green: bool
    delta: int | None
    detail: str
    at: str
    evidence_ref: str = ""

    def to_dict(self) -> dict:
        return {
            "green": self.green,
            "delta": self.delta,
            "detail": self.detail,
            "at": self.at,
            "evidence_ref": self.evidence_ref,
        }


def _record(result: CanaryResult) -> CanaryResult:
    provider_authorization.register(
        CANARY_PROVIDER_ID,
        kind="guest_pool",
        authorization=provider_authorization.AUTHORIZATION_TOLERATED,
        contract_ref="",
        evidence_ref=result.evidence_ref,
        canary_green_at=result.at if result.green else None,
    )
    return result


def run_canary(
    *,
    counter,
    uid: str,
    region: str,
    worker: GuestPoolWorker | None = None,
    client=None,
    db_path=None,
    now: dt.datetime | None = None,
    wait=None,
    wait_seconds: float = 30.0,
) -> CanaryResult:
    """Ejecuta el canario y deja el registro. Nunca lanza por un rojo."""
    moment = now or _utcnow()
    at = moment.astimezone(dt.timezone.utc).isoformat()
    if not str(uid or "").strip() or not str(region or "").strip():
        return _record(
            CanaryResult(False, None, "sin_uid_canario", at, f"canary:red:{at}")
        )

    try:
        before = counter.read(uid, region, now=moment)
    except (CounterUnavailable, NotIndependentRoute) as exc:
        return _record(
            CanaryResult(False, None, f"lectura_previa:{exc}", at, f"canary:red:{at}")
        )

    pool_worker = worker or GuestPoolWorker(client=client, db_path=db_path)
    outcome = pool_worker.dispatch(
        order_id=f"canary-{int(moment.timestamp())}",
        target_uid=uid,
        region=region,
        now=moment,
    )
    if outcome.status != "enviado":
        return _record(
            CanaryResult(
                False, None, f"dispatch:{outcome.status}", at, f"canary:red:{at}"
            )
        )

    (wait or time.sleep)(wait_seconds)
    try:
        after = counter.read(uid, region, now=moment)
    except (CounterUnavailable, NotIndependentRoute) as exc:
        return _record(
            CanaryResult(False, None, f"lectura_posterior:{exc}", at, f"canary:red:{at}")
        )

    delta = int(after.likes) - int(before.likes)
    green = delta >= 1
    return _record(
        CanaryResult(
            green,
            delta,
            "canario_verde" if green else "sin_delta",
            at,
            f"canary:{'green' if green else 'red'}:{at}",
        )
    )


__all__ = [
    "CANARY_MAX_AGE",
    "CANARY_PROVIDER_ID",
    "CanaryResult",
    "canary_green",
    "run_canary",
]
