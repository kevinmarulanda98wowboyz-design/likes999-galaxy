"""Credenciales de proveedor por usuario, cifradas con la clave del vault.

No guarda contraseñas: el endpoint de vinculación canjea email/contraseña una
vez y solo persiste el refresh token cifrado. La base es independiente de
``guests.db`` y de la base principal; por defecto vive en ``/data/wire``.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator

from cryptography.fernet import Fernet, InvalidToken

STATUS_ACTIVE = "activo"
STATUS_RELINK = "needs_relink"
STATUS_REVOKED = "revocado"

KEY_ENV = "LIKES999_USER_CREDS_KEY"
PATH_ENV = "LIKES999_USER_CREDS_DB"
VAULT_KEY_ENV = "LIKES999_WIRE_VAULT_KEY"
VAULT_PATH_ENV = "LIKES999_WIRE_VAULT"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS wire_user_creds (
    user_id     TEXT NOT NULL,
    provider    TEXT NOT NULL,
    refresh_enc BLOB NOT NULL,
    status      TEXT NOT NULL DEFAULT 'activo',
    created_at  INTEGER NOT NULL,
    last_used   INTEGER,
    failures    INTEGER NOT NULL DEFAULT 0,
    last_error  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, provider)
)
"""


class UserCredsError(RuntimeError):
    code = "creds_error"


def _default_path() -> Path:
    configured = os.environ.get(PATH_ENV, "").strip()
    if configured:
        return Path(configured)
    data_dir = Path("/data/wire")
    if data_dir.is_dir():
        return data_dir / "user_creds.db"
    return Path(tempfile.gettempdir()) / "likes999-user-creds.db"


def _fernet_key() -> str:
    for name in (KEY_ENV, VAULT_KEY_ENV):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    vault_path = os.environ.get(VAULT_PATH_ENV, "").strip()
    if vault_path:
        keyfile = Path(vault_path).with_suffix(".key")
        try:
            value = keyfile.read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
        if value:
            return value
    raise UserCredsError("creds_sin_clave")


class UserCreds:
    """Acceso cifrado a ``wire_user_creds``.

    Cada llamada abre su propia conexión: el endpoint puede ejecutarse en el
    threadpool de FastAPI sin compartir un ``sqlite3.Connection`` entre hilos.
    """

    def __init__(self, path: str | Path | None = None, *, key: str | bytes | None = None) -> None:
        raw_key = key if key is not None else _fernet_key()
        if isinstance(raw_key, str):
            raw_key = raw_key.encode("utf-8")
        try:
            self._fernet = Fernet(raw_key)
        except (TypeError, ValueError) as exc:
            raise UserCredsError("creds_clave_invalida") from exc
        self.path = Path(path or _default_path())
        self._write_lock = threading.RLock()
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute(_SCHEMA)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    @classmethod
    def from_env(cls) -> "UserCreds":
        return cls()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=5, check_same_thread=False)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def _enc(self, value: str) -> bytes:
        return self._fernet.encrypt(str(value).encode("utf-8"))

    def _dec(self, value: bytes | str) -> str:
        raw = value.encode("ascii") if isinstance(value, str) else value
        return self._fernet.decrypt(raw).decode("utf-8")

    def put(self, user_id: str | int, provider: str, refresh: str) -> None:
        token = str(refresh or "").strip()
        if not token:
            raise ValueError("refresh obligatorio")
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO wire_user_creds"
                "(user_id,provider,refresh_enc,status,created_at,last_used,failures,last_error)"
                " VALUES(?,?,?,?,?,NULL,0,'')"
                " ON CONFLICT(user_id,provider) DO UPDATE SET"
                " refresh_enc=excluded.refresh_enc, status='activo',"
                " failures=0, last_error=''",
                (
                    str(user_id),
                    str(provider),
                    self._enc(token),
                    STATUS_ACTIVE,
                    int(time.time()),
                ),
            )

    def get(self, user_id: str | int, provider: str) -> str | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT refresh_enc,status FROM wire_user_creds"
                " WHERE user_id=? AND provider=?",
                (str(user_id), str(provider)),
            ).fetchone()
        if row is None or str(row["status"]) != STATUS_ACTIVE:
            return None
        try:
            return self._dec(row["refresh_enc"])
        except (InvalidToken, ValueError, TypeError):
            return None

    def status(self, user_id: str | int, provider: str) -> str:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT refresh_enc,status FROM wire_user_creds"
                " WHERE user_id=? AND provider=?",
                (str(user_id), str(provider)),
            ).fetchone()
        if row is None:
            return "sin_cuenta"
        status = str(row["status"])
        if status != STATUS_ACTIVE:
            return status
        try:
            self._dec(row["refresh_enc"])
        except (InvalidToken, ValueError, TypeError):
            self.mark(user_id, provider, STATUS_RELINK)
            return STATUS_RELINK
        return STATUS_ACTIVE

    def rotate(self, user_id: str | int, provider: str, new_refresh: str) -> None:
        token = str(new_refresh or "").strip()
        if not token:
            return
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "UPDATE wire_user_creds SET refresh_enc=?, last_used=?,"
                " failures=0, last_error='', status='activo'"
                " WHERE user_id=? AND provider=?",
                (
                    self._enc(token),
                    int(time.time()),
                    str(user_id),
                    str(provider),
                ),
            )

    def touch(self, user_id: str | int, provider: str) -> None:
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "UPDATE wire_user_creds SET last_used=?, failures=0,"
                " last_error='', status='activo'"
                " WHERE user_id=? AND provider=?",
                (int(time.time()), str(user_id), str(provider)),
            )

    def fail(self, user_id: str | int, provider: str, error: str = "") -> str:
        with self._write_lock, closing(self._connect()) as db, db:
            row = db.execute(
                "SELECT failures,status FROM wire_user_creds"
                " WHERE user_id=? AND provider=?",
                (str(user_id), str(provider)),
            ).fetchone()
            if row is None:
                return "sin_cuenta"
            failures = int(row["failures"] or 0) + 1
            status = STATUS_RELINK if failures >= 2 else str(row["status"])
            db.execute(
                "UPDATE wire_user_creds SET failures=?, last_error=?, status=?"
                " WHERE user_id=? AND provider=?",
                (
                    failures,
                    str(error or "")[:240],
                    status,
                    str(user_id),
                    str(provider),
                ),
            )
            return status

    def mark(self, user_id: str | int, provider: str, status: str) -> None:
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "UPDATE wire_user_creds SET status=? WHERE user_id=? AND provider=?",
                (str(status), str(user_id), str(provider)),
            )

    def has(self, user_id: str | int, provider: str) -> bool:
        return self.status(user_id, provider) == STATUS_ACTIVE and self.get(
            user_id, provider
        ) is not None

    def delete(self, user_id: str | int, provider: str) -> None:
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "DELETE FROM wire_user_creds WHERE user_id=? AND provider=?",
                (str(user_id), str(provider)),
            )

    @contextmanager
    def lock(self, user_id: str | int, provider: str) -> Iterator[None]:
        key = f"{user_id}:{provider}"
        with self._locks_guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            yield


__all__ = [
    "STATUS_ACTIVE",
    "STATUS_RELINK",
    "STATUS_REVOKED",
    "UserCreds",
    "UserCredsError",
]
