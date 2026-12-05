"""Job horario de reembolsos (T-04).

Uso:
    cd backend && python -m scripts.refund_job
    cd backend && python -m scripts.refund_job --limit 500

Idempotente: ejecutarlo dos veces seguidas no duplica ningun abono, porque el
asiento de reversion se comprueba dentro de ``BEGIN IMMEDIATE`` antes de
escribir. Pensado para cron/systemd (cada hora), no para correr en el proceso
web.
"""

from __future__ import annotations

import argparse
import json

from app import refunds
from app.db import SessionLocal, init_db


def main() -> int:
    parser = argparse.ArgumentParser(description="Reembolsos T-04 (idempotente)")
    parser.add_argument("--limit", type=int, default=200, help="maximo de filas por pasada")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as session:
        counts = refunds.refund_sweep(session, limit=args.limit)
    print(json.dumps(counts, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
