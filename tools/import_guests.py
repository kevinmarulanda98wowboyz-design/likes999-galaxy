#!/usr/bin/env python3
"""Importador del pool de guests (T-07).

    python tools/import_guests.py --csv guests.csv --lote lote-01
    python tools/import_guests.py --csv guests.csv --dry-run
    python tools/import_guests.py --csv guests.csv --force   # solo quemadas

Requiere ``GUEST_TOKEN_KEY`` (base64 o hex de 32 bytes) en el entorno. Sin
clave no se importa nada: fail-closed.

T-48: si el refresco es ``refresh.modo: credencial``, pasa ``--password`` (o
``--password-file``) con la contraseña del invitado. Se cifra con AES-GCM en
``guest.guest_password`` y **nunca** se imprime: el resultado solo informa
``con_password``. Sin contraseña, la fila se importa igual y el worker la deja
en ``revocada`` (``guest:sin_password``) hasta completarla.

T-50: ``--likes-dia`` (o la columna ``likes_dia`` del CSV) guarda el techo
medido por ``tools/giver_limit_probe.py``; sin dato se usa el default de 4.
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


def aviso_cooldown(cooldown_hours: int, reclamables: int) -> str:
    """T-63: avisa cuando el lote entero queda en cooldown y nadie puede usarlo.

    Importar con el cooldown por defecto y un pool vacio deja 0 reclamables: la
    importacion "funciona" pero no hay nada que despachar. Se dice y se da el
    comando exacto, en vez de dejar que el operador lo descubra en el canario.
    """
    if int(cooldown_hours) <= 0 or int(reclamables) > 0:
        return ""
    return (
        "El pool quedo con 0 invitados reclamables: todos estan en cooldown. "
        "Para usar este lote ahora, reimporta con: "
        "python tools/import_guests.py --csv <tu.csv> --cooldown-horas 0"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Importa guests al pool (T-07)")
    parser.add_argument("--csv", required=True, help="ruta del CSV")
    parser.add_argument("--dry-run", action="store_true", help="valida sin escribir")
    parser.add_argument("--lote", default="", help="filtra/etiqueta el lote")
    parser.add_argument("--force", action="store_true", help="reimporta solo guests quemados")
    parser.add_argument(
        "--allow-unknown-region",
        action="store_true",
        help="acepta filas sin region (T-25); se resuelven con T-27",
    )
    parser.add_argument(
        "--origen",
        choices=("propio", "voluntario", "api", ""),
        default="",
        help="procedencia por defecto (T-43); vacio = usa la columna del CSV "
        "y, si no hay, 'propio' (T-63)",
    )
    parser.add_argument(
        "--password",
        default="",
        help="T-48: contrasena del invitado (modo credencial). No se imprime.",
    )
    parser.add_argument(
        "--password-file",
        type=Path,
        default=None,
        help="T-48: lee la contrasena de un fichero (evita el historial de shell)",
    )
    parser.add_argument(
        "--likes-dia",
        type=int,
        default=0,
        help="T-50: techo medido por cuenta y dia (0 = sin dato)",
    )
    parser.add_argument(
        "--cooldown-horas",
        type=int,
        default=24,
        help="horas de descanso inicial por guest (0 solo en el banco local T-16)",
    )
    args = parser.parse_args(argv)

    password = str(args.password or "")
    if args.password_file is not None:
        try:
            password = args.password_file.read_text(encoding="utf-8").strip()
        except OSError as exc:
            print(json.dumps({"abortado": "password_file", "motivo": str(exc)}, ensure_ascii=False))
            return 2
    try:
        text = Path(args.csv).read_text(encoding="utf-8")
        result = import_csv(
            text,
            origen=args.origen,
            password=password,
            likes_dia=args.likes_dia,
            dry_run=args.dry_run,
            lote=args.lote,
            force=args.force,
            cooldown_hours=args.cooldown_horas,
            allow_unknown_region=args.allow_unknown_region,
        )
    except ImportAbort as exc:
        print(json.dumps({"abortado": exc.code, "motivo": exc.message}, ensure_ascii=False))
        return 2
    except crypto.MissingKeyError as exc:
        print(json.dumps({"abortado": "sin_clave", "motivo": str(exc)}, ensure_ascii=False))
        return 2
    except Exception as exc:  # T-14 (M3): nunca un traceback, nunca un token
        print(
            json.dumps(
                {"abortado": "error_inesperado", "motivo": type(exc).__name__},
                ensure_ascii=False,
            )
        )
        return 2
    aviso = aviso_cooldown(args.cooldown_horas, int(result.get("reclamables") or 0))
    if aviso:
        result["aviso_cooldown"] = aviso
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
