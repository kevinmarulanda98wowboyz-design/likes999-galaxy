"""Pool de likes Garena: una cuenta aporta un like por objetivo y día.

Reglas:
* un par ``(cuenta, objetivo)`` se usa una vez por día;
* cada cuenta tiene un tope de objetivos distintos por día;
* una cuenta que devuelve ``+0`` dos veces queda ``sospechosa``;
* el like solo se marca si el contador sube, nunca por un ``200``;
* la región sale de ``lock_region`` de la sesión, no del pedido.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..guests import garena, register
from ..providers.limitelike import LimiteLikeProvider
from . import garena_link, provider_code
from .garena_link import GarenaSession, refresh_session
from .user_vault import UserCreds

DEFAULT_DB = "/data/wire/like_pool.db"
DEFAULT_DAILY_CAP = 20
DEFAULT_MIN_LEVEL = 8
PAUSE_SECONDS = 3.0

logger = logging.getLogger("likes999.like_pool")

_run_lock = threading.Lock()
_account_locks: dict[str, threading.Lock] = {}
_account_locks_guard = threading.Lock()
_probe_cache: dict[str, tuple[float, bool, str]] = {}
_probe_lock = threading.Lock()


@contextmanager
def _account_lock(uid: str):
    """Serializa login/refresh/send de una misma cuenta Garena."""
    key = str(uid or "").strip()
    with _account_locks_guard:
        lock = _account_locks.setdefault(key, threading.Lock())
    with lock:
        yield


class LikePoolError(RuntimeError):
    code = "like_pool_error"


@dataclass
class PoolSession:
    user_id: str
    garena: GarenaSession
    alias: str = ""
    nivel: int | None = None

    @property
    def uid(self) -> str:
        return str(self.garena.uid or "").strip()

    @property
    def account_id(self) -> str:
        """UID de juego del JWT; ``uid`` puede ser el external de Facebook."""
        claims = garena_link.jwt_claims(self.garena.jwt)
        return str(claims.get("account_id") or self.uid or "").strip()

    @property
    def region(self) -> str:
        return str(self.garena.region or "").strip().upper()


@dataclass
class LikeOutcome:
    ok: bool
    delta: int | None
    reason: str = ""
    before: int | None = None
    after: int | None = None


def db_path(path: str | Path | None = None) -> Path:
    raw = str(path or os.environ.get("LIKES999_LIKE_POOL_DB") or DEFAULT_DB)
    return Path(raw).expanduser()


def _connect(path: str | Path | None = None) -> sqlite3.Connection:
    target = db_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(target), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS like_pairs (
          dia TEXT NOT NULL,
          sender_uid TEXT NOT NULL,
          target_uid TEXT NOT NULL,
          PRIMARY KEY (dia, sender_uid, target_uid)
        );
        CREATE TABLE IF NOT EXISTS like_orders (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id TEXT NOT NULL,
          target_uid TEXT NOT NULL,
          region TEXT NOT NULL DEFAULT '',
          objetivo INTEGER NOT NULL,
          entregados INTEGER NOT NULL DEFAULT 0,
          estado TEXT NOT NULL DEFAULT 'cola',
          creado INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sender_daily (
          dia TEXT NOT NULL,
          uid TEXT NOT NULL,
          objetivos INTEGER NOT NULL DEFAULT 0,
          fallos INTEGER NOT NULL DEFAULT 0,
          sospechosa INTEGER NOT NULL DEFAULT 0,
          PRIMARY KEY (dia, uid)
        );
        """
    )
    columns = {str(row["name"]) for row in db.execute("PRAGMA table_info(like_orders)")}
    migrations = {
        "cost_credits": "INTEGER NOT NULL DEFAULT 0",
        "likes_before": "INTEGER",
        "likes_after": "INTEGER",
        "refunded_credits": "INTEGER NOT NULL DEFAULT 0",
    }
    for name, ddl in migrations.items():
        if name not in columns:
            db.execute(f"ALTER TABLE like_orders ADD COLUMN {name} {ddl}")
    return db


