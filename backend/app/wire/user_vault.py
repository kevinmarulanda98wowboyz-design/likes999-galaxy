"""Credenciales de proveedor por usuario, cifradas con la clave del vault.

No guarda contraseñas: el endpoint de vinculación canjea email/contraseña una
vez y solo persiste el refresh token cifrado. La base es independiente de
``guests.db`` y de la base principal; por defecto vive en ``/data/wire``.
"""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path
from collections.abc import Callable
from typing import Iterator

from cryptography.fernet import Fernet, InvalidToken

STATUS_ACTIVE = "activo"
STATUS_RELINK = "needs_relink"
STATUS_REVOKED = "revocado"
STATE_ACTIVE = "active"
STATE_STALE = "stale"
STATE_RELINK = "needs_relink"
RETRY_LADDER = (300, 900, 3600, 10800, 21600)

KEY_ENV = "LIKES999_USER_CREDS_KEY"
PATH_ENV = "LIKES999_USER_CREDS_DB"
VAULT_KEY_ENV = "LIKES999_WIRE_VAULT_KEY"
VAULT_PATH_ENV = "LIKES999_WIRE_VAULT"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS wire_user_creds (
    user_id     TEXT NOT NULL,
    provider    TEXT NOT NULL,
    alias       TEXT NOT NULL DEFAULT 'default',
    refresh_enc BLOB NOT NULL,
    password_enc BLOB,
    status      TEXT NOT NULL DEFAULT 'activo',
    garena_uid  TEXT,
    nivel       INTEGER,
    region      TEXT,
    created_at  INTEGER NOT NULL,
    last_used   INTEGER,
    failures    INTEGER NOT NULL DEFAULT 0,
    last_error  TEXT NOT NULL DEFAULT '',
    external_uid TEXT,
    lock_region TEXT,
    jwt_exp     INTEGER,
    state       TEXT NOT NULL DEFAULT 'active',
    retry_at    INTEGER,
    last_verified_at INTEGER,
    health      INTEGER NOT NULL DEFAULT 100,
    jwt_enc     BLOB,
    jwt_iat     INTEGER,
    jwt_source  TEXT,
    jwt_hash    TEXT,
    ingested_at INTEGER,
    PRIMARY KEY (user_id, provider, alias)
);

