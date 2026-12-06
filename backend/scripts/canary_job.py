"""Canario horario (T-09).

    cd backend && python -m scripts.canary_job
    cd backend && LIKES999_CANARY_UID=123456789 LIKES999_CANARY_REGION=BR \\
        python -m scripts.canary_job --wait 30

Hace **un** like a un UID propio y lee el contador por el perfil publico (via
distinta al despacho). Si el contador no sube, deja el canario rojo: el cobro
se apaga y los pedidos nuevos quedan aceptados. Salida 0 si verde, 3 si rojo.

Cada ejecucion consume un guest para ese target (``like_sent`` es permanente):
usa un UID de canario dedicado y un pool con holgura. T-35: con
``LIKES999_CANARY_MIN_INTERVAL_MINUTES`` (default 360) una ejecucion demasiado
pronta sale con ``omitido:intervalo``, codigo 0 y sin quemar nada.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os

from app.guests import canary
from app.guests.counter import IndependentCounter
from app.guests.garena import GarenaClient
from app.guests.worker import GuestPoolWorker


def run_job(
    *,
    counter,
    uid: str,
    region: str,
    worker,
    now=None,
    wait=None,
    wait_seconds: float = 30.0,
    min_interval_minutes: int | None = None,
) -> tuple[int, dict]:
    """Una ejecucion del job, con la cadencia de T-35 delante.

    Devuelve ``(codigo, payload)``: ``0`` si verde **o** omitido por cadencia,
    ``3`` si rojo. Omitir no escribe nada en el registro ni quema un guest.
    """
    allowed, why = canary.should_run(now=now, interval_minutes=min_interval_minutes)
    if not allowed:
        moment = now or dt.datetime.now(dt.timezone.utc)
        return 0, {
            "skipped": True,
            "detail": why,
            "at": moment.astimezone(dt.timezone.utc).isoformat(),
        }
    result = canary.run_canary(
        counter=counter,
        uid=uid,
        region=region,
        worker=worker,
        now=now,
        wait=wait,
        wait_seconds=wait_seconds,
    )
    return (0 if result.green else 3), result.to_dict()


def main() -> int:
    parser = argparse.ArgumentParser(description="Canario T-09")
    parser.add_argument("--uid", default=os.environ.get("LIKES999_CANARY_UID", ""))
    parser.add_argument("--region", default=os.environ.get("LIKES999_CANARY_REGION", "BR"))
    parser.add_argument("--wait", type=float, default=30.0, help="segundos antes de releer")
    args = parser.parse_args()

    client = GarenaClient(timeout=15.0, retries=2)
    code, payload = run_job(
        counter=IndependentCounter(client=client),
        uid=args.uid,
        region=args.region,
        worker=GuestPoolWorker(client=client),
        wait_seconds=args.wait,
    )
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return code


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