def enqueue_order(
    user_id: str | int,
    target_uid: str,
    objetivo: int,
    *,
    region: str = "",
    cost_credits: int = 0,
    path: str | Path | None = None,
) -> int:
    target = str(target_uid or "").strip()
    if not target.isdigit():
        raise LikePoolError("uid_invalido")
    want = max(1, min(int(objetivo), 1000))
    with closing(_connect(path)) as db, db:
        cur = db.execute(
            "INSERT INTO like_orders(user_id,target_uid,region,objetivo,creado,cost_credits)"
            " VALUES(?,?,?,?,?,?)",
            (
                str(user_id),
                target,
                str(region or "").upper(),
                want,
                int(time.time()),
                max(0, int(cost_credits)),
            ),
        )
        return int(cur.lastrowid)


def min_level() -> int:
    raw = str(os.environ.get("LIKES999_POOL_MIN_LEVEL", DEFAULT_MIN_LEVEL)).strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return DEFAULT_MIN_LEVEL


def daily_cap() -> int:
    raw = str(os.environ.get("LIKES999_LIKE_DAILY_CAP", DEFAULT_DAILY_CAP)).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_DAILY_CAP


def load_sessions(creds: UserCreds) -> list[PoolSession]:
    out: list[PoolSession] = []
    accounts = getattr(creds, "list_active_accounts", None)
    if accounts is not None:
        entries = [
            {
                "user_id": item["user_id"],
                "alias": item["alias"],
                "token": item["token"],
                "uid": item.get("uid", ""),
                "nivel": item.get("nivel"),
                "region": item.get("region", ""),
            }
            for item in accounts("garena")
        ]
    else:
        entries = [
            {"user_id": user_id, "alias": "", "token": raw, "uid": "", "nivel": None, "region": ""}
            for user_id, raw in creds.list_active("garena")
        ]
    seen: set[str] = set()
    for item in entries:
        try:
            session = GarenaSession.from_store(item["token"])
        except (ValueError, TypeError):
            continue
        if session.uid in seen:
            continue
        seen.add(session.uid)
        if item["region"] and not session.region:
            session.region = str(item["region"]).upper()
        nivel = item.get("nivel")
        if nivel is not None and int(nivel) < min_level():
            continue
        if session.uid and session.jwt and garena_link.session_is_fresh(session, margin=0):
            out.append(
                PoolSession(
                    user_id=item["user_id"],
                    garena=session,
                    alias=item["alias"],
                    nivel=nivel,
                )
            )
    out.sort(key=lambda item: garena_link.jwt_expires_at(item.garena.jwt), reverse=True)
    return out


def user_sessions(creds: UserCreds, user_id: str | int) -> list[PoolSession]:
    out: list[PoolSession] = []
    accounts = getattr(creds, "list_user_accounts", None)
    if accounts is not None:
        entries = accounts(user_id, "garena")
    else:
        entries = [
            {"alias": alias, "token": raw, "nivel": None, "region": ""}
            for alias, raw in creds.list_user(user_id, "garena")
        ]
    for item in entries:
        try:
            session = GarenaSession.from_store(item["token"])
        except (ValueError, TypeError):
            continue
        if item.get("region") and not session.region:
            session.region = str(item["region"]).upper()
        if session.uid and session.jwt and garena_link.session_is_fresh(session, margin=0):
            out.append(
                PoolSession(
                    user_id=str(user_id),
                    garena=session,
                    alias=item["alias"],
                    nivel=item.get("nivel"),
                )
            )
    return out


def available_for_target(
    creds: UserCreds,
    target: str,
    *,
    path: str | Path | None = None,
    day: str | None = None,
) -> dict:
    """Cuenta cuántas sesiones pueden likear hoy a ``target`` y por qué no."""
    sessions = load_sessions(creds)
    dia = day or dt.datetime.now(dt.timezone.utc).date().isoformat()
    cap = daily_cap()
    out = {
        "disponibles": 0,
        "auto_like": 0,
        "par_usado": 0,
        "sospechosas": 0,
        "cap": 0,
        "cuentas": len(sessions),
    }
    with closing(_connect(path)) as db:
        for session in sessions:
            if session.account_id == target:
                out["auto_like"] += 1
                continue
            if _pair_used(db, dia, session.uid, target):
                out["par_usado"] += 1
                continue
            row = _sender_row(db, dia, session.uid)
            if int(row["sospechosa"] or 0):
                out["sospechosas"] += 1
                continue
            if int(row["objetivos"] or 0) >= cap:
                out["cap"] += 1
                continue
            out["disponibles"] += 1
    return out


