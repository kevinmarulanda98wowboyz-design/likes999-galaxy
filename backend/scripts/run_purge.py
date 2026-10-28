#!/usr/bin/env python3
"""Scheduled retention purge for LIKES 999 (Mision 14).

This is the *only* thing the operator (or a scheduler) has to run to apply the
retention policy. It does not contain any SQL: it calls
``app.privacy.purge_expired_data`` -- the same, tested logic the admin endpoint
uses -- so the "what we delete and when" rule keeps a single home.

Design constraints it honours:

* **No scheduler built in.** It runs once and exits. Wrapping it in cron or a
  systemd timer is the operator's explicit choice (see
  ``deploy/scheduler/``); nothing here starts a resident service.
* **Never on startup.** The application does not import this script and does not
  purge on boot.
* **One run at a time.** An exclusive ``flock`` on a lock file makes a second
  concurrent run fail fast instead of racing. The lock is released on exit even
  if the process crashes.
* **No personal data in output.** The status file and the logs record counts,
  timings and the retention windows -- never a UID, an IP, a token or any row
  content.
* **Idempotent and repeat-safe.** Running it twice in a row removes nothing the
  second time; that is a property of the underlying logic.
* **Reversible.** Nothing is installed; deleting the cron entry or stopping the
  timer disables it. ``--dry-run`` previews with no side effect.

Usage:
    python scripts/run_purge.py                 # real purge, once
    python scripts/run_purge.py --dry-run       # preview, deletes nothing
    python scripts/run_purge.py --status        # print last result and exit
    python scripts/run_purge.py --status-file /path/status.json

Exit codes:
    0  purge completed (or ``--status`` printed a stored result)
    1  purge failed (the reason is logged; the status file records the error)
    2  a run is already in progress (lock held by another process)
    3  bad usage or the database could not be opened
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app import db as db_module  # noqa: E402
from app.config import settings  # noqa: E402
from app.privacy import purge_expired_data  # noqa: E402

#: Default location of the lock file. Kept next to the database by default so a
#: single-host deployment has one obvious lock; overridable for tests.
DEFAULT_LOCK = os.environ.get("LIKES999_PURGE_LOCK", "./.purge.lock")
DEFAULT_STATUS = os.environ.get("LIKES999_PURGE_STATUS", "./.purge-status.json")


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _resolve_db_path() -> str | None:
    """Resolve the SQLite file from the environment DSN.

    Returns ``None`` for a non-SQLite DSN (e.g. PostgreSQL): in that case the
    engine is already bound to it and no path check is needed.
    """
    url = settings.database_url
    if not url.startswith("sqlite://"):
        return None
    if url.startswith("sqlite:////"):
        return "/" + url[len("sqlite:////"):]
    return url[len("sqlite:///"):]


class PurgeLock:
    """Exclusive, non-blocking advisory lock for one purge at a time.

    ``flock`` is used rather than a PID file because the kernel releases it when
    the process dies, so a crash never leaves a stale lock behind.
    """

    def __init__(self, path: str):
        self.path = path
        self._fh = None

    def acquire(self) -> bool:
        # Open with 0600 explicitly: the lock file is runtime state, not shared
        # data, and must not be world-readable/writable whatever the umask is.
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        self._fh = os.fdopen(fd, "w")
        try:
            fcntl.flock(self._fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._fh.close()
            self._fh = None
            return False
        self._fh.write(f"{os.getpid()}\n")
        self._fh.flush()
        return True

    def release(self) -> None:
        if self._fh is not None:
            try:
                fcntl.flock(self._fh, fcntl.LOCK_UN)
            finally:
                self._fh.close()
                self._fh = None

    def __enter__(self) -> "PurgeLock":
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


def _write_status(path: str, payload: dict) -> None:
    """Write the status file atomically, without personal data.

    The payload only ever contains counts, timings, retention windows and an
    error *type* -- never a UID, IP, token or row content. Atomic replace means a
    reader never sees a half-written file.
    """
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".purge-status-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(payload, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _read_status(path: str) -> dict | None:
    try:
        with open(path) as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None
    except (ValueError, OSError) as exc:
        return {"error": f"status file unreadable: {type(exc).__name__}"}


def run(*, dry_run: bool, lock_path: str, status_path: str) -> int:
    lock = PurgeLock(lock_path)
    if not lock.acquire():
        print(
            "Otra purga ya esta en curso (bloqueo activo). Se omite esta ejecucion.",
            file=sys.stderr,
        )
        return 2

    started = _utcnow()
    t0 = time.monotonic()
    try:
        session = db_module.SessionLocal()
        try:
            report = purge_expired_data(session, dry_run=dry_run)
        finally:
            session.close()
        duration_ms = int((time.monotonic() - t0) * 1000)
        payload = {
            "last_run_utc": started.isoformat(),
            "dry_run": dry_run,
            "ok": True,
            "duration_ms": duration_ms,
            **report.to_dict(),
        }
        _write_status(status_path, payload)
        print(
            f"Purga {'(simulacion)' if dry_run else ''} completada: "
            f"public_submissions={report.public_submissions} "
            f"like_requests={report.like_requests} "
            f"counter_observations={report.counter_observations} "
            f"en {duration_ms} ms"
        )
        return 0
    except Exception as exc:  # noqa: BLE001 - top-level runner must not crash
        duration_ms = int((time.monotonic() - t0) * 1000)
        # Record the error *type*, not its message: a driver error could echo a
        # row value, and the status file must stay free of personal data.
        payload = {
            "last_run_utc": started.isoformat(),
            "dry_run": dry_run,
            "ok": False,
            "duration_ms": duration_ms,
            "error": type(exc).__name__,
        }
        try:
            _write_status(status_path, payload)
        except Exception:
            print("No se pudo escribir el archivo de estado.", file=sys.stderr)
        print(
            f"La purga fallo ({type(exc).__name__}). Revisa el registro del "
            "servidor; no se completo la retencion.",
            file=sys.stderr,
        )
        return 1
    finally:
        lock.release()


def _print_status(path: str) -> int:
    status = _read_status(path)
    if status is None:
        print("Sin resultado registrado todavia.")
        return 0
    # Print only the safe, non-personal fields; never dump an unknown payload.
    safe_keys = (
        "last_run_utc",
        "dry_run",
        "ok",
        "duration_ms",
        "public_submissions",
        "like_requests",
        "counter_observations",
        "retention_days",
        "error",
    )
    for key in safe_keys:
        if key in status:
            print(f"{key}: {status[key]}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Aplica la politica de retencion de LIKES 999 una sola vez."
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Cuenta lo que se borraria y no borra nada.",
    )
    ap.add_argument(
        "--status",
        action="store_true",
        help="Muestra el ultimo resultado y sale (sin datos personales).",
    )
    ap.add_argument("--lock", default=DEFAULT_LOCK, help="Ruta del archivo de bloqueo.")
    ap.add_argument(
        "--status-file", default=DEFAULT_STATUS, help="Ruta del archivo de estado."
    )
    ap.add_argument("--db", help="Ruta del .db SQLite (por defecto, del DSN de entorno).")
    args = ap.parse_args()

    if args.status:
        return _print_status(args.status_file)

    if args.db:
        # ``--db`` is a filesystem path to a SQLite file, not a DSN.
        db_path = args.db
        db_module.reset_engine(f"sqlite:///{db_path}")
    else:
        db_path = _resolve_db_path()
    if db_path is not None and not os.path.exists(db_path):
        print(
            f"La base de datos no existe: {db_path}. No se hace nada.",
            file=sys.stderr,
        )
        return 3

    return run(dry_run=args.dry_run, lock_path=args.lock, status_path=args.status_file)


if __name__ == "__main__":
    raise SystemExit(main())
