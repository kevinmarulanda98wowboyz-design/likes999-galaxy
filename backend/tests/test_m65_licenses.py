"""M65 — licencias anuales, API Keys, cuotas transaccionales, cooldown e idempotencia.

Todo offline: base de datos SQLite temporal, almacenes de estado en ``tmp_path``
y ningun proveedor real. Los escenarios de concurrencia crean competencia real
entre hilos y verifican el **estado final** de la base de datos.
"""

from __future__ import annotations

import datetime as dt
import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db as db_module
from app.db import ApiClient, LikeRequest, OrderEventRow
from app.domain import Role
from app.licenses import (
    from_store,
    ANNUAL_LICENSE_DAYS,
    LEGACY_EXPIRED_MESSAGE,
    LicenseError,
    LicenseErrorCode,
    annual_expiry,
    check_license,
    ensure_aware,
    license_view,
    reserve_quota,
)
from app.main import app
from app.repository import SQLiteRepository, make_repository
from app.security import generate_api_key, hash_api_key
from app.target_cooldown import TargetCooldown
from app.task_queue import TaskQueue


def _utc(*args) -> dt.datetime:
    return dt.datetime(*args, tzinfo=dt.timezone.utc)


@pytest.fixture()
def state_home(tmp_path):
    """Point the queue/cooldown stores at a throwaway folder.

    ``settings`` is a frozen dataclass, so the override goes through
    ``object.__setattr__`` exactly like the shared conftest fixture does.
    """
    from app.config import settings

    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


@pytest.fixture()
def bare_client(temp_db):
    """TestClient with no API key. Local, because conftest has no such fixture."""
    return TestClient(app)


@pytest.fixture()
def client(temp_db):
    """Bare TestClient bound to the isolated database.

    ``tests/conftest.py`` has no shared ``client`` fixture, so this file defines
    its own; callers set the ``X-API-Key`` header per request.
    """
    return TestClient(app)


@pytest.fixture()
def licensed_client_row(session):
    """Create a client with a 365-day license and return ``(row, plaintext)``."""
    full_key, prefix, key_hash = generate_api_key()
    client = ApiClient(
        name="licenciado",
        role=Role.OPERATOR.value,
        key_prefix=prefix,
        key_hash=key_hash,
        plan_tier="VIP_ANUAL_2026",
        daily_limit=100,
        expires_at=annual_expiry(_utc(2026, 1, 1)),
        license_status="active",
    )
    session.add(client)
    session.commit()
    session.refresh(client)
    return client, full_key


@pytest.fixture()
def repo(session, state_home):
    return make_repository("sqlite", session=session, home=state_home)


@pytest.fixture()
def api(client, licensed_client_row):
    """TestClient with the licensed client's key."""
    _row, key = licensed_client_row
    c = TestClient(app)
    c.headers.update({"X-API-Key": key})
    return c


# =========================================================================== #
# 12.1 API Keys y licencias
# =========================================================================== #


def test_valid_key_authenticates(api):
    r = api.get("/api/license")
    assert r.status_code == 200
    assert r.json()["plan_tier"] == "VIP_ANUAL_2026"


def test_unknown_key_is_rejected(bare_client):
    r = bare_client.get("/api/license", headers={"X-API-Key": "k999_dead_beef"})
    assert r.status_code == 401


def test_revoked_key_is_rejected(bare_client, licensed_client_row, session):
    _row, key = licensed_client_row
    row = session.execute(select(ApiClient).where(ApiClient.name == "licenciado")).scalar_one()
    row.active = False
    row.revoked_at = dt.datetime.now(dt.timezone.utc)
    session.commit()
    r = bare_client.get("/api/license", headers={"X-API-Key": key})
    assert r.status_code == 401


def test_expired_license_returns_403(api, licensed_client_row, session):
    row, _key = licensed_client_row
    row.expires_at = _utc(2020, 1, 1)
    session.commit()
    r = api.get("/api/license")
    assert r.status_code == 403
    assert r.headers.get("X-License-Error") == "LICENSE_EXPIRED"
    # Texto historico exigido por el contrato del cliente.
    assert r.json()["detail"] == LEGACY_EXPIRED_MESSAGE


def test_expiry_exactly_now_is_expired():
    client = ApiClient(
        name="borde",
        role="operator",
        key_prefix="x",
        key_hash="h",
        expires_at=_utc(2026, 6, 1, 12, 0),
        license_status="active",
        active=True,
    )
    with pytest.raises(LicenseError) as exc:
        check_license(client, now=_utc(2026, 6, 1, 12, 0))
    assert exc.value.code == LicenseErrorCode.LICENSE_EXPIRED.value