def capacity(
    creds: UserCreds | None = None,
    *,
    path: str | Path | None = None,
    day: str | None = None,
) -> dict:
    vault = creds or UserCreds.from_env()
    sessions = load_sessions(vault)
    dia = day or dt.datetime.now(dt.timezone.utc).date().isoformat()
    with closing(_connect(path)) as db:
        rows = db.execute(
            "SELECT uid FROM sender_daily WHERE dia=? AND sospechosa=1", (dia,)
        ).fetchall()
    suspicious = {str(row["uid"]) for row in rows}
    active = [session for session in sessions if session.uid not in suspicious]
    cap = daily_cap()
    counts: dict[str, int] = {}
    counter = getattr(vault, "status_counts", None)
    if callable(counter):
        try:
            counts = counter("garena")
        except Exception:
            counts = {}
    return {
        "cuentas": len(active),
        "cuentas_activas": len(active),
        "cuentas_totales": int(counts.get("total", len(sessions))),
        "cuentas_relink": int(counts.get("needs_relink", 0)),
        "limite_diario": cap,
        "capacidad": len(active) * cap,
        "capacidad_hoy": len(active) * cap,
        "capacidad_objetivo": len(active),
        "sospechosas": len(sessions) - len(active),
    }


def probe_like_route(
    creds: UserCreds | None = None,
    *,
    sessions: list[PoolSession] | None = None,
    ttl: float = 300.0,
    timeout: float = 8.0,
) -> tuple[bool, str]:
    """¿La ruta de like de Garena responde? No envía ningún like.

    El GET sin cuerpo se usa como sonda: 5xx es la ruta bloqueada o caída,
    4xx es una ruta viva que rechaza el verbo. El resultado se cachea para no
    castigar cada pedido con una petición extra.
    """
    vault = creds or UserCreds.from_env()
    if sessions is None:
        sessions = load_sessions(vault)
        if not sessions:
            return False, "sin_cuentas"
    sessions = [s for s in sessions if getattr(s, "garena", None) is not None]
    if not sessions:
        return True, "sin_sesion_valida"
    key = "|".join(session.uid for session in sessions[:3])
    now = time.time()
    with _probe_lock:
        cached = _probe_cache.get(key)
    if cached is not None and now - cached[0] < max(0.0, float(ttl)):
        return cached[1], cached[2]

    reason = "sin_respuesta"
    for session in sessions[:3]:
        client = garena.GarenaClient(timeout=timeout, retries=0)
        if session.garena.server_url:
            client.base_url = session.garena.server_url
        try:
            client.probe_like(session.garena.jwt, session.region)
        except garena.GarenaServerError:
            reason = "http_5xx"
            break
        except garena.GarenaTransportError:
            reason = "transporte"
            continue
        except garena.GarenaAuthError:
            reason = "auth"
            continue
        except garena.GarenaRejectedError:
            with _probe_lock:
                _probe_cache[key] = (now, True, "ok")
            return True, "ok"
        except Exception as exc:  # noqa: BLE001 — una cuenta no decide por todas
            reason = type(exc).__name__
            continue
        with _probe_lock:
            _probe_cache[key] = (now, True, "ok")
        return True, "ok"

    with _probe_lock:
        _probe_cache[key] = (now, False, reason)
    return False, reason


def configured_sources() -> list[str]:
    """Fuentes de autenticación declaradas por el operador."""
    raw = str(os.environ.get("LIKES999_AUTH_SOURCES", "limitelike") or "")
    valid = {"native", "farm", "limitelike", "manual"}
    return [item.strip() for item in raw.split(",") if item.strip() in valid]


def provider_ready() -> bool:
    """Hay una fuente configurada y un code listo para usarse."""
    return bool(configured_sources()) and bool(provider_code.get_code())


def primary_source() -> str:
    sources = configured_sources()
    return sources[0] if sources else ""


