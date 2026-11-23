"""M115: portal API Reventa conectado a licencias, claves y pedidos reales.

Las pruebas usan el TestClient real, la base SQLite aislada y las rutas de
sesión/CSRF de producción. No hay mocks de los servicios ni de la persistencia.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from app import db as db_module
from app.db import ApiClient
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str = "reseller@example.com") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": email,
            "password": "clave-segura-123",
            "display_name": "Revendedor",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _admin(client: TestClient) -> dict:
    response = client.post(
        "/api/v2/admin/login",
        json={"username": "admin", "password": "test-admin-password"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_reseller_empty_state_is_real_and_not_fabricated(client):
    _register(client)
    payload = client.get("/api/v2/reseller")
    assert payload.status_code == 200, payload.text
    data = payload.json()
    assert data["license"] is None
    assert data["keys"] == []
    assert data["orders"] == []
    assert data["payment_enabled"] is False
    assert {plan["name"] for plan in data["plans"]} == {
        "API Starter",
        "API Business",
        "API Enterprise",
    }
    assert all(plan["checkout_enabled"] is False for plan in data["plans"])


def test_admin_provisions_license_then_user_issues_key_and_places_order(
    client, tmp_path, set_setting
):
    set_setting("state_home", str(tmp_path))
    account = _register(client)
    user_id = account["user"]["id"]
    admin = _admin(client)
    provision = client.post(
        "/api/v2/admin/reseller/license",
        json={"user_id": user_id, "plan_code": "api_business", "days": 30},
        headers={"X-CSRF-Token": admin["csrf"]},
    )
    assert provision.status_code == 200, provision.text
    license_data = provision.json()["license"]
    assert license_data["plan"]["name"] == "API Business"
    assert license_data["daily_limit"] == 5000
    assert license_data["key_active"] is False

    portal = client.get("/api/v2/reseller").json()
    assert portal["license"]["plan"]["code"] == "api_business"
    assert portal["license"]["key_active"] is False

    missing_csrf = client.post("/api/v2/reseller/keys", json={"name": "Bot"})
    assert missing_csrf.status_code == 403

    issued = client.post(
        "/api/v2/reseller/keys",
        json={"name": "Bot principal"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert issued.status_code == 200, issued.text
    key_data = issued.json()
    assert key_data["api_key"].startswith("sec_")
    assert key_data["rotated"] is False
    assert key_data["license"]["key_active"] is True

    portal = client.get("/api/v2/reseller").json()
    assert portal["license"]["key_active"] is True
    assert portal["license"]["key_prefix"]
    assert "key_hash" not in portal["license"]
    assert all("key_hash" not in key for key in portal["keys"])

    order = client.post(
        "/api/orders",
        json={
            "uid": "123456789",
            "region": "SAC",
            "amount": 10,
            "idempotency_key": "m115-order-1",
        },
        headers={"X-API-Key": key_data["api_key"]},
    )
    assert order.status_code == 200, order.text
    assert order.json()["accepted"] is True
    assert order.json()["simulated"] is True
    assert order.json()["confirmed"] is False

    orders = client.get("/api/v2/reseller/orders").json()["items"]
    assert len(orders) == 1
    assert orders[0]["reference"].startswith("#ORD-")
    assert "••••" in orders[0]["uid"]
    assert orders[0]["confirmed"] is False
    assert orders[0]["response"] == ""

    stats = client.get("/api/v2/reseller/stats").json()
    assert stats["orders_today"] == 1
    assert stats["quota_reserved_today"] == 10
    assert sum(hour["orders"] for hour in stats["hours"]) == 1

    revoked = client.post(
        f"/api/v2/reseller/keys/{portal['license']['license_id']}/revoke",
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["license"]["status"] == "revoked"

    denied = client.get("/api/license", headers={"X-API-Key": key_data["api_key"]})
    assert denied.status_code == 401


def test_history_returns_only_the_accounts_own_real_rows(client, session):
    account = _register(client, "history@example.com")
    other = _register(client, "history-other@example.com")
    assert other["user"]["id"] != account["user"]["id"]

    # Una orden de otro titular no puede aparecer en este historial.
    other_client = ApiClient(
        name="otro-cliente",
        role="operator",
        key_prefix="otro-prefix",
        key_hash="x" * 64,
    )
    session.add(other_client)
    session.commit()

    history = client.get("/api/v2/history")
    assert history.status_code == 200, history.text
    data = history.json()
    assert data["balance"] == 20
    assert data["requests"] == []
    assert data["stats"]["requests"] == 0
    assert all(row["amount"] for row in data["ledger"])


def test_key_rotation_keeps_previous_orders_visible(client, tmp_path, set_setting):
    set_setting("state_home", str(tmp_path))
    account = _register(client, "rotate-reseller@example.com")
    admin = _admin(client)
    provision = client.post(
        "/api/v2/admin/reseller/license",
        json={"user_id": account["user"]["id"], "plan_code": "api_starter", "days": 30},
        headers={"X-CSRF-Token": admin["csrf"]},
    )
    assert provision.status_code == 200, provision.text

    first = client.post(
        "/api/v2/reseller/keys",
        json={"name": "Primera"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert first.status_code == 200, first.text
    order = client.post(
        "/api/orders",
        json={
            "uid": "555666777",
            "region": "SAC",
            "amount": 7,
            "idempotency_key": "m115-rotate-order-1",
        },
        headers={"X-API-Key": first.json()["api_key"]},
    )
    assert order.status_code == 200, order.text

    second = client.post(
        "/api/v2/reseller/keys",
        json={"name": "Segunda"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert second.status_code == 200, second.text
    assert second.json()["rotated"] is True

    orders = client.get("/api/v2/reseller/orders").json()["items"]
    assert len(orders) == 1
    assert orders[0]["amount"] == 7


def test_reseller_key_revoke_rejects_another_account(client):
    owner = _register(client, "owner-reseller@example.com")
    other = _register(client, "other-reseller@example.com")
    admin = _admin(client)
    user_id = owner["user"]["id"]
    provision = client.post(
        "/api/v2/admin/reseller/license",
        json={"user_id": user_id, "plan_code": "api_starter", "days": 30},
        headers={"X-CSRF-Token": admin["csrf"]},
    )
    assert provision.status_code == 200, provision.text
    license_id = provision.json()["license"]["license_id"]

    # La sesión actual sigue siendo del segundo titular: no puede revocar la
    # licencia del primero.
    denied = client.post(
        f"/api/v2/reseller/keys/{license_id}/revoke",
        headers={"X-CSRF-Token": other["csrf"]},
    )
    assert denied.status_code == 404
