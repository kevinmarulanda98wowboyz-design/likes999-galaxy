"""Integration: the ``/api/whatsapp/simulate`` dry-run endpoint.

The endpoint lets the future bot adapter be built and tested without a phone.
These tests assert the two properties that matter: it requires authentication,
and it never dispatches anything.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app import providers as providers_module


@pytest.fixture()
def client(temp_db, set_setting, api_keys):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    with TestClient(main.app) as c:
        c.api_keys = api_keys()  # type: ignore[attr-defined]
        yield c


def auth(client, role: str) -> dict[str, str]:
    return {"X-API-Key": client.api_keys[role]}


class TestWhatsappSimulate:
    def test_requires_authentication(self, client):
        r = client.post("/api/whatsapp/simulate", json={"message": "/like 123456789"})
        assert r.status_code == 401

    def test_valid_command_returns_a_plan_not_a_send(self, client):
        r = client.post(
            "/api/whatsapp/simulate",
            json={"message": "/like 123456789 BR"},
            headers=auth(client, "viewer"),
        )
        assert r.status_code == 200
        body = r.json()
        assert body["uid"] == "123456789"
        assert body["region"] == "BR"
        # The whole point: it plans, it does not dispatch.
        assert body["would_dispatch"] is False
        assert "Nada fue enviado ni cobrado." in body["reply"]

    def test_no_request_row_is_created(self, client):
        from app.db import LikeRequest, SessionLocal

        client.post(
            "/api/whatsapp/simulate",
            json={"message": "/like 123456789 BR"},
            headers=auth(client, "viewer"),
        )
        # Simulating a command must be free of side effects on the database.
        session = SessionLocal()
        try:
            assert session.query(LikeRequest).count() == 0
        finally:
            session.close()

    def test_ambiguous_region_asks_the_operator(self, client):
        r = client.post(
            "/api/whatsapp/simulate",
            json={"message": "/like 100000001"},
            headers=auth(client, "viewer"),
        )
        assert r.status_code == 200
        body = r.json()
        assert body["region"] is None
        assert body["region_status"] in {"ambigua", "indeterminada", "falta"}

    def test_invalid_uid_is_reported_not_crashed(self, client):
        r = client.post(
            "/api/whatsapp/simulate",
            json={"message": "/like abc"},
            headers=auth(client, "viewer"),
        )
        assert r.status_code == 200
        body = r.json()
        assert body["action"] == "rechazar"
        assert body["rejection_code"] == "uid_invalido"

    def test_help_is_answered(self, client):
        r = client.post(
            "/api/whatsapp/simulate",
            json={"message": "/help"},
            headers=auth(client, "viewer"),
        )
        assert r.status_code == 200
        assert r.json()["action"] == "ayuda"