def _provider_sender(
    measure: Callable[[str, str], int | None] | None = None,
) -> Callable[[str, str], LikeOutcome] | None:
    code = provider_code.get_code()
    if not code:
        return None
    provider = LimiteLikeProvider(lambda: provider_code.get_code(), poll_attempts=20, poll_interval=2.0)

    def send(target: str, region: str) -> LikeOutcome:
        before = measure(target, region) if measure is not None else None
        try:
            result = asyncio.run(
                provider.send(
                    target,
                    region or "US",
                    independent_before=before,
                    measure=measure,
                    allow_reported=False,
                )
            )
        except Exception as exc:  # noqa: BLE001 — el proveedor no tumba la cola
            return LikeOutcome(False, None, type(exc).__name__)
        if result.status == "rejected":
            provider_code.clear_code()
            logger.warning("LimiteLike rechazó el código; se borra para no cobrar sin respaldo")
        before = result.likes_before
        after = result.likes_after
        delta = (after - before) if before is not None and after is not None else None
        ok = result.status == "ok" and bool(delta and delta > 0)
        return LikeOutcome(ok, delta, result.status or result.reason, before=before, after=after)

    return send


class RealSender:
    """Envía y mide con el JWT guardado; refresca una vez si recibe 401."""

    def __init__(self, creds: UserCreds | None = None) -> None:
        self.creds = creds

    def _client(self, session: PoolSession) -> garena.GarenaClient:
        client = garena.GarenaClient()
        if session.garena.server_url:
            client.base_url = session.garena.server_url
        return client

    def _read(self, client: garena.GarenaClient, target: str, region: str, jwt: str) -> int | None:
        response = client.read_profile(target, region, access_token=jwt)
        return register.decode_likes(getattr(response, "raw", b""))

    def _persist(self, session: PoolSession) -> None:
        if self.creds is not None:
            claims = garena_link.jwt_claims(session.garena.jwt)
            self.creds.put(
                session.user_id,
                "garena",
                session.garena.to_store(),
                alias=session.alias,
                uid=session.uid,
                nivel=session.nivel,
                region=session.region,
                external_uid=str(claims.get("external_uid") or ""),
                lock_region=str(claims.get("lock_region") or session.region or ""),
                jwt_exp=int(claims.get("exp") or 0) or None,
            )

    def _touch(self, session: PoolSession) -> None:
        if self.creds is not None:
            self.creds.touch(session.user_id, "garena", alias=session.alias)

    def _renew(self, session: PoolSession) -> None:
        if session.garena.refresh_token:
            refresh_session(session.garena)
            return
        password = ""
        if self.creds is not None:
            password = self.creds.get_password(session.user_id, "garena", session.alias)
        if password:
            session.garena = garena_link.link_guest(session.uid, password)
            return
        refresh_session(session.garena)

    def _fail(self, session: PoolSession, reason: str, *, transient: bool = False) -> None:
        if self.creds is not None:
            self.creds.fail(
                session.user_id,
                "garena",
                reason,
                alias=session.alias,
                transient=transient,
            )

    def send(self, session: PoolSession, target: str, region: str) -> LikeOutcome:
        with _account_lock(session.uid):
            return self._send_locked(session, target, region)

    def _send_locked(self, session: PoolSession, target: str, region: str) -> LikeOutcome:
        if not session.uid or session.account_id == target:
            return LikeOutcome(False, None, "auto_like")
        if not region:
            return LikeOutcome(False, None, "region_desconocida")
        if not session.garena.jwt or not garena_link.session_is_fresh(session.garena):
            try:
                self._renew(session)
                self._persist(session)
            except Exception as exc:
                self._fail(session, type(exc).__name__, transient=True)
                return LikeOutcome(False, None, type(exc).__name__)
        client = self._client(session)
        try:
            before = self._read(client, target, region, session.garena.jwt)
            if before is None:
                return LikeOutcome(False, None, "perfil_no_encontrado")
            client.send_like(session.garena.jwt, target, region)
            after = self._read(client, target, region, session.garena.jwt)
            if after is None:
                return LikeOutcome(False, None, "sin_lectura")
            delta = after - before
            if delta == 1:
                self._touch(session)
            return LikeOutcome(
                delta == 1, delta, "ok" if delta == 1 else "sin_delta", before=before, after=after
            )
        except garena.GarenaAuthError:
            try:
                self._renew(session)
                self._persist(session)
                client = self._client(session)
                before = self._read(client, target, region, session.garena.jwt)
                if before is None:
                    return LikeOutcome(False, None, "perfil_no_encontrado")
                client.send_like(session.garena.jwt, target, region)
                after = self._read(client, target, region, session.garena.jwt)
                if after is None:
                    return LikeOutcome(False, None, "sin_lectura")
                delta = after - before
                if delta == 1:
                    self._touch(session)
                return LikeOutcome(
                    delta == 1, delta, "ok" if delta == 1 else "sin_delta", before=before, after=after
                )
            except Exception as exc:
                self._fail(session, "auth_401")
                return LikeOutcome(False, None, type(exc).__name__)
        except Exception as exc:
            self._fail(session, type(exc).__name__, transient=True)
            return LikeOutcome(False, None, type(exc).__name__)