CREATE TABLE IF NOT EXISTS farm_devices (
    uid         TEXT PRIMARY KEY,
    device_id   TEXT NOT NULL UNIQUE,
    updated_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS ingest_events (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      INTEGER NOT NULL,
    ip      TEXT NOT NULL,
    alias   TEXT NOT NULL,
    source  TEXT NOT NULL,
    ok      INTEGER NOT NULL,
    code    TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_ingest_events_ts ON ingest_events(ts);

CREATE TABLE IF NOT EXISTS source_health (
    source      TEXT PRIMARY KEY,
    ok          INTEGER NOT NULL DEFAULT 0,
    fail        INTEGER NOT NULL DEFAULT 0,
    last_error  TEXT NOT NULL DEFAULT '',
    updated_at  INTEGER NOT NULL
);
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
            db.executescript(_SCHEMA)
            self._migrate_alias(db)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    @classmethod
    def from_env(cls) -> "UserCreds":
        return cls()

    @staticmethod
    def _migrate_alias(db: sqlite3.Connection) -> None:
        columns = {str(row["name"]) for row in db.execute("PRAGMA table_info(wire_user_creds)")}
        if "alias" not in columns:
            db.execute("ALTER TABLE wire_user_creds RENAME TO wire_user_creds_old")
            db.executescript(_SCHEMA)
            db.execute(
                "INSERT INTO wire_user_creds"
                "(user_id,provider,alias,refresh_enc,status,garena_uid,nivel,region,"
                "created_at,last_used,failures,last_error)"
                " SELECT user_id,provider,'default',refresh_enc,status,NULL,NULL,NULL,"
                "created_at,last_used,failures,last_error FROM wire_user_creds_old"
            )
            db.execute("DROP TABLE wire_user_creds_old")
            return
        for name, ddl in (
            ("garena_uid", "TEXT"),
            ("nivel", "INTEGER"),
            ("region", "TEXT"),
            ("external_uid", "TEXT"),
            ("lock_region", "TEXT"),
            ("jwt_exp", "INTEGER"),
            ("state", "TEXT NOT NULL DEFAULT 'active'"),
            ("retry_at", "INTEGER"),
            ("last_verified_at", "INTEGER"),
            ("password_enc", "BLOB"),
            ("health", "INTEGER NOT NULL DEFAULT 100"),
            ("jwt_enc", "BLOB"),
            ("jwt_iat", "INTEGER"),
            ("jwt_source", "TEXT"),
            ("jwt_hash", "TEXT"),
            ("ingested_at", "INTEGER"),
        ):
            if name not in columns:
                db.execute(f"ALTER TABLE wire_user_creds ADD COLUMN {name} {ddl}")
        db.execute("UPDATE OR IGNORE wire_user_creds SET alias='default' WHERE alias=''")
        db.execute("DELETE FROM wire_user_creds WHERE alias=''")
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_wire_user_creds_jwt_hash"
            " ON wire_user_creds(jwt_hash) WHERE jwt_hash IS NOT NULL"
        )
        db.execute(
            "UPDATE wire_user_creds SET jwt_source='limitelike'"
            " WHERE provider='garena' AND jwt_source IS NULL AND refresh_enc IS NOT NULL"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS source_health ("
            " source TEXT PRIMARY KEY, ok INTEGER NOT NULL DEFAULT 0,"
            " fail INTEGER NOT NULL DEFAULT 0, last_error TEXT NOT NULL DEFAULT '',"
            " updated_at INTEGER NOT NULL)"
        )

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

    @staticmethod
    def _alias(value: str | None) -> str:
        return str(value or "").strip() or "default"

    def put(
        self,
        user_id: str | int,
        provider: str,
        refresh: str,
        alias: str = "default",
        *,
        uid: str = "",
        nivel: int | None = None,
        region: str = "",
        external_uid: str = "",
        lock_region: str = "",
        jwt_exp: int | None = None,
        password: str = "",
    ) -> None:
        token = str(refresh or "").strip()
        if not token:
            raise ValueError("refresh obligatorio")
        name = self._alias(alias)
        with self._write_lock, closing(self._connect()) as db, db:
            if uid:
                owner = db.execute(
                    "SELECT user_id,alias FROM wire_user_creds"
                    " WHERE provider=? AND garena_uid=? AND user_id<>? LIMIT 1",
                    (str(provider), str(uid), str(user_id)),
                ).fetchone()
                if owner is not None:
                    raise UserCredsError("cuenta_ya_en_pool")
                db.execute(
                    "DELETE FROM wire_user_creds"
                    " WHERE user_id=? AND provider=? AND garena_uid=? AND alias<>?",
                    (str(user_id), str(provider), str(uid), name),
                )
            db.execute(
                "INSERT INTO wire_user_creds"
                "(user_id,provider,alias,refresh_enc,password_enc,status,garena_uid,nivel,region,"
                "created_at,last_used,failures,last_error,external_uid,lock_region,"
                "jwt_exp,state,retry_at,last_verified_at,health)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,NULL,0,'',?,?,?, 'active',NULL,?,100)"
                " ON CONFLICT(user_id,provider,alias) DO UPDATE SET"
                " refresh_enc=excluded.refresh_enc, status='activo',"
                " garena_uid=excluded.garena_uid, nivel=excluded.nivel,"
                " region=excluded.region, failures=0, last_error='',"
                " external_uid=COALESCE(NULLIF(excluded.external_uid,''),"
                " wire_user_creds.external_uid),"
                " lock_region=COALESCE(NULLIF(excluded.lock_region,''),"
                " wire_user_creds.lock_region),"
                " jwt_exp=COALESCE(excluded.jwt_exp, wire_user_creds.jwt_exp),"
                " password_enc=COALESCE(excluded.password_enc, wire_user_creds.password_enc),"
                " state='active', retry_at=NULL, health=100,"
                " last_verified_at=excluded.last_verified_at",
                (
                    str(user_id),
                    str(provider),
                    name,
                    self._enc(token),
                    self._enc(password) if str(password or "").strip() else None,
                    STATUS_ACTIVE,
                    str(uid or ""),
                    nivel,
                    str(region or "").upper(),
                    int(time.time()),
                    str(external_uid or ""),
                    str(lock_region or region or "").upper(),
                    int(jwt_exp) if jwt_exp else None,
                    int(time.time()),
                ),
            )

    def get(self, user_id: str | int, provider: str, alias: str = "") -> str | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT refresh_enc,status,state FROM wire_user_creds"
                " WHERE user_id=? AND provider=? AND alias=?",
                (str(user_id), str(provider), self._alias(alias)),
            ).fetchone()
        if (
            row is None
            or str(row["status"]) != STATUS_ACTIVE
            or str(row["state"] or STATE_ACTIVE) != STATE_ACTIVE
        ):
            return None
        try:
            return self._dec(row["refresh_enc"])
        except (InvalidToken, ValueError, TypeError):
            return None

    def set_password(
        self, user_id: str | int, provider: str, alias: str, password: str
    ) -> None:
        value = str(password or "").strip()
        if not value:
            return
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "UPDATE wire_user_creds SET password_enc=?, health=100,"
                " failures=0, last_error='', state='active', retry_at=NULL"
                " WHERE user_id=? AND provider=? AND alias=?",
                (
                    self._enc(value),
                    str(user_id),
                    str(provider),
                    self._alias(alias),
                ),
            )

    def get_password(self, user_id: str | int, provider: str, alias: str = "") -> str:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT password_enc FROM wire_user_creds"
                " WHERE user_id=? AND provider=? AND alias=?",
                (str(user_id), str(provider), self._alias(alias)),
            ).fetchone()
        if row is None or row["password_enc"] is None:
            return ""
        try:
            return self._dec(row["password_enc"])
        except (InvalidToken, ValueError, TypeError):
            return ""

    def status(self, user_id: str | int, provider: str, alias: str = "") -> str:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT refresh_enc,status FROM wire_user_creds"
                " WHERE user_id=? AND provider=? AND alias=?",
                (str(user_id), str(provider), self._alias(alias)),
            ).fetchone()
        if row is None:
            return "sin_cuenta"
        status = str(row["status"])
        if status != STATUS_ACTIVE:
            return status
        try:
            self._dec(row["refresh_enc"])
        except (InvalidToken, ValueError, TypeError):
            self.mark(user_id, provider, STATUS_RELINK, alias=alias)
            return STATUS_RELINK
        return STATUS_ACTIVE

    def rotate(
        self,
        user_id: str | int,
        provider: str,
        new_refresh: str,
        alias: str = "",
    ) -> None:
        token = str(new_refresh or "").strip()
        if not token:
            return
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "UPDATE wire_user_creds SET refresh_enc=?, last_used=?,"
                " failures=0, last_error='', status='activo', state='active',"
                " retry_at=NULL, last_verified_at=?"
                " WHERE user_id=? AND provider=? AND alias=?",
                (
                    self._enc(token),
                    int(time.time()),
                    int(time.time()),
                    str(user_id),
                    str(provider),
                    self._alias(alias),
                ),
            )

    def touch(self, user_id: str | int, provider: str, alias: str = "") -> None:
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "UPDATE wire_user_creds SET last_used=?, failures=0,"
                " last_error='', status='activo', state='active', retry_at=NULL,"
                " last_verified_at=?, health=MIN(100,health+2)"
                " WHERE user_id=? AND provider=? AND alias=?",
                (
                    int(time.time()),
                    int(time.time()),
                    str(user_id),
                    str(provider),
                    self._alias(alias),
                ),
            )

    def fail(
        self,
        user_id: str | int,
        provider: str,
        error: str = "",
        alias: str = "",
        *,
        transient: bool = False,
        code: str = "",
    ) -> str:
        with self._write_lock, closing(self._connect()) as db, db:
            row = db.execute(
                "SELECT failures,status,state,health FROM wire_user_creds"
                " WHERE user_id=? AND provider=? AND alias=?",
                (str(user_id), str(provider), self._alias(alias)),
            ).fetchone()
            if row is None:
                return "sin_cuenta"
            fatal = str(code) in ("BR_PLATFORM_INVALID_OPENID", "BR_LOGIN_VERSION_NOT_ALLOW")
            failures = 0 if fatal else int(row["failures"] or 0) + 1
            health = max(0, int(row["health"] or 100) - 15)
            if fatal or failures >= 6:
                status = STATUS_RELINK
                state = STATE_RELINK
                retry_at = None
            elif health < 40:
                status = STATUS_ACTIVE
                state = "quarantine"
                retry_at = int(time.time()) + 6 * 3600
            else:
                status = STATUS_ACTIVE
                state = STATE_STALE
                retry_at = int(time.time()) + RETRY_LADDER[min(failures - 1, len(RETRY_LADDER) - 1)]
            db.execute(
                "UPDATE wire_user_creds SET failures=?, last_error=?, status=?,"
                " state=?, retry_at=?, health=? WHERE user_id=? AND provider=? AND alias=?",
                (
                    failures,
                    str(error or "")[:240],
                    status,
                    state,
                    retry_at,
                    health,
                    str(user_id),
                    str(provider),
                    self._alias(alias),
                ),
            )
            return status

    def mark(
        self,
        user_id: str | int,
        provider: str,
        status: str,
        alias: str = "",
    ) -> None:
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "UPDATE wire_user_creds SET status=?, state=?, retry_at=NULL"
                " WHERE user_id=? AND provider=? AND alias=?",
                (
                    str(status),
                    STATE_ACTIVE if str(status) == STATUS_ACTIVE else STATE_RELINK,
                    str(user_id),
                    str(provider),
                    self._alias(alias),
                ),
            )

    def has(self, user_id: str | int, provider: str, alias: str = "") -> bool:
        return self.status(user_id, provider, alias=alias) == STATUS_ACTIVE and self.get(
            user_id, provider, alias=alias
        ) is not None

    def list_active_accounts(self, provider: str) -> list[dict]:
        """Sesiones activas con uid, nivel y región, sin exponer el token en logs."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT user_id,alias,refresh_enc,garena_uid,nivel,region"
                " FROM wire_user_creds WHERE provider=? AND status=?"
                " AND (COALESCE(state,'active')='active'"
                " OR (state IN ('stale','quarantine') AND retry_at IS NOT NULL AND retry_at<=?))"
                " ORDER BY user_id,alias",
                (str(provider), STATUS_ACTIVE, int(time.time())),
            ).fetchall()
        out: list[dict] = []
        for row in rows:
            try:
                out.append(
                    {
                        "user_id": str(row["user_id"]),
                        "alias": str(row["alias"]),
                        "token": self._dec(row["refresh_enc"]),
                        "uid": str(row["garena_uid"] or ""),
                        "nivel": int(row["nivel"]) if row["nivel"] is not None else None,
                        "region": str(row["region"] or "").upper(),
                    }
                )
            except (InvalidToken, ValueError, TypeError):
                continue
        return out

    def find_account_by_uid(self, provider: str, uid: str) -> dict | None:
        """Busca una cuenta activa por UID de Garena, sin importar el dueño."""
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT user_id,alias,garena_uid,nivel,region"
                " FROM wire_user_creds"
                " WHERE provider=? AND garena_uid=? AND status=? LIMIT 1",
                (str(provider), str(uid), STATUS_ACTIVE),
            ).fetchone()
        if row is None:
            return None
        return {
            "user_id": str(row["user_id"]),
            "alias": str(row["alias"]),
            "uid": str(row["garena_uid"] or ""),
            "nivel": int(row["nivel"]) if row["nivel"] is not None else None,
            "region": str(row["region"] or "").upper(),
        }

    def find_any_account_by_uid(self, provider: str, uid: str) -> dict | None:
        """Cuenta por UID aunque esté en ``needs_relink``; para reingesta."""
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT user_id,alias,garena_uid,nivel,region,status,state"
                " FROM wire_user_creds"
                " WHERE provider=? AND garena_uid=? LIMIT 1",
                (str(provider), str(uid)),
            ).fetchone()
        if row is None:
            return None
        return {
            "user_id": str(row["user_id"]),
            "alias": str(row["alias"]),
            "uid": str(row["garena_uid"] or ""),
            "nivel": int(row["nivel"]) if row["nivel"] is not None else None,
            "region": str(row["region"] or "").upper(),
            "status": str(row["status"]),
            "state": str(row["state"] or STATE_ACTIVE),
        }

    def find_region_by_open_id(self, provider: str, open_id: str) -> str:
        """Región guardada para un ``open_id`` ya vinculado, sin exponer tokens."""
        target = str(open_id or "").strip()
        if not target:
            return ""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT refresh_enc,region FROM wire_user_creds"
                " WHERE provider=? AND status=?",
                (str(provider), STATUS_ACTIVE),
            ).fetchall()
        for row in rows:
            try:
                data = json.loads(self._dec(row["refresh_enc"]))
            except (InvalidToken, ValueError, TypeError):
                continue
            if isinstance(data, dict) and str(data.get("open_id") or "") == target:
                return str(row["region"] or "").upper()
        return ""

    def bind_device(self, uid: str, device_id: str) -> str:
        """Fija un device por UID de Garena.

        El mismo UID no puede cambiar de device y un device no puede servir a
        dos UIDs. Es la política que evita que la granja parezca una cuenta
        nueva en cada renovación.
        """
        account = str(uid or "").strip()
        device = str(device_id or "").strip()
        if not account or not device:
            raise UserCredsError("device_invalido")
        with self._write_lock, closing(self._connect()) as db, db:
            current = db.execute(
                "SELECT device_id FROM farm_devices WHERE uid=?", (account,)
            ).fetchone()
            if current is not None and str(current["device_id"]) != device:
                raise UserCredsError("device_mismatch")
            owner = db.execute(
                "SELECT uid FROM farm_devices WHERE device_id=?", (device,)
            ).fetchone()
            if owner is not None and str(owner["uid"]) != account:
                raise UserCredsError("device_in_use")
            db.execute(
                "INSERT INTO farm_devices(uid,device_id,updated_at) VALUES(?,?,?)"
                " ON CONFLICT(uid) DO UPDATE SET device_id=excluded.device_id,"
                " updated_at=excluded.updated_at",
                (account, device, int(time.time())),
            )
        return device

    def device_for(self, uid: str) -> str:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT device_id FROM farm_devices WHERE uid=?", (str(uid or ""),)
            ).fetchone()
        return str(row["device_id"]) if row is not None else ""

    def find_by_alias(self, provider: str, alias: str) -> dict | None:
        """Fila por alias, sin descifrar tokens."""
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT user_id,alias,garena_uid,nivel,region,status,state,"
                "jwt_exp,jwt_iat,jwt_source,jwt_hash,ingested_at"
                " FROM wire_user_creds WHERE provider=? AND alias=? LIMIT 1",
                (str(provider), self._alias(alias)),
            ).fetchone()
        if row is None:
            return None
        return {
            "user_id": str(row["user_id"]),
            "alias": str(row["alias"]),
            "uid": str(row["garena_uid"] or ""),
            "nivel": int(row["nivel"]) if row["nivel"] is not None else None,
            "region": str(row["region"] or "").upper(),
            "status": str(row["status"]),
            "state": str(row["state"] or STATE_ACTIVE),
            "jwt_exp": int(row["jwt_exp"]) if row["jwt_exp"] is not None else None,
            "jwt_iat": int(row["jwt_iat"]) if row["jwt_iat"] is not None else None,
            "jwt_source": str(row["jwt_source"] or ""),
            "jwt_hash": str(row["jwt_hash"] or ""),
            "ingested_at": int(row["ingested_at"]) if row["ingested_at"] is not None else None,
        }

    def has_jwt_hash(self, provider: str, jwt_hash: str) -> bool:
        return self.find_by_jwt_hash(provider, jwt_hash) is not None

    def find_by_jwt_hash(self, provider: str, jwt_hash: str) -> dict | None:
        """Dueño de un JWT ya ingerido, para distinguir replay de reingesta."""
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT user_id,alias,garena_uid,jwt_source,jwt_exp"
                " FROM wire_user_creds WHERE provider=? AND jwt_hash=? LIMIT 1",
                (str(provider), str(jwt_hash)),
            ).fetchone()
        if row is None:
            return None
        return {
            "user_id": str(row["user_id"]),
            "alias": str(row["alias"]),
            "uid": str(row["garena_uid"] or ""),
            "source": str(row["jwt_source"] or ""),
            "jwt_exp": int(row["jwt_exp"] or 0),
        }

    def ingest_jwt(
        self,
        user_id: str | int,
        provider: str,
        alias: str,
        *,
        uid: str,
        jwt: str,
        jwt_iat: int,
        jwt_exp: int,
        source: str,
        jwt_hash: str,
        session_store: str,
    ) -> None:
        """Guarda un JWT ya validado y actualiza la sesión del pool."""
        with self._write_lock, closing(self._connect()) as db, db:
            replay = db.execute(
                "SELECT user_id,alias FROM wire_user_creds"
                " WHERE provider=? AND jwt_hash=? LIMIT 1",
                (str(provider), str(jwt_hash)),
            ).fetchone()
            if replay is not None:
                raise UserCredsError("jwt_replay")
            cur = db.execute(
                "UPDATE wire_user_creds SET refresh_enc=?, jwt_enc=?, status=?,"
                " state='active', jwt_exp=?, jwt_iat=?, jwt_source=?, jwt_hash=?,"
                " ingested_at=?, last_verified_at=?, retry_at=NULL, failures=0,"
                " last_error='', health=100"
                " WHERE user_id=? AND provider=? AND alias=? AND garena_uid=?",
                (
                    self._enc(session_store),
                    self._enc(str(jwt)),
                    STATUS_ACTIVE,
                    int(jwt_exp),
                    int(jwt_iat),
                    str(source),
                    str(jwt_hash),
                    int(time.time()),
                    int(time.time()),
                    str(user_id),
                    str(provider),
                    self._alias(alias),
                    str(uid),
                ),
            )
            if cur.rowcount != 1:
                raise UserCredsError("cuenta_no_encontrada")

    def get_session_store(self, alias: str, provider: str = "garena") -> str:
        """Sesión cifrada completa; el renovador la necesita para refrescar."""
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT refresh_enc FROM wire_user_creds"
                " WHERE provider=? AND alias=? LIMIT 1",
                (str(provider), self._alias(alias)),
            ).fetchone()
        if row is None or row["refresh_enc"] is None:
            return ""
        try:
            return self._dec(row["refresh_enc"])
        except (InvalidToken, ValueError, TypeError):
            return ""

    def get_session(
        self,
        alias: str,
        provider: str = "garena",
        resolvers: dict[str, Callable[[str], object]] | None = None,
    ) -> dict | None:
        """Sesión por alias: JWT vigente y luego las fuentes configuradas.

        ``resolvers`` permite enchufar native/farm/limitelike sin que el vault
        dependa de ellos. Cada resolver recibe el alias y devuelve un token,
        una ``GarenaSession`` o ``None``.
        """
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT jwt_enc,jwt_exp,jwt_source,refresh_enc,status,state"
                " FROM wire_user_creds WHERE provider=? AND alias=? LIMIT 1",
                (str(provider), self._alias(alias)),
            ).fetchone()
        if row is None or str(row["status"]) != STATUS_ACTIVE:
            return None
        jwt_exp = int(row["jwt_exp"] or 0)
        if row["jwt_enc"] is not None and jwt_exp > int(time.time()) + 1800:
            try:
                return {
                    "kind": "jwt",
                    "token": self._dec(row["jwt_enc"]),
                    "source": str(row["jwt_source"] or ""),
                    "exp": jwt_exp,
                }
            except (InvalidToken, ValueError, TypeError):
                pass
        order = str(os.environ.get("LIKES999_AUTH_SOURCES", "") or "").split(",")
        for source in (item.strip() for item in order):
            resolver = (resolvers or {}).get(source)
            if not callable(resolver):
                continue
            try:
                value = resolver(alias)
            except Exception:
                continue
            if value is None:
                continue
            if isinstance(value, str):
                return {"kind": "resolved", "token": value, "source": source, "exp": 0}
            return {
                "kind": "resolved",
                "token": getattr(value, "jwt", "") or getattr(value, "access_token", ""),
                "source": source,
                "exp": int(getattr(value, "expires_at", 0) or 0),
            }
        try:
            return {
                "kind": "session",
                "token": self._dec(row["refresh_enc"]),
                "source": str(row["jwt_source"] or ""),
                "exp": jwt_exp,
            }
        except (InvalidToken, ValueError, TypeError):
            return None

    def effective_state(self, alias: str, provider: str = "garena") -> str:
        """Estado calculado: active, expiring o needs_relink."""
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT status,state,jwt_exp,refresh_enc FROM wire_user_creds"
                " WHERE provider=? AND alias=? LIMIT 1",
                (str(provider), self._alias(alias)),
            ).fetchone()
        if row is None:
            return "sin_cuenta"
        now = int(time.time())
        exp = int(row["jwt_exp"] or 0)
        if exp > now + 1800:
            return "active"
        if exp > now:
            return "expiring"
        if row["refresh_enc"] is not None and str(row["status"]) == STATUS_ACTIVE:
            return "expiring"
        return "needs_relink"

    def ingest_rate_limited(self, alias: str, ip: str) -> tuple[bool, int]:
        """1 ingesta por alias/5 min y 60/hora por IP."""
        now = int(time.time())
        with closing(self._connect()) as db:
            alias_hits = db.execute(
                "SELECT COUNT(*) AS n FROM ingest_events"
                " WHERE alias=? AND ts>?",
                (self._alias(alias), now - 300),
            ).fetchone()
            ip_hits = db.execute(
                "SELECT COUNT(*) AS n FROM ingest_events"
                " WHERE ip=? AND ts>?",
                (str(ip), now - 3600),
            ).fetchone()
        if int(alias_hits["n"] or 0) >= 1:
            return False, 300
        if int(ip_hits["n"] or 0) >= 60:
            return False, 3600
        return True, 0

    def record_ingest(
        self, *, ip: str, alias: str, source: str, ok: bool, code: str = ""
    ) -> None:
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO ingest_events(ts,ip,alias,source,ok,code)"
                " VALUES(?,?,?,?,?,?)",
                (
                    int(time.time()),
                    str(ip),
                    self._alias(alias),
                    str(source),
                    1 if ok else 0,
                    str(code or "")[:80],
                ),
            )

    def record_source_result(self, source: str, ok: bool, error: str = "") -> None:
        """Contador persistente por fuente para el tablero del renovador."""
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO source_health(source,ok,fail,last_error,updated_at)"
                " VALUES(?,?,?,?,?)"
                " ON CONFLICT(source) DO UPDATE SET"
                " ok=source_health.ok+excluded.ok,"
                " fail=source_health.fail+excluded.fail,"
                " last_error=CASE WHEN excluded.last_error<>''"
                " THEN excluded.last_error ELSE source_health.last_error END,"
                " updated_at=excluded.updated_at",
                (
                    str(source),
                    1 if ok else 0,
                    0 if ok else 1,
                    str(error or "")[:160],
                    int(time.time()),
                ),
            )

    def ingest_health(self) -> dict:
        """Conteo por fuente, tasa de fallo y último error por fuente."""
        now = int(time.time())
        with closing(self._connect()) as db:
            accounts = db.execute(
                "SELECT COALESCE(NULLIF(jwt_source,''),'sin_fuente') AS source,"
                " COUNT(*) AS n, MIN(jwt_iat) AS oldest"
                " FROM wire_user_creds WHERE provider='garena' AND status=?"
                " GROUP BY source",
                (STATUS_ACTIVE,),
            ).fetchall()
            events = db.execute(
                "SELECT source, COUNT(*) AS n, SUM(CASE WHEN ok=0 THEN 1 ELSE 0 END) AS failed"
                " FROM ingest_events WHERE ts>? GROUP BY source",
                (now - 86_400,),
            ).fetchall()
            counters = db.execute(
                "SELECT source,ok,fail,last_error,updated_at FROM source_health"
            ).fetchall()
        by_source: dict[str, dict] = {}
        for row in accounts:
            oldest = int(row["oldest"]) if row["oldest"] is not None else None
            by_source[str(row["source"])] = {
                "cuentas": int(row["n"] or 0),
                "oldest_iat": oldest,
                "oldest_age_s": now - oldest if oldest is not None else None,
            }
        for row in events:
            item = by_source.setdefault(str(row["source"]), {"cuentas": 0, "oldest_iat": None})
            total = int(row["n"] or 0)
            failed = int(row["failed"] or 0)
            item.update(
                {
                    "eventos": total,
                    "fallos": failed,
                    "tasa_fallo": round(failed / total, 4) if total else 0.0,
                }
            )
        for row in counters:
            item = by_source.setdefault(
                str(row["source"]), {"cuentas": 0, "oldest_iat": None, "oldest_age_s": None}
            )
            item.update(
                {
                    "fuente_ok": int(row["ok"] or 0),
                    "fuente_fail": int(row["fail"] or 0),
                    "last_error": str(row["last_error"] or ""),
                    "last_updated": int(row["updated_at"] or 0),
                }
            )
        return {"generated_at": now, "sources": by_source}

    def list_expiring(self, provider: str, within: int = 7200) -> list[dict]:
        """Cuentas activas cuyo JWT vence dentro de ``within`` segundos.

        No descifra tokens: la granja sólo necesita saber a quién renovar.
        """
        horizon = int(time.time()) + max(0, int(within))
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT c.user_id,c.alias,c.garena_uid,c.region,c.jwt_exp,"
                " d.device_id FROM wire_user_creds c"
                " LEFT JOIN farm_devices d ON d.uid=c.garena_uid"
                " WHERE c.provider=? AND c.status=?"
                " AND COALESCE(c.state,'active') IN ('active','stale')"
                " AND c.jwt_exp IS NOT NULL AND c.jwt_exp<=?"
                " ORDER BY c.jwt_exp ASC LIMIT 500",
                (str(provider), STATUS_ACTIVE, horizon),
            ).fetchall()
        return [
            {
                "user_id": str(row["user_id"]),
                "alias": str(row["alias"]),
                "uid": str(row["garena_uid"] or ""),
                "region": str(row["region"] or "").upper(),
                "jwt_exp": int(row["jwt_exp"] or 0),
                "device_id": str(row["device_id"] or ""),
            }
            for row in rows
        ]

    def list_relink(self, provider: str) -> list[dict]:
        """Cuentas que ya no pueden renovarse solas y piden revincular."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT user_id,alias,garena_uid,region,status,state,jwt_exp,last_error,"
                "last_verified_at FROM wire_user_creds"
                " WHERE provider=? AND status<>?"
                " ORDER BY user_id,alias LIMIT 500",
                (str(provider), STATUS_ACTIVE),
            ).fetchall()
        return [
            {
                "user_id": str(row["user_id"]),
                "alias": str(row["alias"]),
                "uid": str(row["garena_uid"] or ""),
                "region": str(row["region"] or "").upper(),
                "status": str(row["status"]),
                "state": str(row["state"] or ""),
                "jwt_exp": int(row["jwt_exp"] or 0),
                "last_error": str(row["last_error"] or ""),
                "last_verified_at": int(row["last_verified_at"] or 0),
            }
            for row in rows
        ]

    def list_user_accounts(self, user_id: str | int, provider: str) -> list[dict]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT user_id,alias,refresh_enc,garena_uid,nivel,region"
                " FROM wire_user_creds"
                " WHERE user_id=? AND provider=? AND status=?"
                " AND (COALESCE(state,'active')='active'"
                " OR (state IN ('stale','quarantine') AND retry_at IS NOT NULL AND retry_at<=?))"
                " ORDER BY alias",
                (str(user_id), str(provider), STATUS_ACTIVE, int(time.time())),
            ).fetchall()
        out: list[dict] = []
        for row in rows:
            try:
                out.append(
                    {
                        "user_id": str(row["user_id"]),
                        "alias": str(row["alias"]),
                        "token": self._dec(row["refresh_enc"]),
                        "uid": str(row["garena_uid"] or ""),
                        "nivel": int(row["nivel"]) if row["nivel"] is not None else None,
                        "region": str(row["region"] or "").upper(),
                    }
                )
            except (InvalidToken, ValueError, TypeError):
                continue
        return out

    def list_user_accounts_with_status(
        self, user_id: str | int, provider: str
    ) -> list[dict]:
        """Metadatos de todas las cuentas del usuario, incluidas las que
        necesitan revincular. No descifra ni devuelve tokens."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT user_id,alias,garena_uid,nivel,region,status,failures,last_error,"
                "state,retry_at,external_uid,lock_region,jwt_exp,health,last_verified_at"
                " FROM wire_user_creds WHERE user_id=? AND provider=? ORDER BY alias",
                (str(user_id), str(provider)),
            ).fetchall()
        return [
            {
                "user_id": str(row["user_id"]),
                "alias": str(row["alias"]),
                "uid": str(row["garena_uid"] or ""),
                "nivel": int(row["nivel"]) if row["nivel"] is not None else None,
                "region": str(row["region"] or "").upper(),
                "status": str(row["status"]),
                "failures": int(row["failures"] or 0),
                "last_error": str(row["last_error"] or ""),
                "state": str(row["state"] or STATE_ACTIVE),
                "retry_at": int(row["retry_at"]) if row["retry_at"] is not None else None,
                "external_uid": str(row["external_uid"] or ""),
                "lock_region": str(row["lock_region"] or ""),
                "jwt_exp": int(row["jwt_exp"]) if row["jwt_exp"] is not None else None,
                "health": int(row["health"] or 0),
                "last_verified_at": int(row["last_verified_at"] or 0),
            }
            for row in rows
        ]

    def status_counts(self, provider: str) -> dict[str, int]:
        """Conteo por estado para mostrar el pool completo sin exponer cuentas."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT status,COUNT(*) AS n FROM wire_user_creds"
                " WHERE provider=? GROUP BY status",
                (str(provider),),
            ).fetchall()
        counts = {str(row["status"]): int(row["n"]) for row in rows}
        counts["total"] = sum(counts.values())
        return counts

    def list_active(self, provider: str) -> list[tuple[str, str]]:
        """Devuelve ``(user_id, valor_descifrado)`` de las cuentas activas."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT user_id,refresh_enc FROM wire_user_creds"
                " WHERE provider=? AND status=? ORDER BY user_id,alias",
                (str(provider), STATUS_ACTIVE),
            ).fetchall()
        out: list[tuple[str, str]] = []
        for row in rows:
            try:
                out.append((str(row["user_id"]), self._dec(row["refresh_enc"])))
            except (InvalidToken, ValueError, TypeError):
                continue
        return out

    def list_active_aliases(self, provider: str) -> list[tuple[str, str, str]]:
        """Sesiones activas: ``(user_id, alias, valor_descifrado)``."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT user_id,alias,refresh_enc FROM wire_user_creds"
                " WHERE provider=? AND status=? ORDER BY user_id,alias",
                (str(provider), STATUS_ACTIVE),
            ).fetchall()
        out: list[tuple[str, str, str]] = []
        for row in rows:
            try:
                out.append(
                    (
                        str(row["user_id"]),
                        str(row["alias"]),
                        self._dec(row["refresh_enc"]),
                    )
                )
            except (InvalidToken, ValueError, TypeError):
                continue
        return out

    def list_user(self, user_id: str | int, provider: str) -> list[tuple[str, str]]:
        """Sesiones activas de un usuario: ``(alias, valor_descifrado)``."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT alias,refresh_enc FROM wire_user_creds"
                " WHERE user_id=? AND provider=? AND status=? ORDER BY alias",
                (str(user_id), str(provider), STATUS_ACTIVE),
            ).fetchall()
        out: list[tuple[str, str]] = []
        for row in rows:
            try:
                out.append((str(row["alias"]), self._dec(row["refresh_enc"])))
            except (InvalidToken, ValueError, TypeError):
                continue
        return out

    def delete(self, user_id: str | int, provider: str, alias: str = "") -> None:
        with self._write_lock, closing(self._connect()) as db, db:
            db.execute(
                "DELETE FROM wire_user_creds"
                " WHERE user_id=? AND provider=? AND alias=?",
                (str(user_id), str(provider), self._alias(alias)),
            )

    @contextmanager
    def lock(self, user_id: str | int, provider: str, alias: str = "") -> Iterator[None]:
        key = f"{user_id}:{provider}:{self._alias(alias)}"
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
