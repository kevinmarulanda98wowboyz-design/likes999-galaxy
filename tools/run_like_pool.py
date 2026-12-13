#!/usr/bin/env python3
"""Ejecuta una pasada del pool de likes Garena.

    python3 tools/run_like_pool.py --once
    python3 tools/run_like_pool.py --capacity

No imprime tokens ni UIDs de sesión. Sale 1 si el pool no está configurado.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.wire import like_pool  # noqa: E402
from app.wire.user_vault import UserCreds, UserCredsError  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pool de likes Garena")
    parser.add_argument("--once", action="store_true", help="procesa la cola")
    parser.add_argument("--capacity", action="store_true", help="solo capacidad")
    parser.add_argument("--pause", type=float, default=like_pool.PAUSE_SECONDS)
    parser.add_argument("--db", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        creds = UserCreds.from_env()
    except UserCredsError as exc:
        print(json.dumps({"error": exc.code or "creds_error"}))
        return 1
    if args.capacity or not args.once:
        print(json.dumps(like_pool.capacity(creds), ensure_ascii=False, sort_keys=True))
        return 0
    stats = like_pool.run_pool(creds=creds, pause=args.pause, path=args.db)
    print(json.dumps(stats, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
