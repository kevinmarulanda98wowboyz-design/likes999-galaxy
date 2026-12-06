#!/usr/bin/env python3
"""T-42 — techo de likes de una cuenta dadora (¿cuántos acepta de verdad?).

    python3 tools/giver_limit_probe.py --uid <guest> --targets 111,222,333 --max 12

Hoy se **asume** un cooldown de 6 h y 4 likes/día sin medirlo. Este probe usa
un guest y N targets **distintos** (un like a cada uno, cada ``--interval``
segundos) y cuenta los aceptados hasta el primer rechazo de límite.

* Rechazo de límite (4xx de negocio) → ``corte`` con el número y el código.
* 401/403 → ``credenciales`` (la cuenta no sirve; no es un límite).
* Red/servidor → ``incierto``.
* Sin rechazo en todo el recorrido → ``max_alcanzado``.

No escribe en ``like_sent``: el guest se reclama y se libera, sin consumir el
pool ni marcar pares. El UID sale enmascarado.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.guests import crypto, garena, store  # noqa: E402

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NO_GUEST = 3


def mask(uid: str) -> str:
    text = str(uid or "")
    if len(text) <= 6:
        return "***"
    return f"{text[:2]}...{text[-2:]}"


def run(
    client,
    *,
    access_token: str,
    region: str,
    targets: list[str],
    max_likes: int,
    interval: float = 0.0,
    sleep=time.sleep,
) -> dict:
    """Envía un like a cada target hasta el primer límite. No toca la base."""
    accepted = 0
    for index, target in enumerate(targets[: int(max_likes)]):
        if index and interval > 0:
            sleep(interval)
        try:
            client.send_like(access_token, target, region)
        except garena.GarenaAuthError as exc:
            return {
                "aceptados": accepted,
                "corte": True,
                "motivo": "credenciales",
                "codigo": getattr(exc, "status_code", None),
            }
        except garena.GarenaRejectedError as exc:
            return {
                "aceptados": accepted,
                "corte": True,
                "motivo": "limite",
                "codigo": getattr(exc, "status_code", None),
            }
        except (garena.GarenaTransportError, garena.GarenaServerError) as exc:
            return {
                "aceptados": accepted,
                "corte": True,
                "motivo": "incierto",
                "codigo": None,
                "detalle": str(exc),
            }
        accepted += 1
    return {
        "aceptados": accepted,
        "corte": False,
        "motivo": "max_alcanzado",
        "codigo": None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Techo de likes por guest (T-42)")
    parser.add_argument("--uid", required=True)
    parser.add_argument("--targets", required=True, help="UIDs separados por coma")
    parser.add_argument("--max", type=int, default=12)
    parser.add_argument("--interval", type=float, default=0.0)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--config", type=Path, default=None)
    args = parser.parse_args(argv)

    targets = [item.strip() for item in args.targets.split(",") if item.strip()]
    if not targets:
        print("error: --targets esta vacio", file=sys.stderr)
        return EXIT_USAGE
    if args.max < 1:
        print("error: --max debe ser >= 1", file=sys.stderr)
        return EXIT_USAGE

    try:
        conn = store.connect(args.db, create=True)
    except FileNotFoundError:
        print("error: no existe la base del pool", file=sys.stderr)
        return EXIT_NO_GUEST
    try:
        store.ensure_schema(conn)
        row = conn.execute(
            "SELECT uid, region, access_token_cifrado, key_version FROM guest WHERE uid=?",
            (args.uid,),
        ).fetchone()
        if row is None:
            print(f"error: guest {mask(args.uid)} no esta en el pool", file=sys.stderr)
            return EXIT_NO_GUEST
        access = crypto.decrypt(row["access_token_cifrado"], version=row["key_version"])
        region = str(row["region"])
        moment = _utcnow()
        claimed = store.claim(conn, "probe-" + args.uid, region=region, now=moment)
        if claimed is None:
            print(f"error: guest {mask(args.uid)} no es reclamable ahora", file=sys.stderr)
            return EXIT_NO_GUEST
        try:
            report = run(
                garena.GarenaClient(endpoints_path=args.config),
                access_token=access,
                region=region,
                targets=targets,
                max_likes=args.max,
                interval=args.interval,
            )
        finally:
            store.release(conn, args.uid, now=moment)
    finally:
        conn.close()

    report["uid"] = mask(args.uid)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return EXIT_OK


def _utcnow():
    import datetime as dt

    return dt.datetime.now(dt.timezone.utc)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
