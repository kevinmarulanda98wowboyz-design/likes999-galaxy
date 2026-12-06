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

import datetime as dt
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from . import crypto
from .pool import guests_db_path, pair_ttl_hours

GUEST_STATES = ("libre", "ocupada", "durmiendo", "quemada", "revocada")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS guest (
    uid TEXT PRIMARY KEY,
    access_token_cifrado TEXT NOT NULL,
    refresh_token_cifrado TEXT NOT NULL,
    key_version TEXT NOT NULL,
    region TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('libre','ocupada','durmiendo','quemada','revocada')),
    cooldown_until TEXT NOT NULL,
    last_used_at TEXT NOT NULL DEFAULT '',
    creado_en TEXT NOT NULL,
    token_blob_cifrado TEXT NOT NULL DEFAULT '',
    caduca_en TEXT NOT NULL DEFAULT '',
    refresh_caduca_en TEXT NOT NULL DEFAULT '',
    blob_reconstruido INTEGER NOT NULL DEFAULT 0,
    game_uid TEXT NOT NULL DEFAULT '',
    origen TEXT NOT NULL DEFAULT 'propio'
        CHECK (origen IN ('propio','voluntario','api')),
    login_ref_cifrado TEXT NOT NULL DEFAULT '',
    guest_password TEXT NOT NULL DEFAULT '',
    likes_dia INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS like_sent (
    guest_uid TEXT NOT NULL,
    target_uid TEXT NOT NULL,
    order_id TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'enviado'
        CHECK (state IN ('reservado','enviado','fallido')),
    PRIMARY KEY (guest_uid, target_uid)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_guest_state ON guest(state, cooldown_until);
CREATE TABLE IF NOT EXISTS like_target_lock (
    target_uid TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    tomado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dispatch_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    paused_until TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
"""


#: Columnas que T-26/T-27 añadieron a ``guest``. Las bases de T-05 no las
#: tienen y se añaden en sitio: nunca se reescribe una fila.
_GUEST_COLUMNS = (
    ("token_blob_cifrado", "TEXT NOT NULL DEFAULT ''"),
    ("caduca_en", "TEXT NOT NULL DEFAULT ''"),
    ("refresh_caduca_en", "TEXT NOT NULL DEFAULT ''"),
    ("blob_reconstruido", "INTEGER NOT NULL DEFAULT 0"),
    ("game_uid", "TEXT NOT NULL DEFAULT ''"),
    # T-43: bases anteriores conservan la guarda en codigo (SQLite no puede
    # anadir un CHECK sin reconstruir la tabla).
    ("origen", "TEXT NOT NULL DEFAULT 'propio'"),
    ("login_ref_cifrado", "TEXT NOT NULL DEFAULT ''"),
    # T-48: contraseña del invitado en modo `credencial` (AES-GCM).
    ("guest_password", "TEXT NOT NULL DEFAULT ''"),
    # T-50: techo medido por cuenta (0 = sin dato; se usa el default).
    ("likes_dia", "INTEGER NOT NULL DEFAULT 0"),
)


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    _migrate_like_sent_state(conn)
    _migrate_guest_columns(conn)


def _migrate_guest_columns(conn: sqlite3.Connection) -> None:
    """T-26/T-27: añade columnas que falten; no-op al repetirse."""
    columns = {str(row["name"]) for row in conn.execute("PRAGMA table_info(guest)")}
    for name, ddl in _GUEST_COLUMNS:
        if name not in columns:
            conn.execute(f"ALTER TABLE guest ADD COLUMN {name} {ddl}")


def _migrate_like_sent_state(conn: sqlite3.Connection) -> None:
    """Bases de T-05: anade ``state`` sin reescribir filas existentes."""
    columns = {
        str(row["name"]) for row in conn.execute("PRAGMA table_info(like_sent)")
    }
    if "state" not in columns:
        conn.execute(
            "ALTER TABLE like_sent ADD COLUMN state TEXT NOT NULL DEFAULT 'enviado'"
        )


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
    token_blob_cifrado: str = ""
    caduca_en: str = ""
    refresh_caduca_en: str = ""
    blob_reconstruido: bool = False
    game_uid: str = ""
    origen: str = "propio"
    login_ref_cifrado: str = ""
    guest_password: str = ""
    likes_dia: int = 0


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


def state_of(conn: sqlite3.Connection, uid: str) -> str | None:
    row = conn.execute("SELECT state FROM guest WHERE uid = ?", (str(uid),)).fetchone()
    return None if row is None else str(row["state"])


def insert_guest(conn: sqlite3.Connection, row: GuestRow) -> None:
    conn.execute(
        "INSERT INTO guest (uid, access_token_cifrado, refresh_token_cifrado,"
        " key_version, region, state, cooldown_until, last_used_at, creado_en,"
        " token_blob_cifrado, caduca_en, refresh_caduca_en, blob_reconstruido, game_uid,"
        " origen, login_ref_cifrado, guest_password, likes_dia)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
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
            row.token_blob_cifrado,
            row.caduca_en,
            row.refresh_caduca_en,
            1 if row.blob_reconstruido else 0,
            row.game_uid,
            row.origen,
            row.login_ref_cifrado,
            row.guest_password,
            int(row.likes_dia or 0),
        ),
    )


def replace_guest(conn: sqlite3.Connection, row: GuestRow) -> None:
    conn.execute(
        "UPDATE guest SET access_token_cifrado=?, refresh_token_cifrado=?,"
        " key_version=?, region=?, state=?, cooldown_until=?, last_used_at=?,"
        " creado_en=?, token_blob_cifrado=?, caduca_en=?, refresh_caduca_en=?,"
        " blob_reconstruido=?, game_uid=?, origen=?, login_ref_cifrado=?,"
        " guest_password=?, likes_dia=? WHERE uid=?",
        (
            row.access_token_cifrado,
            row.refresh_token_cifrado,
            row.key_version,
            row.region,
            row.state,
            row.cooldown_until,
            row.last_used_at,
            row.creado_en,
            row.token_blob_cifrado,
            row.caduca_en,
            row.refresh_caduca_en,
            1 if row.blob_reconstruido else 0,
            row.game_uid,
            row.origen,
            row.login_ref_cifrado,
            row.guest_password,
            int(row.likes_dia or 0),
            row.uid,
        ),
    )


def update_tokens(
    conn: sqlite3.Connection,
    guest_uid: str,
    *,
    access_token: str,
    refresh_token: str = "",
) -> None:
    """T-48: guarda los tokens que devolvió un refresco por credenciales."""
    row = conn.execute(
        "SELECT key_version FROM guest WHERE uid=?", (str(guest_uid),)
    ).fetchone()
    if row is None:
        return
    version = str(row["key_version"])
    access_blob, _ = crypto.encrypt(str(access_token), version=version)
    if str(refresh_token or "").strip():
        refresh_blob, _ = crypto.encrypt(str(refresh_token), version=version)
        conn.execute(
            "UPDATE guest SET access_token_cifrado=?, refresh_token_cifrado=?"
            " WHERE uid=?",
            (access_blob, refresh_blob, str(guest_uid)),
        )
        return
    conn.execute(
        "UPDATE guest SET access_token_cifrado=? WHERE uid=?",
        (access_blob, str(guest_uid)),
    )


def already_liked(conn: sqlite3.Connection, guest_uid: str, target_uid: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM like_sent WHERE guest_uid=? AND target_uid=?",
        (str(guest_uid), str(target_uid)),
    ).fetchone()
    return row is not None


__all__ = [
    "GUEST_STATES",
    "mark_revoked",
    "mask_login_ref",
    "update_tokens",
    "GuestRow",
    "SCHEMA_SQL",
    "acquire_target_lock",
    "already_liked",
    "breaker_open",
    "breaker_state",
    "claim",
    "confirm_like",
    "connect",
    "drop_reservation",
    "ensure_schema",
    "has_reservation",
    "insert_guest",
    "mark_burned",
    "mark_success",
    "purge_burned",
    "record_dispatch_result",
    "refresh_idle",
    "release",
    "release_target_lock",
    "replace_guest",
    "reserve_like",
    "state_of",
]


# --------------------------------------------------------------------------- #
# T-05 — reclamo y ciclo de vida
# --------------------------------------------------------------------------- #
def _iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).isoformat()


def claim(
    conn: sqlite3.Connection,
    target_uid: str,
    *,
    region: str = "",
    now: dt.datetime,
    ttl_hours: int | None = None,
) -> str | None:
    """Toma un guest libre para ``target_uid`` o devuelve ``None``.

    ``BEGIN IMMEDIATE`` serializa la eleccion entre procesos: dos pedidos
    concurrentes no pueden recibir el mismo guest. Filtros: ``state='libre'``,
    cooldown vencido, **sin** fila en ``like_sent`` para ese target (reservada o
    enviada) y **misma region** que el target (T-13).

    T-34: con ``ttl_hours`` (o ``LIKES999_LIKE_PAIR_TTL_HOURS``) mayor que 0, un
    par ``enviado`` mas viejo que la ventana deja de excluir al guest. Con ``0``
    (default) el par es permanente, como siempre.
    """
    moment = _iso(now)
    ttl = pair_ttl_hours(ttl_hours)
    if ttl > 0:
        cutoff = _iso(now - dt.timedelta(hours=ttl))
        params: list[object] = [moment, str(target_uid), cutoff]
        sql = (
            "SELECT uid FROM guest"
            " WHERE state='libre'"
            "   AND region != ''"
            "   AND (cooldown_until = '' OR cooldown_until <= ?)"
            # Una reserva (state != 'enviado') sigue bloqueando siempre: pudo
            # haberse enviado y no se reenvia sola.
            "   AND uid NOT IN (SELECT guest_uid FROM like_sent"
            "                   WHERE target_uid = ?"
            "                     AND (state != 'enviado' OR sent_at > ?))"
        )
    else:
        params = [moment, str(target_uid)]
        sql = (
            "SELECT uid FROM guest"
            " WHERE state='libre'"
            "   AND region != ''"
            "   AND (cooldown_until = '' OR cooldown_until <= ?)"
            "   AND uid NOT IN (SELECT guest_uid FROM like_sent WHERE target_uid = ?)"
        )
    if str(region or "").strip():
        sql += "   AND region = ?"
        params.append(str(region).strip().upper())
    sql += " ORDER BY last_used_at ASC, uid ASC LIMIT 1"
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(sql, tuple(params)).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            return None
        conn.execute(
            "UPDATE guest SET state='ocupada', last_used_at=? WHERE uid=?",
            (moment, row["uid"]),
        )
        conn.execute("COMMIT")
        return str(row["uid"])
    except Exception:
        conn.execute("ROLLBACK")
        raise


def reserve_like(
    conn: sqlite3.Connection,
    guest_uid: str,
    target_uid: str,
    order_id: str,
    *,
    now: dt.datetime,
    ttl_hours: int | None = None,
) -> bool:
    """T-12: reserva el par ANTES de la llamada. ``False`` si ya existia.

    T-34: con un TTL mayor que 0, un par ``enviado`` mas viejo que la ventana se
    reutiliza (UPDATE a ``reservado`` con ``sent_at`` nuevo) en vez de rechazar
    el envio. Una reserva **nunca** caduca: pudo haberse enviado y se trata como
    incierta hasta que alguien la resuelva.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        exists = conn.execute(
            "SELECT state, sent_at FROM like_sent WHERE guest_uid=? AND target_uid=?",
            (str(guest_uid), str(target_uid)),
        ).fetchone()
        if exists is not None:
            ttl = pair_ttl_hours(ttl_hours)
            expired = (
                ttl > 0
                and str(exists["state"]) == "enviado"
                and str(exists["sent_at"] or "")
                <= _iso(now - dt.timedelta(hours=ttl))
            )
            if not expired:
                conn.execute("ROLLBACK")
                return False
            conn.execute(
                "UPDATE like_sent SET state='reservado', sent_at=?, order_id=?"
                " WHERE guest_uid=? AND target_uid=?",
                (_iso(now), str(order_id), str(guest_uid), str(target_uid)),
            )
            conn.execute("COMMIT")
            return True
        conn.execute(
            "INSERT INTO like_sent (guest_uid, target_uid, order_id, sent_at, state)"
            " VALUES (?,?,?,?,'reservado')",
            (str(guest_uid), str(target_uid), str(order_id), _iso(now)),
        )
        conn.execute("COMMIT")
        return True
    except Exception:
        conn.execute("ROLLBACK")
        raise


def confirm_like(
    conn: sqlite3.Connection, guest_uid: str, target_uid: str, *, now: dt.datetime
) -> None:
    """2xx: la reserva pasa a ``enviado`` (sigue bloqueando el par)."""
    conn.execute(
        "UPDATE like_sent SET state='enviado', sent_at=? WHERE guest_uid=? AND target_uid=?",
        (_iso(now), str(guest_uid), str(target_uid)),
    )


def drop_reservation(conn: sqlite3.Connection, guest_uid: str, target_uid: str) -> None:
    """Fallo limpio (sin 2xx y sin duda): la reserva se retira."""
    conn.execute(
        "DELETE FROM like_sent WHERE guest_uid=? AND target_uid=? AND state='reservado'",
        (str(guest_uid), str(target_uid)),
    )


def has_reservation(conn: sqlite3.Connection, target_uid: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM like_sent WHERE target_uid=? AND state='reservado'",
        (str(target_uid),),
    ).fetchone()
    return row is not None


def acquire_target_lock(
    conn: sqlite3.Connection, target_uid: str, order_id: str, *, now: dt.datetime
) -> bool:
    """T-12: un solo worker por target. Reentrante para el mismo ``order_id``."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(
            "SELECT order_id FROM like_target_lock WHERE target_uid=?",
            (str(target_uid),),
        ).fetchone()
        if row is not None:
            same = str(row["order_id"]) == str(order_id)
            conn.execute("ROLLBACK")
            return same
        conn.execute(
            "INSERT INTO like_target_lock (target_uid, order_id, tomado_en) VALUES (?,?,?)",
            (str(target_uid), str(order_id), _iso(now)),
        )
        conn.execute("COMMIT")
        return True
    except Exception:
        conn.execute("ROLLBACK")
        raise


def release_target_lock(conn: sqlite3.Connection, target_uid: str, order_id: str) -> None:
    conn.execute(
        "DELETE FROM like_target_lock WHERE target_uid=? AND order_id=?",
        (str(target_uid), str(order_id)),
    )


def release(conn: sqlite3.Connection, guest_uid: str, *, now: dt.datetime) -> None:
    """Devuelve el guest a ``libre`` tras un fallo limpio (sin quemarlo)."""
    conn.execute(
        "UPDATE guest SET state='libre', last_used_at=? WHERE uid=? AND state='ocupada'",
        (_iso(now), str(guest_uid)),
    )


def mark_revoked(conn: sqlite3.Connection, guest_uid: str, *, now: dt.datetime) -> None:
    """T-43: el voluntario cerro sesion. No esta quemado, esta **revocado**."""
    conn.execute(
        "UPDATE guest SET state='revocada', last_used_at=? WHERE uid=?",
        (_iso(now), str(guest_uid)),
    )


def mask_login_ref(conn: sqlite3.Connection, guest_uid: str) -> str:
    """Presencia del login_ref sin revelarlo: ``si``/``no``."""
    row = conn.execute(
        "SELECT login_ref_cifrado FROM guest WHERE uid=?", (str(guest_uid),)
    ).fetchone()
    if row is None:
        return "no"
    return "si" if str(row["login_ref_cifrado"] or "").strip() else "no"


def mark_burned(conn: sqlite3.Connection, guest_uid: str, *, now: dt.datetime) -> None:
    conn.execute(
        "UPDATE guest SET state='quemada', last_used_at=? WHERE uid=?",
        (_iso(now), str(guest_uid)),
    )


def mark_success(
    conn: sqlite3.Connection,
    guest_uid: str,
    target_uid: str,
    order_id: str,
    *,
    now: dt.datetime,
    cooldown_hours: int = 6,
) -> None:
    """2xx: la reserva pasa a ``enviado`` y el guest descansa ``cooldown_hours``.

    El par ``(guest, target)`` queda quemado **para siempre** por la PK de
    ``like_sent``; el guest sigue vivo para otros targets tras el cooldown.
    """
    moment = _iso(now)
    until = _iso(now + dt.timedelta(hours=int(cooldown_hours)))
    conn.execute("BEGIN IMMEDIATE")
    try:
        cursor = conn.execute(
            "UPDATE like_sent SET state='enviado', sent_at=?"
            " WHERE guest_uid=? AND target_uid=?",
            (moment, str(guest_uid), str(target_uid)),
        )
        if int(cursor.rowcount or 0) == 0:
            # Sin reserva previa (llamador directo): se registra el par igual.
            conn.execute(
                "INSERT INTO like_sent (guest_uid, target_uid, order_id, sent_at, state)"
                " VALUES (?,?,?,?,'enviado')",
                (str(guest_uid), str(target_uid), str(order_id), moment),
            )
        conn.execute(
            "UPDATE guest SET state='libre', cooldown_until=?, last_used_at=? WHERE uid=?",
            (until, moment, str(guest_uid)),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


# --------------------------------------------------------------------------- #
# T-15 — cortacircuitos persistente
# --------------------------------------------------------------------------- #
def breaker_state(conn: sqlite3.Connection) -> tuple[int, str]:
    row = conn.execute(
        "SELECT consecutive_failures, paused_until FROM dispatch_state WHERE id=1"
    ).fetchone()
    if row is None:
        return 0, ""
    return int(row["consecutive_failures"] or 0), str(row["paused_until"] or "")


def breaker_open(conn: sqlite3.Connection, *, now: dt.datetime) -> bool:
    _, paused_until = breaker_state(conn)
    return bool(paused_until) and str(paused_until) > _iso(now)


def record_dispatch_result(
    conn: sqlite3.Connection,
    *,
    ok: bool,
    now: dt.datetime,
    threshold: int = 5,
    pause_minutes: int = 15,
) -> dict:
    """Un exito reinicia el contador; un fallo suma. A los 5, pausa 15 min."""
    failures, paused_until = breaker_state(conn)
    moment = _iso(now)
    if ok:
        failures, paused_until = 0, ""
    else:
        failures += 1
        if failures >= max(1, int(threshold)):
            paused_until = _iso(now + dt.timedelta(minutes=int(pause_minutes)))
    conn.execute(
        "INSERT INTO dispatch_state (id, consecutive_failures, paused_until, updated_at)"
        " VALUES (1,?,?,?) ON CONFLICT(id) DO UPDATE SET"
        " consecutive_failures=excluded.consecutive_failures,"
        " paused_until=excluded.paused_until, updated_at=excluded.updated_at",
        (failures, paused_until, moment),
    )
    return {
        "consecutive_failures": failures,
        "paused_until": paused_until,
        "paused": bool(paused_until) and paused_until > moment,
    }


def refresh_idle(
    conn: sqlite3.Connection,
    *,
    now: dt.datetime,
    refresh,
    idle_hours: int = 72,
) -> dict:
    """Job 12 h: guests ``libre`` sin uso > ``idle_hours`` pasan a ``durmiendo``
    y se refrescan. Un refresco fallido los quema (sin reintentos infinitos).
    """
    cutoff = _iso(now - dt.timedelta(hours=int(idle_hours)))
    rows = conn.execute(
        "SELECT uid, refresh_token_cifrado, key_version FROM guest"
        " WHERE state='libre' AND last_used_at != '' AND last_used_at < ?",
        (cutoff,),
    ).fetchall()
    counts = {"revisados": len(rows), "refrescados": 0, "quemados": 0}
    for row in rows:
        conn.execute("UPDATE guest SET state='durmiendo' WHERE uid=?", (row["uid"],))
        try:
            token = crypto.decrypt(row["refresh_token_cifrado"], version=row["key_version"])
            ok = bool(refresh(str(row["uid"]), token))
        except Exception:
            ok = False
        if ok:
            conn.execute(
                "UPDATE guest SET state='libre', last_used_at=? WHERE uid=?",
                (_iso(now), row["uid"]),
            )
            counts["refrescados"] += 1
        else:
            mark_burned(conn, str(row["uid"]), now=now)
            counts["quemados"] += 1
    return counts


def purge_burned(conn: sqlite3.Connection, *, now: dt.datetime, days: int = 7) -> int:
    """Job 24 h: borra guests quemados hace mas de ``days`` dias."""
    cutoff = _iso(now - dt.timedelta(days=int(days)))
    cursor = conn.execute(
        "DELETE FROM guest WHERE state='quemada' AND last_used_at < ?", (cutoff,)
    )
    return int(cursor.rowcount or 0)
