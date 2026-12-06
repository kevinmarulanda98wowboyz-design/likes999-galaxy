#!/usr/bin/env python3
"""T-27 — resuelve región y UID numérico de un guest desde el perfil.

    python tools/resolve_identity.py --uid ef0e2091c1ddcfd692bd05b1d54367a0

Escribe en la fila ``region`` (región real del juego) y ``game_uid`` (UID
numérico), sin tocar el ``openId`` que identifica la fila. Sin endpoint
``profile`` capturado no modifica nada y reporta ``endpoint_pendiente`` con lo
que falta. Requiere ``GUEST_TOKEN_KEY`` para abrir el pool cifrado.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.guests import crypto, identity  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Región y UID numérico del guest (T-27)")
    parser.add_argument("--uid", required=True, help="openId del guest")
    parser.add_argument("--db", default=None, help="ruta de guests.db")
    parser.add_argument(
        "--region",
        default="",
        help="siembra la region antes de resolver (T-29); usar si el perfil la exige",
    )
    args = parser.parse_args(argv)

    try:
        crypto.key()
        seed = None
        if args.region:
            seed = identity.seed_region(args.uid, args.region, db_path=args.db)
            if seed.get("estado") not in ("sembrada", "guest_no_encontrado"):
                print(json.dumps({"siembra": seed}, ensure_ascii=False, indent=2))
                return 1
        result = identity.resolve(args.uid, db_path=args.db)
        if seed is not None:
            result = {"siembra": seed, **result}
    except crypto.MissingKeyError as exc:
        print(json.dumps({"estado": "sin_clave", "motivo": str(exc)}, ensure_ascii=False))
        return 2
    except FileNotFoundError as exc:
        print(json.dumps({"estado": "sin_pool", "motivo": str(exc)}, ensure_ascii=False))
        return 3
    except Exception as exc:  # nunca un traceback con tokens dentro
        print(json.dumps({"estado": "error", "motivo": type(exc).__name__}, ensure_ascii=False))
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"resuelto": 0, "endpoint_pendiente": 4, "guest_no_encontrado": 3}.get(
        str(result.get("estado")), 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