def _pair_used(db: sqlite3.Connection, dia: str, sender: str, target: str) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM like_pairs WHERE dia=? AND sender_uid=? AND target_uid=?",
            (dia, sender, target),
        ).fetchone()
        is not None
    )


def _sender_row(db: sqlite3.Connection, dia: str, uid: str) -> sqlite3.Row:
    db.execute(
        "INSERT OR IGNORE INTO sender_daily(dia,uid) VALUES(?,?)", (dia, uid)
    )
    return db.execute(
        "SELECT objetivos,fallos,sospechosa FROM sender_daily WHERE dia=? AND uid=?",
        (dia, uid),
    ).fetchone()


def _mark_pair(db: sqlite3.Connection, dia: str, sender: str, target: str) -> None:
    db.execute(
        "INSERT OR IGNORE INTO like_pairs(dia,sender_uid,target_uid) VALUES(?,?,?)",
        (dia, sender, target),
    )
    db.execute(
        "UPDATE sender_daily SET objetivos=objetivos+1, fallos=0"
        " WHERE dia=? AND uid=?",
        (dia, sender),
    )


def _mark_failure(db: sqlite3.Connection, dia: str, uid: str) -> None:
    _sender_row(db, dia, uid)
    db.execute(
        "UPDATE sender_daily SET fallos=fallos+1,"
        " sospechosa=CASE WHEN fallos+1>=2 THEN 1 ELSE sospechosa END"
        " WHERE dia=? AND uid=?",
        (dia, uid),
    )


def order_status(
    order_id: int,
    *,
    user_id: str | int | None = None,
    path: str | Path | None = None,
) -> dict | None:
    """Devuelve una orden solo al usuario que la creó."""
    with closing(_connect(path)) as db:
        row = db.execute("SELECT * FROM like_orders WHERE id=?", (int(order_id),)).fetchone()
        if row is None:
            return None
        if user_id is not None and str(row["user_id"]) != str(user_id):
            return None
        return dict(row)


def set_refunded(order_id: int, amount: int, path: str | Path | None = None) -> None:
    """Registra el total ya devuelto de un pedido, sin retroceder."""
    with closing(_connect(path)) as db, db:
        db.execute(
            "UPDATE like_orders SET refunded_credits=MAX(COALESCE(refunded_credits,0),?)"
            " WHERE id=?",
            (max(0, int(amount)), int(order_id)),
        )


def pending_refunds(path: str | Path | None = None) -> list[dict]:
    """Pedidos parciales con una devolución pendiente de liquidar."""
    with closing(_connect(path)) as db:
        rows = db.execute(
            "SELECT * FROM like_orders"
            " WHERE estado='parcial' AND cost_credits>0 AND objetivo>0"
            " AND COALESCE(refunded_credits,0) <"
            " ((cost_credits * (objetivo - entregados) + objetivo - 1) / objetivo)"
            " ORDER BY id"
        ).fetchall()
        return [dict(row) for row in rows]


def settle_pending(
    on_settle: Callable[[dict], None],
    path: str | Path | None = None,
) -> int:
    """Liquida pedidos parciales cuyo reembolso no llegó a confirmarse.

    Se llama al arrancar: si el proceso murió entre la entrega y el abono, el
    saldo no queda retenido. Cada callback es idempotente por su cuenta.
    """
    settled = 0
    for order in pending_refunds(path):
        try:
            on_settle(order)
            settled += 1
        except Exception:  # noqa: BLE001 — un pedido no frena la conciliación
            logger.exception("No se pudo liquidar el pedido %s", order.get("id"))
    return settled


