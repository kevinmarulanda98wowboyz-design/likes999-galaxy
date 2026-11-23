"""Internal supply layer: registry, catalog, points, assignment and worker.

All tests are offline and use temporary SQLite files. They never call a real
provider and never touch a production database.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db as db_module
from app.config import settings
from app.db import ApiClient, LikeRequest
from app.domain import RequestStatus, Role
from app.main import app
from app.repository import make_repository
from app.security import generate_api_key
from app.supply import AssignmentState, SupplyStore, reset_supply_store_for_tests
from app.worker import OrderTaskHandler, QueueWorker


def _utc(*args) -> dt.datetime:
    return dt.datetime(*args, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _restore_supply_settings():
    keys = (
        "state_home",
        "worker_enabled",
        "worker_max_attempts",
        "worker_lease_seconds",
        "worker_poll_seconds",
        "worker_id",
    )
    snapshot = {key: getattr(settings, key) for key in keys}
    yield
    for key, value in snapshot.items():
        object.__setattr__(settings, key, value)
    reset_supply_store_for_tests()


def _store(tmp_path) -> SupplyStore:
    return SupplyStore(tmp_path / "supply.db")


def test_seed_contains_only_simulated_capacity(tmp_path):
    store = _store(tmp_path)
    providers = store.list_providers()
    assert [p.id for p in providers] == ["sim-core"]
    assert providers[0].real_capacity is False
    assert providers[0].authorized is False
    assert store.get_points("sim-core").balance > 0
    services = {s.id: s for s in store.list_services()}
    assert "web-likes-80" in services
    assert services["web-likes-80"].commercial_price == 50
    assert services["web-likes-80"].internal_cost_points == 1


def test_assignment_reserves_points_and_failure_releases_them(tmp_path):
    store = _store(tmp_path)
    before = store.get_points("sim-core")
    decision = store.assign_order(
        order_id="101", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    assert decision.assigned is True
    assert decision.provider is not None and decision.provider.id == "sim-core"
    after_reserve = store.get_points("sim-core")
    assert after_reserve.balance == before.balance - 1
    assert after_reserve.reserved == 1
    failed = store.fail_assignment(decision.assignment.id, "fallo_limpio")
    assert failed.state == AssignmentState.FAILED.value
    after_release = store.get_points("sim-core")
    assert after_release.balance == before.balance
    assert after_release.reserved == 0


def test_assignment_is_idempotent_per_order(tmp_path):
    store = _store(tmp_path)
    first = store.assign_order(
        order_id="201", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    second = store.assign_order(
        order_id="201", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    assert first.assigned is True
    assert second.assigned is True
    assert second.reason == "asignacion_existente"
    assert second.assignment.id == first.assignment.id
    assert store.get_points("sim-core").reserved == 1


def test_concurrency_limit_blocks_a_second_assignment(tmp_path):
    store = _store(tmp_path)
    provider = store.get_provider("sim-core")
    store.upsert_provider(
        {**provider.to_dict(include_authorization=True), "max_concurrent": 1}
    )
    first = store.assign_order(
        order_id="301", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    second = store.assign_order(
        order_id="302", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    assert first.assigned is True
    assert second.assigned is False
    assert second.reason == "limite_concurrente"


def test_simulated_capacity_is_not_assigned_in_real_mode(tmp_path):
    store = _store(tmp_path)
    decision = store.assign_order(
        order_id="102", amount=80, region="BR", service_id="web-likes-80", dry_run=False
    )
    assert decision.assigned is False
    assert decision.reason == "capacidad_simulada_en_modo_real"


def test_real_capacity_requires_authorization_and_reference(tmp_path):
    store = _store(tmp_path)
    store.upsert_provider(
        {
            "id": "real-a",
            "name": "Proveedor real",
            "provider_type": "authorized_external",
            "state": "active",
            "adapter_key": "template",
            "regions": ["BR"],
            "capacity_available": 10,
            "capacity_max": 10,
            "max_concurrent": 2,
            "real_capacity": True,
            "authorized": False,
            "authorization_reference": "",
        }
    )
    service = store.get_service("web-likes-80")
    store.upsert_service({**service.to_dict(), "provider_ids": ["real-a"]})
    denied = store.assign_order(
        order_id="401", amount=80, region="BR", service_id="web-likes-80", dry_run=False
    )
    assert denied.assigned is False
    assert "proveedor_real_no_autorizado" in denied.reason

    store.upsert_provider(
        {
            **store.get_provider("real-a").to_dict(include_authorization=True),
            "authorized": True,
            "authorization_reference": "AUTH-2026-001",
        }
    )
    allowed = store.assign_order(
        order_id="402", amount=80, region="BR", service_id="web-likes-80", dry_run=False
    )
    assert allowed.assigned is True
    assert allowed.provider.id == "real-a"


def test_priority_selects_the_better_provider(tmp_path):
    store = _store(tmp_path)
    store.upsert_provider(
        {
            "id": "sim-backup",
            "name": "Respaldo simulado",
            "provider_type": "simulated",
            "state": "active",
            "adapter_key": "simulated",
            "regions": ["BR"],
            "capacity_available": 10,
            "capacity_max": 10,
            "max_concurrent": 2,
            "estimated_seconds": 1,
            "priority": 200,
            "internal_cost_points": 1,
            "real_capacity": False,
            "authorized": False,
        }
    )
    service = store.get_service("web-likes-80")
    store.upsert_service(
        {
            **service.to_dict(),
            "provider_ids": ["sim-core", "sim-backup"],
        }
    )
    decision = store.assign_order(
        order_id="103", amount=80, region="BR", service_id="web-likes-80", dry_run=True
    )
    assert decision.assigned is True
    assert decision.provider.id == "sim-backup"


def test_points_are_separate_from_user_credits(tmp_path):
    store = _store(tmp_path)
    store.add_points("sim-core", 5, reason="test_grant", idempotency_key="grant:test")
    store.add_points("sim-core", 5, reason="test_grant", idempotency_key="grant:test")
    assert store.get_points("sim-core").balance == 10005
    assert len([e for e in store.list_point_entries() if e.reason == "test_grant"]) == 1


def _licensed_client(session) -> ApiClient:
    full_key, prefix, key_hash = generate_api_key()
    client = ApiClient(
        name="supply-test",
        role=Role.OPERATOR.value,
        key_prefix=prefix,
        key_hash=key_hash,
        plan_tier="VIP_ANUAL_2026",
        daily_limit=100,
        expires_at=_utc(2027, 1, 1),
        license_status="active",
    )
    session.add(client)
    session.commit()
    session.refresh(client)
    return client


def test_worker_processes_queued_order_and_settles_assignment(temp_db, session, tmp_path):
    from app.config import settings

    object.__setattr__(settings, "state_home", str(tmp_path))
    client = _licensed_client(session)
    repo = make_repository("sqlite", session=session, home=tmp_path)
    admission = repo.admit_order(client=client, uid="100000001", region="BR", amount=80)
    assert admission.accepted is True
    assert admission.task is not None

    store = _store(tmp_path)
    worker = QueueWorker(
        repo.queue,
        handler=OrderTaskHandler(supply=store, session_factory=db_module.SessionLocal),
        worker_id="test-worker",
        backoff_seconds=0,
        max_attempts=3,
    )
    result = worker.run_once()
    assert result["outcome"] == "completed"

    session.expire_all()
    request = session.execute(
        select(LikeRequest).where(LikeRequest.id == admission.request.id)
    ).scalar_one()
    assert request.status == RequestStatus.SIMULADO.value
    assignment = store.latest_assignment(str(request.id))
    assert assignment is not None
    assert assignment.state == AssignmentState.SIMULATED.value
    assert store.get_points("sim-core").reserved == 0


def _key_for(session, role: Role) -> str:
    full_key, prefix, key_hash = generate_api_key()
    session.add(ApiClient(name=f"supply-{role.value}", role=role.value, key_prefix=prefix, key_hash=key_hash))
    session.commit()
    return full_key


def test_catalog_and_admin_api_are_honest_and_role_protected(temp_db, session, tmp_path):
    object.__setattr__(settings, "state_home", str(tmp_path))
    reset_supply_store_for_tests()
    viewer = TestClient(app)
    viewer.headers.update({"X-API-Key": _key_for(session, Role.VIEWER)})

    catalog = viewer.get("/api/v1/services")
    assert catalog.status_code == 200
    body = catalog.json()
    assert body["real_dispatch_enabled"] is False
    service = next(s for s in body["services"] if s["id"] == "web-likes-80")
    assert service["delivery_mode"] == "simulated"
    assert service["available_real"] is False
    assert service["commercial_price"] == 50
    assert "internal_cost_points" not in service
    assert "provider_ids" not in service
    assert "authorization_reference" not in str(body)

    providers = viewer.get("/api/admin/supply/providers")
    assert providers.status_code == 200
    assert providers.json()["providers"][0]["authorization_reference"] == ""

    forbidden = viewer.post(
        "/api/admin/supply/providers",
        json={"id": "x", "name": "x", "provider_type": "simulated"},
    )
    assert forbidden.status_code == 403

    admin = TestClient(app)
    admin.headers.update({"X-API-Key": _key_for(session, Role.ADMIN)})
    created = admin.post(
        "/api/admin/supply/providers",
        json={
            "id": "sim-lab",
            "name": "Laboratorio",
            "provider_type": "simulated",
            "state": "paused",
            "regions": ["BR"],
            "capacity_available": 2,
            "capacity_max": 2,
        },
    )
    assert created.status_code == 200
    assert created.json()["provider"]["state"] == "paused"

    grant = admin.post(
        "/api/admin/supply/points/grant",
        json={"provider_id": "sim-core", "amount": 7, "idempotency_key": "api:grant:1"},
    )
    assert grant.status_code == 200
    again = admin.post(
        "/api/admin/supply/points/grant",
        json={"provider_id": "sim-core", "amount": 7, "idempotency_key": "api:grant:1"},
    )
    assert again.json()["points"]["balance"] == grant.json()["points"]["balance"]
