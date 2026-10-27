"""Integration: the Discord dry-run and result-card endpoints.

Two properties matter most here: the endpoints require authentication, and the
result-card endpoint cannot be tricked into claiming a delivery.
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


class TestDiscordSimulate:
    def test_requires_authentication(self, client):
        r = client.post("/api/discord/simulate", json={"message": "/like 123456789"})
        assert r.status_code == 401

    def test_mention_prefixed_command_parses(self, client):
        r = client.post(
            "/api/discord/simulate",
            json={"message": "<@987654321> /like 123456789 BR"},
            headers=auth(client, "viewer"),
        )
        assert r.status_code == 200
        body = r.json()
        assert body["uid"] == "123456789"
        assert body["region"] == "BR"

    def test_never_dispatches(self, client):
        r = client.post(
            "/api/discord/simulate",
            json={"message": "/like 123456789 BR"},
            headers=auth(client, "viewer"),
        )
        assert r.json()["would_dispatch"] is False

    def test_region_is_not_guessed_when_absent(self, client):
        r = client.post(
            "/api/discord/simulate",
            json={"message": "/like 123456789"},
            headers=auth(client, "viewer"),
        )
        body = r.json()
        # The invariant is that no region is invented, whatever the resolver
        # reports (no_encontrado, ambigua, indeterminada, ...).
        assert body["region"] is None
        assert body["region_status"] != "resuelta"

    def test_creates_no_like_request(self, client):
        before = client.get("/api/metrics", headers=auth(client, "viewer")).json()
        client.post(
            "/api/discord/simulate",
            json={"message": "/like 123456789 BR"},
            headers=auth(client, "viewer"),
        )
        after = client.get("/api/metrics", headers=auth(client, "viewer")).json()
        assert after["total_requests"] == before["total_requests"]

    def test_viewer_role_is_enough(self, client):
        r = client.post(
            "/api/discord/simulate",
            json={"message": "/cuota"},
            headers=auth(client, "viewer"),
        )
        assert r.status_code == 200


class TestDiscordResultCard:
    def test_requires_authentication(self, client):
        r = client.post("/api/discord/result-card", json={"uid": "1"})
        assert r.status_code == 401

    def test_status_alone_is_not_confirmed(self, client):
        r = client.post(
            "/api/discord/result-card",
            json={"uid": "1", "status": "confirmado"},
            headers=auth(client, "viewer"),
        )
        body = r.json()
        assert body["confirmed"] is False
        assert "NO CONFIRMADO" in body["card"]

    def test_measured_increase_with_confirmed_status_is_confirmed(self, client):
        r = client.post(
            "/api/discord/result-card",
            json={
                "uid": "1",
                "status": "confirmado",
                "likes_before": 10,
                "likes_after": 60,
            },
            headers=auth(client, "viewer"),
        )
        body = r.json()
        assert body["confirmed"] is True
        assert "+50" in body["card"]

    def test_caller_supplied_delta_is_ignored_when_unconfirmed(self, client):
        r = client.post(
            "/api/discord/result-card",
            json={"uid": "1", "status": "enviado", "likes_added": 9999},
            headers=auth(client, "viewer"),
        )
        body = r.json()
        assert body["confirmed"] is False
        assert "9999" not in body["card"]

    def test_unmeasured_counters_render_as_no_medido(self, client):
        r = client.post(
            "/api/discord/result-card",
            json={"uid": "1", "status": "simulado"},
            headers=auth(client, "viewer"),
        )
        assert "no medido" in r.json()["card"]