def run_pool(
    *,
    creds: UserCreds | None = None,
    sender: Callable[[PoolSession, str, str], LikeOutcome] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    pause: float = PAUSE_SECONDS,
    day: str | None = None,
    path: str | Path | None = None,
    on_settle: Callable[[dict], None] | None = None,
) -> dict:
    """Procesa las órdenes en cola. Serializa ejecuciones en este proceso."""
    with _run_lock:
        vault = creds or UserCreds.from_env()
        sessions = load_sessions(vault)
        sender_helper = RealSender(vault)
        send = sender or sender_helper.send

        def measure(uid: str, region: str) -> int | None:
            for session in sessions:
                try:
                    client = sender_helper._client(session)
                    value = sender_helper._read(client, uid, region, session.garena.jwt)
                    if value is not None:
                        return int(value)
                except Exception:  # noqa: BLE001 — el medidor no frena la cola
                    continue
            return None

        provider = _provider_sender(measure=measure)
        dia = day or dt.datetime.now(dt.timezone.utc).date().isoformat()
        cap = daily_cap()
        stats = {"dia": dia, "ordenes": 0, "entregados": 0, "parciales": 0, "saltados": 0}
        with closing(_connect(path)) as db, db:
            orders = db.execute(
                "SELECT * FROM like_orders WHERE estado='cola' ORDER BY creado,id"
            ).fetchall()
            for order in orders:
                stats["ordenes"] += 1
                target = str(order["target_uid"])
                objetivo = int(order["objetivo"])
                entregados = int(order["entregados"])
                likes_before = order["likes_before"]
                likes_after = order["likes_after"]
                native_blocked = False
                for session in sessions:
                    if entregados >= objetivo:
                        break
                    if session.account_id == target:
                        stats["saltados"] += 1
                        continue
                    if _pair_used(db, dia, session.uid, target):
                        stats["saltados"] += 1
                        continue
                    row = _sender_row(db, dia, session.uid)
                    if int(row["sospechosa"] or 0):
                        stats["saltados"] += 1
                        continue
                    if int(row["objetivos"] or 0) >= cap:
                        stats["saltados"] += 1
                        continue
                    region = session.region
                    if not region:
                        stats["saltados"] += 1
                        continue
                    outcome = send(session, target, region)
                    if outcome.before is not None and likes_before is None:
                        likes_before = int(outcome.before)
                    if outcome.after is not None:
                        likes_after = int(outcome.after)
                    if outcome.ok and outcome.delta == 1:
                        _mark_pair(db, dia, session.uid, target)
                        entregados += 1
                        stats["entregados"] += 1
                        db.execute(
                            "UPDATE like_orders SET entregados=?, likes_before=?, likes_after=?"
                            " WHERE id=?",
                            (entregados, likes_before, likes_after, int(order["id"])),
                        )
                    elif outcome.reason == "sin_delta":
                        _mark_failure(db, dia, session.uid)
                    elif outcome.reason == "GarenaServerError":
                        # La ruta de like está bloqueada para todas las cuentas;
                        # seguir con las demás solo las marca como sospechosas.
                        native_blocked = True
                        break
                    if pause:
                        sleep(pause)
                if entregados < objetivo and provider is not None:
                    outcome = provider(target, str(order["region"] or "US"))
                    if outcome.before is not None and likes_before is None:
                        likes_before = int(outcome.before)
                    if outcome.after is not None:
                        likes_after = int(outcome.after)
                    if outcome.ok and outcome.delta and outcome.delta > 0:
                        delivered = min(objetivo - entregados, int(outcome.delta))
                        entregados += delivered
                        stats["entregados"] += delivered
                        provider_code.clear_code()
                        db.execute(
                            "UPDATE like_orders SET entregados=?, likes_before=?, likes_after=?"
                            " WHERE id=?",
                            (entregados, likes_before, likes_after, int(order["id"])),
                        )
                if native_blocked:
                    logger.warning(
                        "Ruta de like de Garena bloqueada; pedido %s queda parcial",
                        int(order["id"]),
                    )
                estado = "completado" if entregados >= objetivo else "parcial"
                db.execute(
                    "UPDATE like_orders SET estado=?, entregados=?, likes_before=?, likes_after=?"
                    " WHERE id=?",
                    (estado, entregados, likes_before, likes_after, int(order["id"])),
                )
                if estado == "parcial":
                    stats["parciales"] += 1
                if on_settle is not None:
                    try:
                        on_settle(
                            {
                                **dict(order),
                                "entregados": entregados,
                                "estado": estado,
                            }
                        )
                    except Exception:
                        logger.exception("No se pudo liquidar el pedido del pool")
        return stats