def test_license_valid_one_second_before_expiry():
    client = ApiClient(
        name="borde2",
        role="operator",
        key_prefix="x",
        key_hash="h",
        expires_at=_utc(2026, 6, 1, 12, 0),
        license_status="active",
        active=True,
    )
    # Un segundo antes sigue vigente: la comparacion es now >= expires.
    check_license(client, now=_utc(2026, 6, 1, 11, 59, 59))


def test_naive_expiry_from_external_input_is_rejected():
    """Una fecha sin zona construida por nosotros es un error, no se asume."""
    with pytest.raises(LicenseError) as exc:
        ensure_aware(dt.datetime(2026, 6, 1, 12, 0))
    assert exc.value.code == LicenseErrorCode.INVALID_LICENSE_DATA.value


def test_naive_expiry_from_store_is_normalised_to_utc():
    """Un valor sin zona **leido de SQLite** se interpreta como UTC (politica).

    SQLite no guarda zona, asi que un ``expires_at`` legitimo vuelve sin
    ``tzinfo``. La politica es explicita: lo que escribimos es UTC. Nunca se usa
    la zona local del servidor.
    """
    assert from_store(dt.datetime(2026, 6, 1, 12, 0)) == _utc(2026, 6, 1, 12, 0)


def test_ensure_aware_converts_to_utc():
    tz = dt.timezone(dt.timedelta(hours=-5))
    moment = dt.datetime(2026, 1, 1, 12, 0, tzinfo=tz)
    assert ensure_aware(moment) == _utc(2026, 1, 1, 17, 0)


def test_database_never_stores_the_full_key(session, licensed_client_row):
    _row, key = licensed_client_row
    rows = session.execute(select(ApiClient)).scalars().all()
    for row in rows:
        assert row.key_hash != key
        assert key not in (row.key_hash or "")
    # El hash guardado es HMAC con pepper, no la clave.
    assert rows[0].key_hash == hash_api_key(key)


def test_key_never_appears_in_error_messages(bare_client, licensed_client_row):
    _row, key = licensed_client_row
    r = bare_client.get("/api/license", headers={"X-API-Key": key + "malo"})
    assert r.status_code == 401
    assert key not in r.text
    assert "k999" not in r.text


def test_authentication_never_renews_license(api, licensed_client_row, session):
    row, _key = licensed_client_row
    before = row.expires_at
    for _ in range(3):
        api.get("/api/license")
    session.expire_all()
    refreshed = session.get(ApiClient, row.id)
    assert refreshed.expires_at == before


def test_negative_quota_is_rejected(session, licensed_client_row):
    """Una cuota negativa la rechaza la restriccion CHECK de la base de datos."""
    from sqlalchemy.exc import IntegrityError

    row, _key = licensed_client_row
    row.daily_limit = -5
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    # Y si un valor invalido llegara por otra via, la capa de licencia lo para.
    row.daily_limit = 0
    row.plan_tier = "VIP_ANUAL_2026"
    session.commit()
    row.daily_limit = 0  # 0 = usar la politica por defecto
    assert license_view(row).daily_limit > 0


def test_negative_amount_is_rejected(repo, licensed_client_row):
    row, _key = licensed_client_row
    adm = repo.admit_order(client=row, uid="123456789", region="BR", amount=-1)
    assert adm.accepted is False
    assert adm.http_status == 422


def test_suspended_license_is_rejected(session, licensed_client_row):
    row, _key = licensed_client_row
    row.license_status = "suspended"
    session.commit()
    with pytest.raises(LicenseError) as exc:
        check_license(row)
    assert exc.value.code == LicenseErrorCode.LICENSE_SUSPENDED.value


def test_unknown_status_is_rejected_safely(session, licensed_client_row):
    row, _key = licensed_client_row
    row.license_status = "banana"
    session.commit()
    with pytest.raises(LicenseError) as exc:
        check_license(row)
    assert exc.value.code == LicenseErrorCode.INVALID_LICENSE_DATA.value


def test_annual_expiry_is_exact_days():
    start = _utc(2026, 1, 1)
    expiry = annual_expiry(start)
    assert (expiry - start).days == ANNUAL_LICENSE_DAYS


# =========================================================================== #
# 12.2 Cuotas y concurrencia
# =========================================================================== #


