#!/usr/bin/env python3
"""T-38 — ingesta de una carpeta de backups HyperOS en UN solo CSV.

    python3 tools/ingest_backups.py ./backups --out guests.csv

Recorre los ``.zip`` de la carpeta, corre el extractor de T-25 en cada uno,
**deduplica por openId** y escribe un único CSV con una sola cabecera, listo
para ``tools/import_guests.py --cooldown-horas 0``. Un backup repetido o
ilegible se avisa y se salta: el lote no se aborta por una cuenta mala.

La región no se adivina: las filas salen sin región (``--allow-unknown-region``)
y se resuelven después con ``tools/resolve_identity.py``.

Salida: 0 si escribió el CSV, 3 si la carpeta no tiene ningún backup.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from extract_from_backup import (  # noqa: E402
    CSV_COLUMNS,
    BackupError,
    extract,
    write_csv,
)

EXIT_OK = 0
EXIT_NO_FILES = 3


def backups_in(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(
        path
        for path in folder.iterdir()
        if path.is_file() and path.suffix.lower() in (".zip", ".xml")
    )


def ingest(folder: Path, *, out: Path, lote: str = "hyperos-backup") -> dict:
    """Extrae, deduplica y escribe. Devuelve el informe del lote."""
    files = backups_in(folder)
    rows: list[dict] = []
    seen: set[str] = set()
    duplicates: list[str] = []
    errors: list[dict] = []
    for path in files:
        try:
            extracted = extract(path, allow_unknown_region=True, lote=lote)
        except BackupError as exc:
            errors.append({"fichero": path.name, "codigo": exc.code, "motivo": exc.message})
            continue
        for row in extracted:
            uid = str(row.get("uid") or "")
            if uid in seen:
                duplicates.append(uid)
                continue
            seen.add(uid)
            rows.append(row)
    if files:
        write_csv(rows, out)
    return {
        "carpeta": str(folder),
        "ficheros": len(files),
        "filas": len(rows),
        "duplicados": len(duplicates),
        "duplicados_uids": duplicates,
        "errores": errors,
        "salida": str(out) if files else "",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingesta de backups HyperOS (T-38)")
    parser.add_argument("carpeta", type=Path, help="carpeta con los .zip de backup")
    parser.add_argument("--out", type=Path, default=Path("guests.csv"))
    parser.add_argument("--lote", default="hyperos-backup")
    args = parser.parse_args(argv)

    report = ingest(args.carpeta, out=args.out, lote=args.lote)
    for error in report["errores"]:
        print(
            f"AVISO {error['fichero']}: {error['motivo']} ({error['codigo']})",
            file=sys.stderr,
        )
    for uid in report["duplicados_uids"]:
        print(f"AVISO openId repetido, se conserva el primero: {uid}", file=sys.stderr)
    if not report["ficheros"]:
        print(f"ABORTADO: no hay .zip en {args.carpeta}", file=sys.stderr)
        return EXIT_NO_FILES
    print(
        f"{report['filas']} fila(s) de {report['ficheros']} backup(s), "
        f"{report['duplicados']} duplicada(s) -> {report['salida']}"
    )
    print(
        "Siguiente paso: python3 tools/import_guests.py --csv "
        f"{report['salida']} --cooldown-horas 0 --allow-unknown-region"
    )
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