__all__ = [
    "DEFAULT_DAILY_CAP",
    "LikeOutcome",
    "LikePoolError",
    "PoolSession",
    "RealSender",
    "available_for_target",
    "capacity",
    "daily_cap",
    "enqueue_order",
    "load_sessions",
    "pending_refunds",
    "set_refunded",
    "settle_pending",
    "min_level",
    "order_status",
    "probe_like_route",
    "run_pool",
]


_renew_attempts: list[float] = []
RENEW_PER_HOUR = 3


def renew_due(creds: UserCreds | None = None, *, window: int = 1800, limit: int = 3) -> dict:
    """Renueva solo cuentas con refresh token y JWT cerca de caducar.

    Garena devuelve 500 en MajorLogin: reintentar en bucle solo gasta cuentas.
    El barrido se limita a tres intentos por hora, aunque el hilo despierte más.
    """
    vault = creds or UserCreds.from_env()
    now = time.time()
    _renew_attempts[:] = [stamp for stamp in _renew_attempts if now - stamp < 3600]
    remaining = max(0, RENEW_PER_HOUR - len(_renew_attempts))
    if remaining <= 0:
        return {"renewed": 0, "failed": 0, "skipped": 0, "active": len(vault.list_active_accounts("garena")), "limitado": True}
    limit = min(limit, remaining)
    renewed = 0
    failed = 0
    skipped = 0
    for item in vault.list_active_accounts("garena"):
        if renewed + failed >= limit:
            break
        try:
            session = GarenaSession.from_store(item["token"])
        except (ValueError, TypeError):
            skipped += 1
            continue
        password = vault.get_password(item["user_id"], "garena", item["alias"])
        if not session.refresh_token and not password:
            skipped += 1
            continue
        exp = garena_link.jwt_expires_at(session.jwt)
        if exp and exp - int(time.time()) >= window:
            continue
        with _account_lock(session.uid):
            _renew_attempts.append(time.time())
            try:
                if session.refresh_token:
                    refresh_session(session)
                else:
                    session = garena_link.link_guest(session.uid, password)
                claims = garena_link.jwt_claims(session.jwt)
                vault.put(
                    item["user_id"],
                    "garena",
                    session.to_store(),
                    alias=item["alias"],
                    uid=session.uid,
                    nivel=item.get("nivel"),
                    region=session.region or item.get("region", ""),
                    external_uid=str(claims.get("external_uid") or ""),
                    lock_region=str(claims.get("lock_region") or session.region or ""),
                    jwt_exp=int(claims.get("exp") or 0) or None,
                    password=password,
                )
                renewed += 1
            except Exception as exc:  # noqa: BLE001 — una cuenta no frena el barrido
                logger.warning("Renovacion fallida uid=%s: %s", session.uid, type(exc).__name__)
                vault.fail(
                    item["user_id"],
                    "garena",
                    type(exc).__name__,
                    alias=item["alias"],
                    transient=True,
                )
                failed += 1
    active = len(vault.list_active_accounts("garena"))
    if active < 3:
        logger.warning("Pool Garena degradado: solo %s cuenta(s) activas", active)
    return {"renewed": renewed, "failed": failed, "skipped": skipped, "active": active}


_renewer_started = False


def start_renewer(notifier: Callable[[UserCreds], object] | None = None) -> bool:
    """Arranca el renovador solo si ``LIKES999_POOL_RENEWER=1``.

    ``notifier`` recibe las credenciales en cada vuelta para avisar a los
    dueños de las cuentas que caducan o necesitan revincularse.
    """
    global _renewer_started
    if _renewer_started:
        return False
    if str(os.environ.get("LIKES999_POOL_RENEWER", "")).strip().lower() not in (
        "1",
        "true",
        "yes",
    ):
        return False

    def _loop() -> None:
        import random

        while True:
            try:
                creds = UserCreds.from_env()
                renew_due(creds)
                if notifier is not None:
                    notifier(creds)
            except Exception:  # noqa: BLE001 — el hilo no debe morir
                logger.exception("Barrido del renovador fallido")
            time.sleep(120 + random.uniform(0, 30))

    threading.Thread(target=_loop, name="garena-renewer", daemon=True).start()
    _renewer_started = True
    return True
