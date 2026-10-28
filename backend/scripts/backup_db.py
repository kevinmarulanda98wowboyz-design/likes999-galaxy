#!/usr/bin/env python3
"""Online backup and verification for the LIKES 999 SQLite database.

Why a script and not ``cp``
---------------------------
Copying the ``.db`` file while the server is writing can capture a torn state
(a half-written transaction, or a missing ``-wal`` sidecar). SQLite's backup API
takes a consistent snapshot of a live database, so this script uses
``sqlite3.Connection.backup`` instead of a filesystem copy.

It also verifies the result: a backup you cannot open is not a backup.

Usage:
    python scripts/backup_db.py                      # uses LIKES999_DATABASE_URL
    python scripts/backup_db.py --db /data/likes999.db --out ./backups
    python scripts/backup_db.py --verify ./backups/likes999-20260101-120000.db

Exit code 0 means the backup (or verification) succeeded.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sqlite3

#: Tables a healthy database must contain. Used as a smoke check on a backup.
EXPECTED_TABLES = {
    "like_requests",
    "public_submissions",
    "api_clients",
    "audit_events",
    "followers",
    "counter_observations",
}


def _resolve_db_path(explicit: str | None) -> str:
    """Resolve the database file from the argument or the environment DSN."""
    if explicit:
        return explicit
    url = os.environ.get("LIKES999_DATABASE_URL", "sqlite:///./likes999.db")
    if not url.startswith("sqlite://"):
        raise SystemExit(
            f"LIKES999_DATABASE_URL no es SQLite: {url!r}. "
            "Este script solo respalda bases SQLite."
        )
    path = url[len("sqlite:///"):]
    # ``sqlite:////abs/path`` yields a leading slash we must keep.
    if url.startswith("sqlite:////"):
        path = "/" + url[len("sqlite:////"):]
    return path


def _integrity_ok(path: str) -> tuple[bool, str]:
    """Run ``PRAGMA integrity_check`` and report the result.

    A file that is not a SQLite database raises ``DatabaseError`` on the first
    statement, so that is caught here and reported as a failure rather than
    crashing: a corrupt backup must be a clean "no", not a traceback.
    """
    try:
        con = sqlite3.connect(path)
    except sqlite3.Error as exc:
        return False, f"no se pudo abrir: {exc}"
    try:
        row = con.execute("PRAGMA integrity_check").fetchone()
        result = row[0] if row else "sin resultado"
        return (result == "ok", result)
    except sqlite3.DatabaseError as exc:
        return False, f"archivo no valido: {exc}"
    finally:
        con.close()


def _tables(path: str) -> set[str]:
    try:
        con = sqlite3.connect(path)
    except sqlite3.Error:
        return set()
    try:
        return {
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    except sqlite3.DatabaseError:
        return set()
    finally:
        con.close()


def make_backup(db_path: str, out_dir: str) -> str:
    if not os.path.exists(db_path):
        raise SystemExit(f"No existe la base de datos: {db_path}")
    # A backup holds UIDs, which are personal data. Keep the directory and the
    # file private: mode 700/600, so other local users cannot read them.
    os.makedirs(out_dir, mode=0o700, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(out_dir, f"likes999-{stamp}.db")

    # Create the file with restrictive permissions before SQLite opens it, so it
    # is never briefly world-readable.
    fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)

    source = sqlite3.connect(db_path)
    target = sqlite3.connect(dest)
    try:
        # A consistent snapshot even if the server is writing.
        source.backup(target)
    finally:
        target.close()
        source.close()

    ok, detail = _integrity_ok(dest)
    missing = EXPECTED_TABLES - _tables(dest)
    size = os.path.getsize(dest)

    print(f"Respaldo creado: {dest}")
    print(f"  tamano: {size} bytes")
    print(f"  integrity_check: {detail}")
    if missing:
        print(f"  AVISO: faltan tablas esperadas: {sorted(missing)}")
    if not ok or missing:
        print("El respaldo NO es valido. No lo uses para restaurar.")
        raise SystemExit(1)
    print("Respaldo verificado: integridad correcta y tablas presentes.")
    return dest


def restore(backup_path: str, dest_path: str) -> int:
    """Restore a verified backup into a *new* database file.

    Deliberately refuses to write to an existing path. Restoring is the one
    operation that can destroy the live database, so the safe default is to
    never touch an existing file: the operator restores to a fresh path, checks
    it, and only then swaps it in with the server stopped. This makes a failed
    restore harmless to the original database.

    Returns 0 on success.
    """
    if not os.path.exists(backup_path):
        print(f"No existe el respaldo: {backup_path}")
        return 1

    # Never overwrite: an existing destination is almost always the live DB.
    if os.path.exists(dest_path):
        print(f"El destino ya existe y NO se sobrescribe: {dest_path}")
        print("Elige una ruta nueva (por ejemplo, ./restore/likes999.db).")
        return 1

    # Refuse to restore from a backup that does not verify.
    ok, detail = _integrity_ok(backup_path)
    missing = EXPECTED_TABLES - _tables(backup_path)
    if not ok or missing:
        print(f"El respaldo no es valido (integrity={detail}, faltan={sorted(missing)}).")
        print("No se restaura nada.")
        return 1

    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), mode=0o700, exist_ok=True)
    source = sqlite3.connect(backup_path)
    target = sqlite3.connect(dest_path)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()

    # Verify what we just wrote, not just the source.
    ok2, detail2 = _integrity_ok(dest_path)
    if not ok2:
        print(f"La restauracion no verifica: {detail2}")
        return 1

    print(f"Restauracion completada: {dest_path}")
    print(f"  integrity_check: {detail2}")
    print("El destino es un archivo NUEVO; la base original no se ha tocado.")
    print("Para usarlo: deten el backend y apunta LIKES999_DATABASE_URL al nuevo archivo.")
    return 0


def verify(path: str) -> int:
    if not os.path.exists(path):
        print(f"No existe el archivo: {path}")
        return 1
    ok, detail = _integrity_ok(path)
    tables = _tables(path)
    missing = EXPECTED_TABLES - tables
    print(f"Verificando: {path}")
    print(f"  integrity_check: {detail}")
    print(f"  tablas: {sorted(tables)}")
    if missing:
        print(f"  AVISO: faltan tablas esperadas: {sorted(missing)}")
    if not ok or missing:
        print("VERIFICACION FALLIDA.")
        return 1
    print("VERIFICACION OK.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Respaldo en caliente de SQLite para LIKES 999.")
    ap.add_argument("--db", help="Ruta del archivo .db (por defecto, del DSN de entorno).")
    ap.add_argument("--out", default="./backups", help="Directorio de destino de los respaldos.")
    ap.add_argument("--verify", help="Solo verifica un respaldo existente y sale.")
    ap.add_argument("--restore", help="Respaldo a restaurar (nunca sobrescribe).")
    ap.add_argument("--dest", help="Ruta NUEVA donde restaurar (con --restore).")
    args = ap.parse_args()

    if args.verify:
        return verify(args.verify)

    if args.restore:
        if not args.dest:
            print("--restore requiere --dest con una ruta NUEVA.")
            return 2
        return restore(args.restore, args.dest)

    db_path = _resolve_db_path(args.db)
    make_backup(db_path, args.out)
    print()
    print("Para restaurar (sin tocar la base actual):")
    print(f"  python scripts/backup_db.py --restore <respaldo.db> --dest ./restore/likes999.db")
    print("Comprueba el archivo restaurado y solo entonces cambia el DSN, con el")
    print("backend detenido. La restauracion NUNCA sobrescribe un archivo existente.")
    print("Conserva el respaldo en un lugar cifrado: contiene UIDs (dato personal).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
