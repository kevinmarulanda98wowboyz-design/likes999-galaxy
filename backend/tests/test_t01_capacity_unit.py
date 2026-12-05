"""T-01 — el inventario se mide en pedidos o en likes, sin descuadrar."""

from __future__ import annotations

import sqlite3

from app.supply import SupplyStore


def _store(tmp_path) -> SupplyStore:
    return SupplyStore(tmp_path / "supply.db")


def _configure(store: SupplyStore, *, unit: str = "likes", capacity: int = 100) -> None:
    store.upsert_provider(
        {
            "id": "sim-core",
            "name": "Núcleo simulado interno",
            "provider_type": "simulated",
            "state": "active",
            "adapter_key": "simulated",
            "regions": ["BR", "SAC", "US", "NA"],
            "capacity_available": capacity,
            "capacity_max": capacity,
            "capacity_unit": unit,
            "max_concurrent": 8,
            "internal_cost_points": 1,
            "real_capacity": False,
            "authorized": False,
        }
    )


def _as_likes(store: SupplyStore, capacity: int = 100) -> None:
    _configure(store, unit="likes", capacity=capacity)


def test_pedido_de_80_sobre_capacidad_100_en_likes_deja_20(tmp_path):
    store = _store(tmp_path)
    _as_likes(store, 100)

    decision = store.assign_order(
        order_id="t01-1", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    assert decision.assigned is True
    assert store.get_provider("sim-core").capacity_available == 20
    assert decision.assignment.amount == 80


def test_fallo_devuelve_exactamente_lo_restado(tmp_path):
    store = _store(tmp_path)
    _as_likes(store, 100)
    decision = store.assign_order(
        order_id="t01-2", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    assert store.get_provider("sim-core").capacity_available == 20

    store.fail_assignment(decision.assignment.id, "fallo_limpio")
    assert store.get_provider("sim-core").capacity_available == 100


def test_unidad_orders_sigue_restando_uno(tmp_path):
    store = _store(tmp_path)
    _configure(store, unit="orders", capacity=100)

    decision = store.assign_order(
        order_id="t01-3", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    assert decision.assigned is True
    assert store.get_provider("sim-core").capacity_available == 99
    store.fail_assignment(decision.assignment.id, "fallo_limpio")
    assert store.get_provider("sim-core").capacity_available == 100


def test_capacidad_menor_que_la_cantidad_no_asigna(tmp_path):
    store = _store(tmp_path)
    _as_likes(store, 10)

    decision = store.assign_order(
        order_id="t01-4", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    assert decision.assigned is False
    assert decision.reason == "capacidad_insuficiente_para_cantidad"
    assert store.get_provider("sim-core").capacity_available == 10


def test_migracion_aditiva_sobre_base_antigua(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE supply_providers (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            provider_type TEXT NOT NULL DEFAULT 'simulated',
            state TEXT NOT NULL DEFAULT 'active',
            adapter_key TEXT NOT NULL DEFAULT 'simulated',
            regions TEXT NOT NULL DEFAULT '[]',
            capacity_available INTEGER NOT NULL DEFAULT 0,
            capacity_max INTEGER NOT NULL DEFAULT 0,
            max_concurrent INTEGER NOT NULL DEFAULT 1,
            estimated_seconds INTEGER NOT NULL DEFAULT 5,
            cooldown_seconds INTEGER NOT NULL DEFAULT 0,
            priority INTEGER NOT NULL DEFAULT 100,
            internal_cost_points INTEGER NOT NULL DEFAULT 1,
            real_capacity INTEGER NOT NULL DEFAULT 0,
            authorized INTEGER NOT NULL DEFAULT 0,
            authorization_reference TEXT NOT NULL DEFAULT '',
            health TEXT NOT NULL DEFAULT 'ok',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE supply_assignments (
            id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL,
            service_id TEXT NOT NULL,
            provider_id TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'assigned',
            points_cost INTEGER NOT NULL DEFAULT 0,
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        );
        """
    )
    conn.close()

    store = SupplyStore(path)
    columns = {
        row[1]
        for row in sqlite3.connect(path).execute("PRAGMA table_info(supply_providers)")
    }
    assert "capacity_unit" in columns
    assignment_columns = {
        row[1]
        for row in sqlite3.connect(path).execute("PRAGMA table_info(supply_assignments)")
    }
    assert "amount" in assignment_columns
    assert store.get_provider("sim-core").capacity_unit == "orders"
