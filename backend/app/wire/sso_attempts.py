"""Registro idempotente de intentos SSO por código/EAT.

El código de Garena es de un solo uso. Si el navegador reintenta el POST (o el
preview de un chat abre la URL), el segundo intento debe devolver el resultado
del primero en vez de volver a llamar a Garena. La tabla vive en la base
principal y guarda solo hashes e diagnósticos, nunca tokens ni códigos.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

from .. import db as db_module

STATE_RECEIVED = "received"
STATE_EXCHANGING = "exchanging"
STATE_EXCHANGED = "exchanged"
STATE_MAJOR_LOGIN = "major_login"
STATE_LINKED = "linked"
STATE_FAILED = "failed"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sso_attempts (
    code_hash           TEXT PRIMARY KEY,
    open_id             TEXT,
    state               TEXT NOT NULL DEFAULT 'received',
    region_used         TEXT,
    error_code          TEXT,
    result              TEXT,
    eat_ttl             INTEGER,
    eat_age             INTEGER,
    scope               TEXT,
    platform            TEXT,
    main_active_platform TEXT,
    major_status        INTEGER,
    major_len           INTEGER,
    major_hex           TEXT,
    created_at          INTEGER NOT NULL,
    updated_at          INTEGER NOT NULL
)
"""

_FIELDS = {
    "open_id",
    "state",
    "region_used",
    "error_code",
    "result",
    "eat_ttl",
    "eat_age",
    "scope",
    "platform",
    "main_active_platform",
    "major_status",
    "major_len",
    "major_hex",
}


def _db_path() -> Path:
    url = str(db_module.current_database_url() or "")
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        raise RuntimeError("sso_attempts solo soporta SQLite")
    return Path(url[len(prefix) :])


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=10.0, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout = 10000")
    return db


def init() -> None:
    with closing(_connect()) as db:
        db.execute(_SCHEMA)


def digest(value: str) -> str:
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    if data.get("result"):
        try:
            data["result"] = json.loads(data["result"])
        except (TypeError, ValueError):
            data["result"] = None
    return data


def get(code_hash: str) -> dict[str, Any] | None:
    with closing(_connect()) as db:
        return _row(
            db.execute(
                "SELECT * FROM sso_attempts WHERE code_hash=?", (code_hash,)
            ).fetchone()
        )


def claim(code_hash: str) -> tuple[bool, dict[str, Any] | None]:
    """Reclama el intento de forma atómica. ``(True, None)`` si lo ganó."""
    now = int(time.time())
    with closing(_connect()) as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute(
            "SELECT * FROM sso_attempts WHERE code_hash=?", (code_hash,)
        ).fetchone()
        if existing is not None:
            stale = (
                existing["state"] in (STATE_RECEIVED, STATE_EXCHANGING)
                and now - int(existing["updated_at"] or 0) > 120
            )
            if stale:
                db.execute(
                    "UPDATE sso_attempts SET state=?, updated_at=? WHERE code_hash=?",
                    (STATE_EXCHANGING, now, code_hash),
                )
                db.commit()
                return True, None
            db.commit()
            return False, _row(existing)
        db.execute(
            "INSERT INTO sso_attempts(code_hash,state,created_at,updated_at)"
            " VALUES(?,?,?,?)",
            (code_hash, STATE_EXCHANGING, now, now),
        )
        db.commit()
        return True, None


def update(code_hash: str, **fields: Any) -> None:
    values = {key: value for key, value in fields.items() if key in _FIELDS}
    if not values:
        return
    if "result" in values and not isinstance(values["result"], str):
        values["result"] = json.dumps(values["result"], ensure_ascii=False)
    values["updated_at"] = int(time.time())
    columns = ", ".join(f"{key}=?" for key in values)
    with closing(_connect()) as db:
        db.execute(
            f"UPDATE sso_attempts SET {columns} WHERE code_hash=?",
            (*values.values(), code_hash),
        )


def wait(code_hash: str, timeout: float = 8.0) -> dict[str, Any] | None:
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        row = get(code_hash)
        if row is not None and row.get("state") in (STATE_LINKED, STATE_FAILED):
            return row
        if time.monotonic() >= deadline:
            return row
        time.sleep(0.25)
