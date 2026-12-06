"""SQLite store for the internal supply layer.

The store lives in its own file (``state_home/supply.db``), like the task queue
and the UID cooldown. It does not alter the application database, so it can be
introduced without a production migration and can be backed up or removed
independently.

Money is intentionally absent from this file. The only balance here is
**supply points**, an internal capacity unit. User credits remain in
``app.credits`` and its immutable ledger.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import uuid
from pathlib import Path

from . import engine
from .models import (
    ACTIVE_ASSIGNMENT_STATES,
    SETTLED_ASSIGNMENT_STATES,
    Assignment,
    AssignmentDecision,
    AssignmentState,
    InternalProvider,
    PointBalance,
    PointEntry,
    ProviderState,
    ProviderType,
    Service,
    ServiceState,
)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(moment: dt.datetime | None = None) -> str:
    return (moment or _utcnow()).astimezone(dt.timezone.utc).isoformat()


def _json_tuple(value) -> tuple[str, ...]:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            parsed = [value] if value else []
        value = parsed
    if not value:
        return ()
    return tuple(str(item) for item in value if str(item).strip())


def _dump(value) -> str:
    return json.dumps(list(value or ()), ensure_ascii=False)


def _flag(value) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    return 1 if str(value or "").strip().lower() in {"1", "true", "yes", "on"} else 0


_SCHEMA = """
CREATE TABLE IF NOT EXISTS supply_providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    provider_type TEXT NOT NULL DEFAULT 'simulated',
    state TEXT NOT NULL DEFAULT 'active',
    adapter_key TEXT NOT NULL DEFAULT 'simulated',
    regions TEXT NOT NULL DEFAULT '[]',
    capacity_available INTEGER NOT NULL DEFAULT 0,
    capacity_max INTEGER NOT NULL DEFAULT 0,
    capacity_unit TEXT NOT NULL DEFAULT 'orders',
    max_concurrent INTEGER NOT NULL DEFAULT 1,
    estimated_seconds INTEGER NOT NULL DEFAULT 5,
    cooldown_seconds INTEGER NOT NULL DEFAULT 0,
    priority INTEGER NOT NULL DEFAULT 100,
    internal_cost_points INTEGER NOT NULL DEFAULT 1,
    real_capacity INTEGER NOT NULL DEFAULT 0,
    authorized INTEGER NOT NULL DEFAULT 0,
    authorization_reference TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    authorization TEXT NOT NULL DEFAULT 'tolerated',
    health TEXT NOT NULL DEFAULT 'ok',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS supply_services (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'likes',
    platform TEXT NOT NULL DEFAULT 'freefire',
    operation_type TEXT NOT NULL DEFAULT 'like',
    region TEXT NOT NULL DEFAULT '*',
    min_amount INTEGER NOT NULL DEFAULT 1,
    max_amount INTEGER NOT NULL DEFAULT 6000,
    commercial_price INTEGER NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'credits',
    commercial_unit TEXT NOT NULL DEFAULT 'credits',
    internal_cost_points INTEGER NOT NULL DEFAULT 1,
    estimated_seconds INTEGER NOT NULL DEFAULT 5,
    cooldown_seconds INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL DEFAULT 'active',
    requirements TEXT NOT NULL DEFAULT '[]',
    provider_ids TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS supply_assignments (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    service_id TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'assigned',
    points_cost INTEGER NOT NULL DEFAULT 0,
    amount INTEGER NOT NULL DEFAULT 1,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_supply_assign_order ON supply_assignments(order_id);
CREATE INDEX IF NOT EXISTS ix_supply_assign_state ON supply_assignments(state);
CREATE TABLE IF NOT EXISTS supply_provider_points (
    provider_id TEXT PRIMARY KEY,
    balance INTEGER NOT NULL DEFAULT 0,
    reserved INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS supply_point_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id TEXT NOT NULL,
    order_id TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL,
    amount INTEGER NOT NULL DEFAULT 0,
    balance_after INTEGER NOT NULL DEFAULT 0,
    reserved_after INTEGER NOT NULL DEFAULT 0,
    idempotency_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_supply_points_provider ON supply_point_ledger(provider_id, id);
CREATE TABLE IF NOT EXISTS supply_cooldowns (
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    last_at TEXT NOT NULL,
    PRIMARY KEY (scope, key)
);
CREATE TABLE IF NOT EXISTS provider_registration (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL DEFAULT '',
    authorization TEXT NOT NULL DEFAULT 'tolerated',
    contract_ref TEXT NOT NULL DEFAULT '',
    evidence_ref TEXT NOT NULL DEFAULT '',
    canary_green_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
"""


class SupplyStore:
    """Persistent registry, point ledger and assignment store."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            self._migrate(conn)
        self.seed_defaults()

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Columnas nuevas sobre bases ya creadas. Aditivo e idempotente."""
        provider_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(supply_providers)")
        }
        if "capacity_unit" not in provider_columns:
            conn.execute(
                "ALTER TABLE supply_providers ADD COLUMN capacity_unit TEXT NOT NULL DEFAULT 'orders'"
            )
        if "kind" not in provider_columns:
            conn.execute(
                "ALTER TABLE supply_providers ADD COLUMN kind TEXT NOT NULL DEFAULT ''"
            )
        if "authorization" not in provider_columns:
            conn.execute(
                "ALTER TABLE supply_providers ADD COLUMN authorization TEXT NOT NULL"
                " DEFAULT 'tolerated'"
            )
        assignment_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(supply_assignments)")
        }
        if "amount" not in assignment_columns:
            conn.execute(
                "ALTER TABLE supply_assignments ADD COLUMN amount INTEGER NOT NULL DEFAULT 1"
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, isolation_level=None, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    # ------------------------------------------------------------------ #
    # Seeding (product configuration, not user data)
    # ------------------------------------------------------------------ #
    def seed_defaults(self) -> None:
        with self._connect() as conn:
            providers = conn.execute("SELECT COUNT(*) FROM supply_providers").fetchone()[0]
            services = conn.execute("SELECT COUNT(*) FROM supply_services").fetchone()[0]
        if providers and services:
            return
        if not providers:
            self.upsert_provider(
                {
                    "id": "sim-core",
                    "name": "Núcleo simulado interno",
                    "provider_type": ProviderType.SIMULATED.value,
                    "state": ProviderState.ACTIVE.value,
                    "adapter_key": "simulated",
                    "regions": ["BR", "SAC", "US", "NA"],
                    "capacity_available": 10000,
                    "capacity_max": 10000,
                    "max_concurrent": 8,
                    "estimated_seconds": 5,
                    "cooldown_seconds": 0,
                    "priority": 100,
                    "internal_cost_points": 1,
                    "real_capacity": False,
                    "authorized": False,
                    "authorization_reference": "",
                    "health": "ok",
                    "notes": (
                        "Capacidad simulada de laboratorio. No representa una "
                        "fuente real de likes ni autoriza ningun despacho."
                    ),
                }
            )
        if not services:
            self.upsert_service(
                {
                    "id": "web-likes-80",
                    "name": "Solicitud web de 80 likes",
                    "description": (
                        "Servicio del panel de cuenta. Conserva el precio y la "
                        "cantidad configurados en app.credits."
                    ),
                    "category": "likes",
                    "platform": "freefire",
                    "operation_type": "like",
                    "region": "*",
                    "min_amount": 1,
                    "max_amount": 6000,
                    "commercial_price": 50,
                    "currency": "credits",
                    "commercial_unit": "credits",
                    "internal_cost_points": 1,
                    "estimated_seconds": 5,
                    "cooldown_seconds": 0,
                    "state": ServiceState.ACTIVE.value,
                    "requirements": ["uid", "account", "credits"],
                    "provider_ids": ["sim-core"],
                }
            )
            self.upsert_service(
                {
                    "id": "api-likes-custom",
                    "name": "Solicitud mayorista por licencia",
                    "description": (
                        "Servicio de API. La cuota se cobra contra la licencia "
                        "del cliente, no contra creditos de una cuenta web."
                    ),
                    "category": "likes",
                    "platform": "freefire",
                    "operation_type": "like",
                    "region": "*",
                    "min_amount": 1,
                    "max_amount": 1000,
                    "commercial_price": 0,
                    "currency": "license",
                    "commercial_unit": "license_quota",
                    "internal_cost_points": 1,
                    "estimated_seconds": 30,
                    "cooldown_seconds": 0,
                    "state": ServiceState.ACTIVE.value,
                    "requirements": ["uid", "api_key", "license"],
                    "provider_ids": ["sim-core"],
                }
            )
            self.upsert_service(
                {
                    "id": "public-likes-80",
                    "name": "Solicitud del portal publico",
                    "description": (
                        "Servicio del portal publico con consentimiento y "
                        "cooldown estricto por UID."
                    ),
                    "category": "likes",
                    "platform": "freefire",
                    "operation_type": "like",
                    "region": "*",
                    "min_amount": 1,
                    "max_amount": 6000,
                    "commercial_price": 0,
                    "currency": "none",
                    "commercial_unit": "public",
                    "internal_cost_points": 1,
                    "estimated_seconds": 5,
                    "cooldown_seconds": 86400,
                    "state": ServiceState.ACTIVE.value,
                    "requirements": ["uid", "consent"],
                    "provider_ids": ["sim-core"],
                }
            )

    # ------------------------------------------------------------------ #
    # Providers
    # ------------------------------------------------------------------ #
    def list_providers(self, *, state: str = "") -> list[InternalProvider]:
        conn = self._connect()
        try:
            if state:
                rows = conn.execute(
                    "SELECT * FROM supply_providers WHERE state=? ORDER BY priority DESC, id",
                    (state,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM supply_providers ORDER BY priority DESC, id"
                ).fetchall()
        finally:
            conn.close()
        return [_provider(row) for row in rows]

    def get_provider(self, provider_id: str) -> InternalProvider | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM supply_providers WHERE id=?", (provider_id,)
            ).fetchone()
        finally:
            conn.close()
        return _provider(row) if row else None

    def upsert_provider(self, data: dict) -> InternalProvider:
        provider_id = str(data.get("id") or "").strip()
        if not provider_id:
            raise ValueError("provider.id es obligatorio")
        name = str(data.get("name") or provider_id).strip()
        now = _iso()
        regions = _json_tuple(data.get("regions", ()))
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """INSERT INTO supply_providers
                   (id,name,provider_type,state,adapter_key,regions,capacity_available,
                    capacity_max,capacity_unit,max_concurrent,estimated_seconds,cooldown_seconds,
                    priority,internal_cost_points,real_capacity,authorized,
                    authorization_reference,kind,authorization,health,notes,
                    created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                     name=excluded.name, provider_type=excluded.provider_type,
                     state=excluded.state, adapter_key=excluded.adapter_key,
                     regions=excluded.regions, capacity_available=excluded.capacity_available,
                     capacity_max=excluded.capacity_max, capacity_unit=excluded.capacity_unit,
                     max_concurrent=excluded.max_concurrent,
                     estimated_seconds=excluded.estimated_seconds,
                     cooldown_seconds=excluded.cooldown_seconds, priority=excluded.priority,
                     internal_cost_points=excluded.internal_cost_points,
                     real_capacity=excluded.real_capacity, authorized=excluded.authorized,
                     authorization_reference=excluded.authorization_reference,
                     kind=excluded.kind, authorization=excluded.authorization,
                     health=excluded.health, notes=excluded.notes,
                     updated_at=excluded.updated_at""",
                (
                    provider_id,
                    name,
                    str(data.get("provider_type", ProviderType.SIMULATED.value)),
                    str(data.get("state", ProviderState.ACTIVE.value)),
                    str(data.get("adapter_key", "simulated")),
                    _dump(regions),
                    int(data.get("capacity_available", 0)),
                    int(data.get("capacity_max", data.get("capacity_available", 0))),
                    str(data.get("capacity_unit", "orders")),
                    max(1, int(data.get("max_concurrent", 1))),
                    max(0, int(data.get("estimated_seconds", 5))),
                    max(0, int(data.get("cooldown_seconds", 0))),
                    int(data.get("priority", 100)),
                    max(0, int(data.get("internal_cost_points", 1))),
                    _flag(data.get("real_capacity")),
                    _flag(data.get("authorized")),
                    str(data.get("authorization_reference", "")),
                    str(data.get("kind", "")),
                    str(data.get("authorization", "tolerated")),
                    str(data.get("health", "ok")),
                    str(data.get("notes", "")),
                    now,
                    now,
                ),
            )
            conn.execute(
                """INSERT OR IGNORE INTO supply_provider_points
                   (provider_id,balance,reserved,updated_at) VALUES (?,?,0,?)""",
                (provider_id, int(data.get("capacity_available", 0)), now),
            )
            conn.execute("COMMIT")
        return self.get_provider(provider_id)  # type: ignore[return-value]

    def set_provider_state(self, provider_id: str, state: str) -> InternalProvider | None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE supply_providers SET state=?, updated_at=? WHERE id=?",
                (state, _iso(), provider_id),
            )
        return self.get_provider(provider_id)

    # ------------------------------------------------------------------ #
    # Services
    # ------------------------------------------------------------------ #
    def list_services(self, *, state: str = "") -> list[Service]:
        conn = self._connect()
        try:
            if state:
                rows = conn.execute(
                    "SELECT * FROM supply_services WHERE state=? ORDER BY id", (state,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM supply_services ORDER BY id").fetchall()
        finally:
            conn.close()
        return [_service(row) for row in rows]

    def get_service(self, service_id: str) -> Service | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM supply_services WHERE id=?", (service_id,)
            ).fetchone()
        finally:
            conn.close()
        return _service(row) if row else None

    # ------------------------------------------------------------------ #
    # Registro de autorizacion del proveedor (T-03)
    # ------------------------------------------------------------------ #
    def upsert_registration(self, data: dict) -> dict:
        provider_id = str(data.get("id") or "").strip()
        if not provider_id:
            raise ValueError("registration.id es obligatorio")
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """INSERT INTO provider_registration
                   (id,kind,authorization,contract_ref,evidence_ref,canary_green_at,updated_at)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                     kind=excluded.kind, authorization=excluded.authorization,
                     contract_ref=excluded.contract_ref, evidence_ref=excluded.evidence_ref,
                     canary_green_at=excluded.canary_green_at, updated_at=excluded.updated_at""",
                (
                    provider_id,
                    str(data.get("kind", "")),
                    str(data.get("authorization", "tolerated")),
                    str(data.get("contract_ref", "")),
                    str(data.get("evidence_ref", "")),
                    str(data.get("canary_green_at", "")),
                    _iso(),
                ),
            )
            conn.execute("COMMIT")
        return self.get_registration(provider_id)  # type: ignore[return-value]

    def get_registration(self, provider_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM provider_registration WHERE id=?", (provider_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_registrations(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM provider_registration ORDER BY id"
            ).fetchall()
        return [dict(row) for row in rows]

    def upsert_service(self, data: dict) -> Service:
        service_id = str(data.get("id") or "").strip()
        if not service_id:
            raise ValueError("service.id es obligatorio")
        now = _iso()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """INSERT INTO supply_services
                   (id,name,description,category,platform,operation_type,region,
                    min_amount,max_amount,commercial_price,currency,commercial_unit,
                    internal_cost_points,estimated_seconds,cooldown_seconds,state,
                    requirements,provider_ids,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                     name=excluded.name, description=excluded.description,
                     category=excluded.category, platform=excluded.platform,
                     operation_type=excluded.operation_type, region=excluded.region,
                     min_amount=excluded.min_amount, max_amount=excluded.max_amount,
                     commercial_price=excluded.commercial_price,
                     currency=excluded.currency, commercial_unit=excluded.commercial_unit,
                     internal_cost_points=excluded.internal_cost_points,
                     estimated_seconds=excluded.estimated_seconds,
                     cooldown_seconds=excluded.cooldown_seconds, state=excluded.state,
                     requirements=excluded.requirements, provider_ids=excluded.provider_ids,
                     updated_at=excluded.updated_at""",
                (
                    service_id,
                    str(data.get("name") or service_id),
                    str(data.get("description", "")),
                    str(data.get("category", "likes")),
                    str(data.get("platform", "freefire")),
                    str(data.get("operation_type", "like")),
                    str(data.get("region", "*")),
                    int(data.get("min_amount", 1)),
                    int(data.get("max_amount", 6000)),
                    int(data.get("commercial_price", 0)),
                    str(data.get("currency", "credits")),
                    str(data.get("commercial_unit", "credits")),
                    max(0, int(data.get("internal_cost_points", 1))),
                    max(0, int(data.get("estimated_seconds", 5))),
                    max(0, int(data.get("cooldown_seconds", 0))),
                    str(data.get("state", ServiceState.ACTIVE.value)),
                    _dump(_json_tuple(data.get("requirements", ("uid",)))),
                    _dump(_json_tuple(data.get("provider_ids", ()))),
                    now,
                    now,
                ),
            )
            conn.execute("COMMIT")
        return self.get_service(service_id)  # type: ignore[return-value]

    def set_service_state(self, service_id: str, state: str) -> Service | None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE supply_services SET state=?, updated_at=? WHERE id=?",
                (state, _iso(), service_id),
            )
        return self.get_service(service_id)

    # ------------------------------------------------------------------ #
    # Points
    # ------------------------------------------------------------------ #
    def get_points(self, provider_id: str) -> PointBalance:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM supply_provider_points WHERE provider_id=?",
                (provider_id,),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return PointBalance(provider_id=provider_id)
        return PointBalance(
            provider_id=row["provider_id"],
            balance=int(row["balance"]),
            reserved=int(row["reserved"]),
            updated_at=row["updated_at"],
        )

    def list_point_entries(self, *, provider_id: str = "", limit: int = 100) -> list[PointEntry]:
        conn = self._connect()
        try:
            if provider_id:
                rows = conn.execute(
                    "SELECT * FROM supply_point_ledger WHERE provider_id=? ORDER BY id DESC LIMIT ?",
                    (provider_id, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM supply_point_ledger ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        finally:
            conn.close()
        return [
            PointEntry(
                id=int(r["id"]),
                provider_id=r["provider_id"],
                order_id=r["order_id"],
                reason=r["reason"],
                amount=int(r["amount"]),
                balance_after=int(r["balance_after"]),
                reserved_after=int(r["reserved_after"]),
                idempotency_key=r["idempotency_key"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def add_points(
        self,
        provider_id: str,
        amount: int,
        *,
        reason: str = "manual_grant",
        idempotency_key: str = "",
    ) -> PointBalance:
        """Authorized administrative grant. It never creates a user credit."""
        key = idempotency_key or f"grant:{provider_id}:{uuid.uuid4().hex}"
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if idempotency_key:
                prior = conn.execute(
                    "SELECT 1 FROM supply_point_ledger WHERE idempotency_key=?",
                    (idempotency_key,),
                ).fetchone()
                if prior is not None:
                    conn.execute("COMMIT")
                    return self.get_points(provider_id)
            row = conn.execute(
                "SELECT * FROM supply_provider_points WHERE provider_id=?",
                (provider_id,),
            ).fetchone()
            if row is None:
                balance = max(0, int(amount))
                reserved = 0
                conn.execute(
                    "INSERT INTO supply_provider_points(provider_id,balance,reserved,updated_at) VALUES (?,?,0,?)",
                    (provider_id, balance, _iso()),
                )
            else:
                balance = int(row["balance"]) + int(amount)
                reserved = int(row["reserved"])
                if balance < 0:
                    conn.execute("ROLLBACK")
                    raise ValueError("el ajuste dejaria puntos negativos")
                conn.execute(
                    "UPDATE supply_provider_points SET balance=?, updated_at=? WHERE provider_id=?",
                    (balance, _iso(), provider_id),
                )
            self._ledger(
                conn,
                provider_id,
                "",
                reason,
                int(amount),
                balance,
                reserved,
                key,
            )
            conn.execute("COMMIT")
        return self.get_points(provider_id)

    # ------------------------------------------------------------------ #
    # Assignments
    # ------------------------------------------------------------------ #
    def active_assignment(self, order_id: str) -> Assignment | None:
        conn = self._connect()
        try:
            row = conn.execute(
                """SELECT * FROM supply_assignments
                   WHERE order_id=? AND state IN (?,?,?,?)
                   ORDER BY created_at DESC LIMIT 1""",
                (order_id, *tuple(ACTIVE_ASSIGNMENT_STATES)),
            ).fetchone()
        finally:
            conn.close()
        return _assignment(row) if row else None

    def latest_assignment(self, order_id: str) -> Assignment | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM supply_assignments WHERE order_id=? ORDER BY created_at DESC LIMIT 1",
                (order_id,),
            ).fetchone()
        finally:
            conn.close()
        return _assignment(row) if row else None

    def list_assignments(self, *, state: str = "", limit: int = 100) -> list[Assignment]:
        conn = self._connect()
        try:
            if state:
                rows = conn.execute(
                    "SELECT * FROM supply_assignments WHERE state=? ORDER BY created_at DESC LIMIT ?",
                    (state, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM supply_assignments ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        finally:
            conn.close()
        return [_assignment(r) for r in rows]

    def assign_order(
        self,
        *,
        order_id: str,
        amount: int,
        region: str,
        service_id: str = "",
        dry_run: bool = True,
        now: dt.datetime | None = None,
    ) -> AssignmentDecision:
        moment = now or _utcnow()
        order_id = str(order_id)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                """SELECT * FROM supply_assignments
                   WHERE order_id=? AND state IN (?,?,?,?)
                   ORDER BY created_at DESC LIMIT 1""",
                (order_id, *tuple(ACTIVE_ASSIGNMENT_STATES)),
            ).fetchone()
            if existing is not None:
                conn.execute("COMMIT")
                assignment = _assignment(existing)
                provider = self.get_provider(assignment.provider_id)
                service = self.get_service(assignment.service_id)
                return AssignmentDecision(
                    assigned=True,
                    reason="asignacion_existente",
                    assignment=assignment,
                    provider=provider,
                    service=service,
                )

            service_rows = conn.execute(
                "SELECT * FROM supply_services WHERE state=? ORDER BY id",
                (ServiceState.ACTIVE.value,),
            ).fetchall()
            provider_rows = conn.execute(
                "SELECT * FROM supply_providers WHERE state=? ORDER BY priority DESC, id",
                (ProviderState.ACTIVE.value,),
            ).fetchall()
            services = [_service(r) for r in service_rows]
            providers = [_provider(r) for r in provider_rows]
            if service_id:
                services = [s for s in services if s.id == service_id]

            concurrent: dict[str, int] = {}
            for row in conn.execute(
                """SELECT provider_id, COUNT(*) AS n FROM supply_assignments
                   WHERE state IN (?,?,?,?) GROUP BY provider_id""",
                tuple(ACTIVE_ASSIGNMENT_STATES),
            ).fetchall():
                concurrent[row["provider_id"]] = int(row["n"])
            points: dict[str, PointBalance] = {}
            for provider in providers:
                prow = conn.execute(
                    "SELECT * FROM supply_provider_points WHERE provider_id=?",
                    (provider.id,),
                ).fetchone()
                points[provider.id] = PointBalance(
                    provider_id=provider.id,
                    balance=int(prow["balance"]) if prow else 0,
                    reserved=int(prow["reserved"]) if prow else 0,
                )
            provider_last: dict[str, dt.datetime] = {}
            service_last: dict[str, dt.datetime] = {}
            for row in conn.execute("SELECT scope,key,last_at FROM supply_cooldowns").fetchall():
                try:
                    stamp = dt.datetime.fromisoformat(row["last_at"])
                except ValueError:
                    continue
                if row["scope"] == "provider":
                    provider_last[row["key"]] = stamp
                elif row["scope"] == "service":
                    service_last[row["key"]] = stamp

            candidates = engine.rank(
                services,
                providers,
                amount=int(amount),
                region=region,
                dry_run=bool(dry_run),
                now=moment,
                concurrent_by_provider=concurrent,
                points_by_provider=points,
                provider_last_used=provider_last,
                service_last_used=service_last,
            )
            eligible = [c for c in candidates if c.eligible]
            candidate_dicts = tuple(c.to_dict() for c in candidates[:20])
            if not eligible:
                reason = "sin_capacidad_autorizada"
                if candidates:
                    first = candidates[0]
                    reason = first.reasons[0] if first.reasons else reason
                conn.execute("COMMIT")
                return AssignmentDecision(
                    assigned=False,
                    reason=reason,
                    candidates=candidate_dicts,
                )

            best = eligible[0]
            provider = best.provider
            service = best.service
            cost = int(service.internal_cost_points)
            points_row = conn.execute(
                "SELECT * FROM supply_provider_points WHERE provider_id=?",
                (provider.id,),
            ).fetchone()
            if points_row is None or int(points_row["balance"]) < cost:
                conn.execute("COMMIT")
                return AssignmentDecision(
                    assigned=False,
                    reason="puntos_insuficientes",
                    provider=provider,
                    service=service,
                    candidates=candidate_dicts,
                )
            balance = int(points_row["balance"]) - cost
            reserved = int(points_row["reserved"]) + cost
            conn.execute(
                "UPDATE supply_provider_points SET balance=?, reserved=?, updated_at=? WHERE provider_id=?",
                (balance, reserved, _iso(moment), provider.id),
            )
            decrement = int(amount) if provider.capacity_unit == "likes" else 1
            conn.execute(
                """UPDATE supply_providers
                   SET capacity_available=capacity_available-?, updated_at=? WHERE id=?""",
                (decrement, _iso(moment), provider.id),
            )
            assignment_id = uuid.uuid4().hex
            conn.execute(
                """INSERT INTO supply_assignments
                   (id,order_id,service_id,provider_id,state,points_cost,amount,reason,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    assignment_id,
                    order_id,
                    service.id,
                    provider.id,
                    AssignmentState.ASSIGNED.value,
                    cost,
                    int(amount),
                    "asignacion_por_reglas",
                    _iso(moment),
                    _iso(moment),
                ),
            )
            conn.execute(
                """INSERT INTO supply_cooldowns(scope,key,last_at) VALUES ('provider',?,?)
                   ON CONFLICT(scope,key) DO UPDATE SET last_at=excluded.last_at""",
                (provider.id, _iso(moment)),
            )
            conn.execute(
                """INSERT INTO supply_cooldowns(scope,key,last_at) VALUES ('service',?,?)
                   ON CONFLICT(scope,key) DO UPDATE SET last_at=excluded.last_at""",
                (service.id, _iso(moment)),
            )
            self._ledger(
                conn,
                provider.id,
                order_id,
                "reserve",
                -cost,
                balance,
                reserved,
                f"assign:{assignment_id}:reserve",
            )
            conn.execute("COMMIT")
            assignment = Assignment(
                id=assignment_id,
                order_id=order_id,
                service_id=service.id,
                provider_id=provider.id,
                state=AssignmentState.ASSIGNED.value,
                points_cost=cost,
                amount=int(amount),
                reason="asignacion_por_reglas",
                created_at=_iso(moment),
                updated_at=_iso(moment),
            )
            return AssignmentDecision(
                assigned=True,
                reason="asignado",
                assignment=assignment,
                provider=provider,
                service=service,
                score=best.score,
                candidates=candidate_dicts,
            )
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def mark_assignment_processing(self, assignment_id: str) -> Assignment | None:
        return self._set_assignment_state(
            assignment_id,
            AssignmentState.PROCESSING.value,
            allowed_from={AssignmentState.ASSIGNED.value, AssignmentState.PROCESSING.value},
        )

    def complete_assignment(self, assignment_id: str, state: str) -> Assignment | None:
        if state not in {
            AssignmentState.CONFIRMED.value,
            AssignmentState.SIMULATED.value,
            AssignmentState.AWAITING_VERIFICATION.value,
        }:
            raise ValueError(f"estado de finalizacion no valido: {state}")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM supply_assignments WHERE id=?", (assignment_id,)
            ).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            if row["state"] in SETTLED_ASSIGNMENT_STATES:
                conn.execute("COMMIT")
                return _assignment(row)
            conn.execute(
                "UPDATE supply_assignments SET state=?, updated_at=? WHERE id=?",
                (state, _iso(), assignment_id),
            )
            if state in {AssignmentState.CONFIRMED.value, AssignmentState.SIMULATED.value}:
                self._consume_reserved(conn, row, assignment_id)
            conn.execute("COMMIT")
        finally:
            conn.close()
        return self.latest_assignment_by_id(assignment_id)

    def mark_assignment_uncertain(self, assignment_id: str, reason: str = "") -> Assignment | None:
        return self._set_assignment_state(
            assignment_id,
            AssignmentState.UNCERTAIN.value,
            allowed_from={
                AssignmentState.ASSIGNED.value,
                AssignmentState.PROCESSING.value,
                AssignmentState.AWAITING_VERIFICATION.value,
                AssignmentState.UNCERTAIN.value,
            },
            reason=reason,
        )

    def fail_assignment(self, assignment_id: str, reason: str = "") -> Assignment | None:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM supply_assignments WHERE id=?", (assignment_id,)
            ).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            if row["state"] in SETTLED_ASSIGNMENT_STATES:
                conn.execute("COMMIT")
                return _assignment(row)
            conn.execute(
                "UPDATE supply_assignments SET state=?, reason=?, updated_at=? WHERE id=?",
                (AssignmentState.FAILED.value, str(reason)[:200], _iso(), assignment_id),
            )
            self._release_reserved(conn, row, assignment_id)
            provider_row = conn.execute(
                "SELECT capacity_unit FROM supply_providers WHERE id=?", (row["provider_id"],)
            ).fetchone()
            restore = (
                int(row["amount"])
                if provider_row is not None and provider_row["capacity_unit"] == "likes"
                else 1
            )
            conn.execute(
                """UPDATE supply_providers
                   SET capacity_available=MIN(capacity_max, capacity_available+?), updated_at=?
                   WHERE id=?""",
                (restore, _iso(), row["provider_id"]),
            )
            conn.execute("COMMIT")
        finally:
            conn.close()
        return self.latest_assignment_by_id(assignment_id)

    def latest_assignment_by_id(self, assignment_id: str) -> Assignment | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM supply_assignments WHERE id=?", (assignment_id,)
            ).fetchone()
        finally:
            conn.close()
        return _assignment(row) if row else None

    def _set_assignment_state(
        self,
        assignment_id: str,
        state: str,
        *,
        allowed_from: set[str],
        reason: str = "",
    ) -> Assignment | None:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM supply_assignments WHERE id=?", (assignment_id,)
            ).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            if row["state"] not in allowed_from:
                conn.execute("COMMIT")
                return _assignment(row)
            conn.execute(
                "UPDATE supply_assignments SET state=?, reason=?, updated_at=? WHERE id=?",
                (state, str(reason)[:200], _iso(), assignment_id),
            )
            conn.execute("COMMIT")
        finally:
            conn.close()
        return self.latest_assignment_by_id(assignment_id)

    def _consume_reserved(self, conn, row, assignment_id: str) -> None:
        cost = int(row["points_cost"])
        prow = conn.execute(
            "SELECT * FROM supply_provider_points WHERE provider_id=?",
            (row["provider_id"],),
        ).fetchone()
        if prow is None:
            return
        reserved = max(0, int(prow["reserved"]) - cost)
        conn.execute(
            "UPDATE supply_provider_points SET reserved=?, updated_at=? WHERE provider_id=?",
            (reserved, _iso(), row["provider_id"]),
        )
        self._ledger(
            conn,
            row["provider_id"],
            row["order_id"],
            "consume",
            0,
            int(prow["balance"]),
            reserved,
            f"assign:{assignment_id}:consume",
        )

    def _release_reserved(self, conn, row, assignment_id: str) -> None:
        cost = int(row["points_cost"])
        prow = conn.execute(
            "SELECT * FROM supply_provider_points WHERE provider_id=?",
            (row["provider_id"],),
        ).fetchone()
        if prow is None:
            return
        reserved = max(0, int(prow["reserved"]) - cost)
        balance = int(prow["balance"]) + cost
        conn.execute(
            "UPDATE supply_provider_points SET balance=?, reserved=?, updated_at=? WHERE provider_id=?",
            (balance, reserved, _iso(), row["provider_id"]),
        )
        self._ledger(
            conn,
            row["provider_id"],
            row["order_id"],
            "release",
            cost,
            balance,
            reserved,
            f"assign:{assignment_id}:release",
        )

    @staticmethod
    def _ledger(
        conn,
        provider_id: str,
        order_id: str,
        reason: str,
        amount: int,
        balance: int,
        reserved: int,
        key: str,
    ) -> None:
        conn.execute(
            """INSERT OR IGNORE INTO supply_point_ledger
               (provider_id,order_id,reason,amount,balance_after,reserved_after,
                idempotency_key,created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                provider_id,
                order_id,
                reason,
                int(amount),
                int(balance),
                int(reserved),
                key,
                _iso(),
            ),
        )

    # ------------------------------------------------------------------ #
    # Observability
    # ------------------------------------------------------------------ #
    def stats(self) -> dict:
        conn = self._connect()
        try:
            providers = {
                r["state"]: int(r["n"])
                for r in conn.execute(
                    "SELECT state,COUNT(*) AS n FROM supply_providers GROUP BY state"
                ).fetchall()
            }
            services = {
                r["state"]: int(r["n"])
                for r in conn.execute(
                    "SELECT state,COUNT(*) AS n FROM supply_services GROUP BY state"
                ).fetchall()
            }
            assignments = {
                r["state"]: int(r["n"])
                for r in conn.execute(
                    "SELECT state,COUNT(*) AS n FROM supply_assignments GROUP BY state"
                ).fetchall()
            }
            points = [
                {
                    "provider_id": r["provider_id"],
                    "balance": int(r["balance"]),
                    "reserved": int(r["reserved"]),
                }
                for r in conn.execute(
                    "SELECT * FROM supply_provider_points ORDER BY provider_id"
                ).fetchall()
            ]
        finally:
            conn.close()
        return {
            "providers": providers,
            "services": services,
            "assignments": assignments,
            "points": points,
        }


def _provider(row: sqlite3.Row) -> InternalProvider:
    return InternalProvider(
        id=row["id"],
        name=row["name"],
        provider_type=row["provider_type"],
        state=row["state"],
        adapter_key=row["adapter_key"],
        regions=_json_tuple(row["regions"]),
        capacity_available=int(row["capacity_available"]),
        capacity_max=int(row["capacity_max"]),
        capacity_unit=row["capacity_unit"],
        max_concurrent=int(row["max_concurrent"]),
        estimated_seconds=int(row["estimated_seconds"]),
        cooldown_seconds=int(row["cooldown_seconds"]),
        priority=int(row["priority"]),
        internal_cost_points=int(row["internal_cost_points"]),
        real_capacity=bool(row["real_capacity"]),
        authorized=bool(row["authorized"]),
        authorization_reference=row["authorization_reference"] or "",
        kind=(row["kind"] or "") if "kind" in row.keys() else "",
        authorization=(row["authorization"] or "")
        if "authorization" in row.keys()
        else "",
        health=row["health"],
        notes=row["notes"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _service(row: sqlite3.Row) -> Service:
    return Service(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        category=row["category"],
        platform=row["platform"],
        operation_type=row["operation_type"],
        region=row["region"],
        min_amount=int(row["min_amount"]),
        max_amount=int(row["max_amount"]),
        commercial_price=int(row["commercial_price"]),
        currency=row["currency"],
        commercial_unit=row["commercial_unit"],
        internal_cost_points=int(row["internal_cost_points"]),
        estimated_seconds=int(row["estimated_seconds"]),
        cooldown_seconds=int(row["cooldown_seconds"]),
        state=row["state"],
        requirements=_json_tuple(row["requirements"]),
        provider_ids=_json_tuple(row["provider_ids"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _assignment(row: sqlite3.Row) -> Assignment:
    return Assignment(
        id=row["id"],
        order_id=row["order_id"],
        service_id=row["service_id"],
        provider_id=row["provider_id"],
        state=row["state"],
        points_cost=int(row["points_cost"]),
        amount=int(row["amount"]),
        reason=row["reason"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


_STORE: SupplyStore | None = None
_STORE_PATH: str = ""


def get_supply_store() -> SupplyStore:
    global _STORE, _STORE_PATH
    from ..config import settings

    path = os.path.join(settings.state_home or ".", "supply.db")
    if _STORE is None or _STORE_PATH != path:
        _STORE = SupplyStore(path)
        _STORE_PATH = path
    return _STORE


def reset_supply_store_for_tests() -> None:
    global _STORE, _STORE_PATH
    _STORE = None
    _STORE_PATH = ""


__all__ = ["SupplyStore", "get_supply_store", "reset_supply_store_for_tests"]
