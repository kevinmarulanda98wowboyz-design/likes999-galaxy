"""``guests.db`` — esquema y operaciones base.

El pool es un fichero SQLite propio (no la base de la aplicacion): un guest
quemado no debe arrastrar la base principal, y el dueño puede respaldarlo o
borrarlo por separado.

Esquema (T-05):

* ``guest``: una fila por cuenta de invitado. Tokens cifrados (AES-GCM).
* ``like_sent``: PK ``(guest_uid, target_uid)`` — un guest likea a un target
  **una vez en su vida**. Es la garantia contra el doble like, no un log.

Este modulo solo contiene DDL y lectura/escritura basica. La politica de
reclamo y el ciclo de vida viven en :mod:`app.guests.worker`.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .pool import guests_db_path

GUEST_STATES = ("libre", "ocupada", "durmiendo", "quemada")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS guest (
    uid TEXT PRIMARY KEY,
    access_token_cifrado TEXT NOT NULL,
    refresh_token_cifrado TEXT NOT NULL,
    key_version TEXT NOT NULL,
    region TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('libre','ocupada','durmiendo','quemada')),
    cooldown_until TEXT NOT NULL,
    last_used_at TEXT NOT NULL DEFAULT '',
    creado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS like_sent (
    guest_uid TEXT NOT NULL,
    target_uid TEXT NOT NULL,
    order_id TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    PRIMARY KEY (guest_uid, target_uid)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_guest_state ON guest(state, cooldown_until);
"""


@dataclass(frozen=True)
class GuestRow:
    uid: str
    region: str
    access_token_cifrado: str
    refresh_token_cifrado: str
    key_version: str
    creado_en: str
    state: str = "libre"
    cooldown_until: str = ""
    last_used_at: str = ""


def connect(path: str | Path | None = None, *, create: bool = False) -> sqlite3.Connection:
    """Abre ``guests.db``. ``create=False`` no crea ficheros."""
    target = Path(path) if path else guests_db_path()
    if not create and not target.exists():
        raise FileNotFoundError(str(target))
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)


def state_of(conn: sqlite3.Connection, uid: str) -> str | None:
    row = conn.execute("SELECT state FROM guest WHERE uid = ?", (str(uid),)).fetchone()
    return None if row is None else str(row["state"])


def insert_guest(conn: sqlite3.Connection, row: GuestRow) -> None:
    conn.execute(
        "INSERT INTO guest (uid, access_token_cifrado, refresh_token_cifrado,"
        " key_version, region, state, cooldown_until, last_used_at, creado_en)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (
            row.uid,
            row.access_token_cifrado,
            row.refresh_token_cifrado,
            row.key_version,
            row.region,
            row.state,
            row.cooldown_until,
            row.last_used_at,
            row.creado_en,
        ),
    )


def replace_guest(conn: sqlite3.Connection, row: GuestRow) -> None:
    conn.execute(
        "UPDATE guest SET access_token_cifrado=?, refresh_token_cifrado=?,"
        " key_version=?, region=?, state=?, cooldown_until=?, last_used_at=?,"
        " creado_en=? WHERE uid=?",
        (
            row.access_token_cifrado,
            row.refresh_token_cifrado,
            row.key_version,
            row.region,
            row.state,
            row.cooldown_until,
            row.last_used_at,
            row.creado_en,
            row.uid,
        ),
    )


def already_liked(conn: sqlite3.Connection, guest_uid: str, target_uid: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM like_sent WHERE guest_uid=? AND target_uid=?",
        (str(guest_uid), str(target_uid)),
    ).fetchone()
    return row is not None


__all__ = [
    "GUEST_STATES",
    "GuestRow",
    "SCHEMA_SQL",
    "already_liked",
    "connect",
    "ensure_schema",
    "insert_guest",
    "replace_guest",
    "state_of",
]