def test_quota_of_100_rejects_second_of_two_70(repo, licensed_client_row):
    row, _key = licensed_client_row
    first = repo.admit_order(client=row, uid="111111111", region="BR", amount=70)
    assert first.accepted is True
    second = repo.admit_order(client=row, uid="222222222", region="BR", amount=70)
    assert second.accepted is False
    assert second.http_status == 429
    assert second.code == LicenseErrorCode.DAILY_QUOTA_EXCEEDED.value


def test_concurrent_requests_never_exceed_daily_quota(temp_db, state_home):
    """Dos hilos compiten por 70 con limite 100: solo uno puede pasar."""
    session = db_module.SessionLocal()
    full_key, prefix, key_hash = generate_api_key()
    client = ApiClient(
        name="concurrente",
        role=Role.OPERATOR.value,
        key_prefix=prefix,
        key_hash=key_hash,
        daily_limit=100,
        expires_at=annual_expiry(_utc(2026, 1, 1)),
        license_status="active",
    )
    session.add(client)
    session.commit()
    client_id = client.id
    session.close()

    results: list[bool] = []
    lock = threading.Lock()

    def worker(uid: str):
        s = db_module.SessionLocal()
        try:
            c = s.get(ApiClient, client_id)
            r = make_repository("sqlite", session=s, home=state_home)
            adm = r.admit_order(client=c, uid=uid, region="BR", amount=70)
            with lock:
                results.append(adm.accepted)
        finally:
            s.close()

    threads = [threading.Thread(target=worker, args=(f"30000000{i}",)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Como maximo una se acepta: 70+70=140 superaria el limite de 100.
    assert results.count(True) <= 1

    check = db_module.SessionLocal()
    final = check.get(ApiClient, client_id)
    assert final.likes_reserved_today <= 100
    check.close()


def test_quota_not_consumed_when_cooldown_rejects(repo, licensed_client_row):
    row, _key = licensed_client_row
    first = repo.admit_order(client=row, uid="555555555", region="BR", amount=10)
    assert first.accepted is True
    reserved_after_first = row.likes_reserved_today
    # Mismo UID: cooldown activo -> rechazo sin consumir cuota.
    second = repo.admit_order(client=row, uid="555555555", region="BR", amount=10)
    assert second.accepted is False
    assert second.code == "TARGET_COOLDOWN_ACTIVE"
    assert row.likes_reserved_today == reserved_after_first


def test_rollback_leaves_no_partial_credits(session, repo, licensed_client_row, monkeypatch):
    """Si la persistencia falla, no queda cuota consumida."""
    row, _key = licensed_client_row
    import app.repository as repo_module

    original = repo_module.reserve_quota

    def _boom(*a, **k):
        original(*a, **k)
        raise RuntimeError("fallo simulado despues de reservar")

    monkeypatch.setattr(repo_module, "reserve_quota", _boom)
    with pytest.raises(RuntimeError):
        repo.admit_order(client=row, uid="666666666", region="BR", amount=50)
    session.expire_all()
    refreshed = session.get(ApiClient, row.id)
    assert refreshed.likes_reserved_today == 0


def test_repeated_idempotency_key_does_not_consume_twice(repo, licensed_client_row):
    row, _key = licensed_client_row
    first = repo.admit_order(
        client=row, uid="777777777", region="BR", amount=30, idempotency_key="dup-1"
    )
    assert first.accepted is True
    reserved = row.likes_reserved_today
    second = repo.admit_order(
        client=row, uid="777777777", region="BR", amount=30, idempotency_key="dup-1"
    )
    assert second.replayed is True
    assert second.request.id == first.request.id
    assert row.likes_reserved_today == reserved


def test_idempotency_key_with_different_content_conflicts(repo, licensed_client_row):
    row, _key = licensed_client_row
    repo.admit_order(client=row, uid="888888888", region="BR", amount=10, idempotency_key="dup-2")
    conflict = repo.admit_order(
        client=row, uid="999999999", region="BR", amount=10, idempotency_key="dup-2"
    )
    assert conflict.accepted is False
    assert conflict.http_status == 409
    assert conflict.code == "IDEMPOTENCY_CONFLICT"


def test_http_429_on_quota_exhausted(api, licensed_client_row, session):
    row, _key = licensed_client_row
    row.daily_limit = 10
    session.commit()
    first = api.post("/api/orders", json={"uid": "101010101", "region": "BR", "amount": 10})
    assert first.status_code == 200
    second = api.post("/api/orders", json={"uid": "202020202", "region": "BR", "amount": 10})
    assert second.status_code == 429
    assert second.json()["detail"]["code"] == "DAILY_QUOTA_EXCEEDED"


def test_release_quota_compensates(repo, licensed_client_row):
    from app.licenses import release_quota

    row, _key = licensed_client_row
    repo.admit_order(client=row, uid="121212121", region="BR", amount=40)
    assert row.likes_reserved_today == 40
    release_quota(repo.session, row, 40)
    repo.session.commit()
    assert row.likes_reserved_today == 0


# =========================================================================== #
# 12.3 Cooldown
# =========================================================================== #


def test_same_uid_cannot_exceed_cooldown_under_concurrency(state_home):
    cd = TargetCooldown(state_home / "cd.db", cooldown_seconds=24 * 60 * 60)
    decisions: list[bool] = []
    lock = threading.Lock()

    def worker():
        d = cd.acquire("900000001")
        with lock:
            decisions.append(d.acquired)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert decisions.count(True) == 1


def test_different_uids_do_not_block_each_other(repo, licensed_client_row):
    row, _key = licensed_client_row
    a = repo.admit_order(client=row, uid="313131313", region="BR", amount=5)
    b = repo.admit_order(client=row, uid="414141414", region="BR", amount=5)
    assert a.accepted is True and b.accepted is True


def test_rejected_request_does_not_create_cooldown(repo, licensed_client_row, session):
    """Una cuota agotada se rechaza sin dejar cooldown en el UID."""
    row, _key = licensed_client_row
    row.daily_limit = 5
    session.commit()
    repo.admit_order(client=row, uid="515151515", region="BR", amount=5)  # ok
    rejected = repo.admit_order(client=row, uid="616161616", region="BR", amount=5)  # sin cuota
    assert rejected.accepted is False
    # El UID rechazado no debe quedar con cooldown.
    assert repo.cooldowns.peek("616161616").acquired is True


def test_cooldown_uses_utc_policy(state_home):
    cd = TargetCooldown(state_home / "cd2.db", cooldown_seconds=24 * 60 * 60)
    start = _utc(2026, 1, 1, 0, 0)
    assert cd.acquire("717171717", now=start).acquired is True
    # 23 h despues sigue activo; 25 h despues ya expiro.
    assert cd.acquire("717171717", now=_utc(2026, 1, 1, 23, 0)).acquired is False
    assert cd.acquire("717171717", now=_utc(2026, 1, 2, 1, 0)).acquired is True


def test_accepted_order_persists_cooldown(repo, licensed_client_row, state_home):
    row, _key = licensed_client_row
    repo.admit_order(client=row, uid="818181818", region="BR", amount=1)
    # El cooldown quedo en el almacen tras aceptar.
    assert repo.cooldowns.peek("818181818").acquired is False


# =========================================================================== #
# 12.4 Outbox y recuperación
# =========================================================================== #


def test_order_and_queued_event_are_atomic(repo, licensed_client_row, session):
    row, _key = licensed_client_row
    adm = repo.admit_order(client=row, uid="919191919", region="BR", amount=7)
    assert adm.accepted is True
    event = session.get(OrderEventRow, adm.event_id)
    assert event is not None
    assert event.event == "order.queued"
    assert event.order_id == str(adm.request.id)
    assert event.delivered == 0


def test_failed_admission_leaves_no_order(session, repo, licensed_client_row, monkeypatch):
    row, _key = licensed_client_row
    import app.repository as repo_module

    original = repo_module.reserve_quota

    def _boom(*a, **k):
        original(*a, **k)
        raise RuntimeError("boom")

    monkeypatch.setattr(repo_module, "reserve_quota", _boom)
    before = session.execute(select(LikeRequest)).scalars().all()
    with pytest.raises(RuntimeError):
        repo.admit_order(client=row, uid="121212122", region="BR", amount=3)
    session.rollback()
    after = session.execute(select(LikeRequest)).scalars().all()
    assert len(after) == len(before)


def test_restart_recovers_pending_event(repo, licensed_client_row, state_home):
    """Un evento persistido sobrevive a reabrir el outbox."""
    from app.order_events import OutboxStore

    row, _key = licensed_client_row
    adm = repo.admit_order(client=row, uid="131313131", region="BR", amount=2)
    # El outbox de M64 lee la misma tabla (mismo archivo de base de datos).
    store = OutboxStore(db_module._engine.url.database)
    pending = store.pending()
    assert any(e.event_id == adm.event_id for e in pending)


def test_repeated_processing_does_not_duplicate_event(repo, licensed_client_row, session):
    row, _key = licensed_client_row
    first = repo.admit_order(
        client=row, uid="141414141", region="BR", amount=2, idempotency_key="ev-1"
    )
    repo.admit_order(
        client=row, uid="141414141", region="BR", amount=2, idempotency_key="ev-1"
    )
    events = session.execute(select(OrderEventRow)).scalars().all()
    matching = [e for e in events if e.order_id == str(first.request.id)]
    assert len(matching) == 1


def test_webhooks_disabled_make_no_network_calls(repo, licensed_client_row, monkeypatch):
    """Sin webhooks habilitados, admit_order no abre ninguna conexion."""
    import socket

    def _no_network(*_a, **_k):  # pragma: no cover - solo falla si se llama
        raise AssertionError("admit_order intento abrir red con webhooks deshabilitados")

    monkeypatch.setattr(socket.socket, "connect", _no_network)
    row, _key = licensed_client_row
    adm = repo.admit_order(client=row, uid="151515151", region="BR", amount=1)
    assert adm.accepted is True


def test_outbox_event_not_marked_delivered(repo, licensed_client_row, session):
    row, _key = licensed_client_row
    adm = repo.admit_order(client=row, uid="161616161", region="BR", amount=1)
    event = session.get(OrderEventRow, adm.event_id)
    assert event.delivered == 0  # persistido, NO entregado externamente


# =========================================================================== #
# 12.5 Semántica del simulador
# =========================================================================== #


def test_accepted_order_is_simulated_and_unconfirmed(api, licensed_client_row):
    r = api.post("/api/orders", json={"uid": "171717171", "region": "BR", "amount": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["simulated"] is True
    assert body["confirmed"] is False
    assert body["accepted"] is True


def test_no_response_claims_real_delivery(api, licensed_client_row):
    r = api.post("/api/orders", json={"uid": "181818181", "region": "BR", "amount": 5})
    text = r.text.lower()
    assert "confirmado" not in text
    assert "entregado" not in text
    assert r.json()["confirmed"] is False


def test_order_invalid_uid_returns_422(api):
    r = api.post("/api/orders", json={"uid": "no-numerico", "region": "BR", "amount": 5})
    assert r.status_code == 422


def test_order_rejects_extra_fields(api):
    r = api.post(
        "/api/orders",
        json={"uid": "191919191", "region": "BR", "amount": 5, "daily_limit": 999999},
    )
    assert r.status_code == 422  # extra="forbid": no se puede subir la cuota


def test_order_rejects_non_positive_amount(api):
    r = api.post("/api/orders", json={"uid": "202020202", "region": "BR", "amount": 0})
    assert r.status_code == 422


# =========================================================================== #
# Endpoints auxiliares: renovación y rotación
# =========================================================================== #


def test_admin_renewal_extends_license(api_keys, client, session):
    keys = api_keys()
    row = session.execute(select(ApiClient).where(ApiClient.name == "test-operator")).scalar_one()
    row.expires_at = _utc(2026, 1, 1)
    session.commit()
    r = client.post(
        f"/api/clients/{row.id}/license/renew",
        json={"days": 365, "extend": True},
        headers={"X-API-Key": keys["admin"]},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["expires_at"] is not None
    # Se extendio desde el vencimiento anterior.
    assert body["expires_at"] > "2026-01-01"


def test_rotation_invalidates_old_key(client, session, licensed_client_row):
    row, old_key = licensed_client_row
    keys_admin = None
    # Necesitamos un admin para rotar; creamos uno.
    full_key, prefix, key_hash = generate_api_key()
    admin = ApiClient(
        name="rotador", role=Role.ADMIN.value, key_prefix=prefix, key_hash=key_hash
    )
    session.add(admin)
    session.commit()
    keys_admin = full_key

    # La clave vieja funciona antes de rotar.
    c = TestClient(app)
    assert c.get("/api/license", headers={"X-API-Key": old_key}).status_code == 200

    r = client.post(f"/api/clients/{row.id}/rotate", headers={"X-API-Key": keys_admin})
    assert r.status_code == 200
    new_key = r.json()["api_key"]
    assert new_key != old_key

    # La clave vieja ya no autentica; la nueva si.
    assert c.get("/api/license", headers={"X-API-Key": old_key}).status_code == 401
    assert c.get("/api/license", headers={"X-API-Key": new_key}).status_code == 200


def test_license_view_hides_secrets(api, licensed_client_row):
    r = api.get("/api/license")
    assert r.status_code == 200
    body = r.json()
    assert "key_hash" not in body
    assert "api_key" not in body


def test_postgres_backend_still_fails_explicitly():
    from app.repository import RepositoryNotImplemented

    with pytest.raises(RepositoryNotImplemented):
        make_repository("postgres")
