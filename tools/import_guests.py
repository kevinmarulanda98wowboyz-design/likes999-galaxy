#!/usr/bin/env python3
"""Importador del pool de guests (T-07).

    python tools/import_guests.py --csv guests.csv --lote lote-01
    python tools/import_guests.py --csv guests.csv --dry-run
    python tools/import_guests.py --csv guests.csv --force   # solo quemadas

Requiere ``GUEST_TOKEN_KEY`` (base64 o hex de 32 bytes) en el entorno. Sin
clave no se importa nada: fail-closed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.guests import crypto  # noqa: E402
from app.guests.importer import ImportAbort, import_csv  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Importa guests al pool (T-07)")
    parser.add_argument("--csv", required=True, help="ruta del CSV")
    parser.add_argument("--dry-run", action="store_true", help="valida sin escribir")
    parser.add_argument("--lote", default="", help="filtra/etiqueta el lote")
    parser.add_argument("--force", action="store_true", help="reimporta solo guests quemados")
    args = parser.parse_args(argv)

    text = Path(args.csv).read_text(encoding="utf-8")
    try:
        result = import_csv(
            text, dry_run=args.dry_run, lote=args.lote, force=args.force
        )
    except ImportAbort as exc:
        print(json.dumps({"abortado": exc.code, "motivo": exc.message}, ensure_ascii=False))
        return 2
    except crypto.MissingKeyError as exc:
        print(json.dumps({"abortado": "sin_clave", "motivo": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
