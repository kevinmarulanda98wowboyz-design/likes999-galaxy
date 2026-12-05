"""Jobs del pool de guests (T-05).

    cd backend && python -m scripts.guests_jobs --all
    cd backend && python -m scripts.guests_jobs --idle     # cada 12 h
    cd backend && python -m scripts.guests_jobs --purge    # cada 24 h

El job ``--idle`` se **salta** si el endpoint ``refresh`` no esta capturado: un
refresco imposible quemaria el pool entero por una carencia de configuracion.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json

from app.guests import garena, pool, store


def _refresh_callable():
    client = garena.GarenaClient()
    return lambda uid, token: client.refresh(token)


def main() -> int:
    parser = argparse.ArgumentParser(description="Jobs del pool de guests (T-05)")
    parser.add_argument("--idle", action="store_true", help="refresca guests inactivos (12 h)")
    parser.add_argument("--purge", action="store_true", help="purga quemadas > 7 dias (24 h)")
    parser.add_argument("--all", action="store_true", help="ambos")
    parser.add_argument("--idle-hours", type=int, default=72)
    parser.add_argument("--purge-days", type=int, default=7)
    args = parser.parse_args()
    if not (args.idle or args.purge or args.all):
        parser.error("indica --idle, --purge o --all")

    result: dict = {}
    conn = store.connect(create=False)
    try:
        store.ensure_schema(conn)
        if args.idle or args.all:
            status = garena.endpoints_status()["refresh"]
            if status["estado"] != "capturado":
                result["idle"] = {"saltado": "refresh_pendiente", "missing": status["missing"]}
            else:
                now = dt.datetime.now(dt.timezone.utc)
                result["idle"] = store.refresh_idle(
                    conn, now=now, refresh=_refresh_callable(), idle_hours=args.idle_hours
                )
        if args.purge or args.all:
            now = dt.datetime.now(dt.timezone.utc)
            result["purge"] = {
                "borradas": store.purge_burned(conn, now=now, days=args.purge_days)
            }
        result["pool"] = pool.pool_health().to_dict()
    finally:
        conn.close()
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
