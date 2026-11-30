#!/usr/bin/env python3
"""Migra imagenes publicas de historias al namespace privado.

Uso seguro (no toca produccion por si solo):

    python scripts/migrate_story_media.py
    python scripts/migrate_story_media.py --apply --backup-dir /srv/backups/story-media

La primera fase copia y actualiza la base de datos; los originales publicos se
conservan. Para cerrar la URL publica antigua, ejecutar despues, con backup:

    python scripts/migrate_story_media.py --apply --purge-public \
        --backup-dir /srv/backups/story-media

No se ejecuta desde el arranque de la aplicacion.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db as db_module  # noqa: E402
from app import story_media_migration, uploads  # noqa: E402
from app.config import settings  # noqa: E402


def _sqlite_path(url: str) -> Path | None:
    if not url.startswith("sqlite:///"):
        return None
    raw = url[len("sqlite:///"):]
    if url.startswith("sqlite:////"):
        raw = "/" + url[len("sqlite:////"):]
    return Path(raw)


def _backup_database(dest_dir: Path) -> None:
    source = _sqlite_path(settings.database_url)
    if source is None:
        raise SystemExit(
            "La base no es SQLite. Haz un backup verificado con la herramienta "
            "del motor antes de migrar."
        )
    if not source.is_file():
        raise SystemExit(f"No existe la base de datos: {source}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / "database.sqlite3"
    if target.exists():
        raise SystemExit(f"Ya existe un backup de base en {target}; no se sobrescribe.")
    with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Aplica cambios; sin esta bandera solo simula.",
    )
    parser.add_argument(
        "--purge-public",
        action="store_true",
        help="Segunda fase: elimina el original publico tras verificar la copia.",
    )
    parser.add_argument(
        "--include-public",
        action="store_true",
        help="Incluye historias publicas; por defecto solo se migran autores privados.",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        help="Directorio de backups; obligatorio con --apply.",
    )
    args = parser.parse_args(argv)

    if args.apply and args.backup_dir is None:
        parser.error("--apply requiere --backup-dir")

    backup_dir = args.backup_dir
    if args.apply:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        backup_dir = (backup_dir or Path(".")) / f"story-media-{stamp}"
        _backup_database(backup_dir)
        print(f"Backup de base: {backup_dir / 'database.sqlite3'}")

    with db_module.SessionLocal() as session:
        report = story_media_migration.migrate_story_media(
            session,
            public_dir=uploads.UPLOADS_DIR,
            private_dir=uploads.STORY_UPLOADS_DIR,
            backup_dir=backup_dir or Path("."),
            apply=args.apply,
            purge_public=args.purge_public,
            private_only=not args.include_public,
            include_public=args.include_public,
        )

    print(
        "Resultado:",
        f"scanned={report.scanned}",
        f"copied={report.copied}",
        f"updated={report.updated}",
        f"purged={report.purged}",
        f"skipped={report.skipped}",
        f"shared={report.shared}",
        f"hash_verified={report.hash_verified}",
        f"errors={len(report.errors)}",
    )
    for item in report.items:
        print(f"  story={item.story_id} {item.status} {item.filename}")
    for error in report.errors:
        print(f"  ERROR: {error}", file=sys.stderr)
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
