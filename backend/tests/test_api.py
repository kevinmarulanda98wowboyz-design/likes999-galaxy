"""API-level tests using FastAPI's TestClient (real HTTP stack, real DB)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app import main
from app import providers as providers_module


@pytest.fixture()
def client(temp_db, set_setting):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    with TestClient(main.app) as c:
        yield c


class TestHealthAndProviders:
    def test_health(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["app"] == "LIKES 999"
        assert body["dry_run"] is True

    def test_providers_lists_only_safe_adapters(self, client):
        r = client.get("/api/providers")
        assert r.status_code == 200
        keys = [p["key"] for p in r.json()]
        assert keys == ["simulated"]


class TestCreateRequest:
    def test_dry_run_request(self, client):
        r = client.post("/api/requests", json={"uid": "123456789", "region": "BR", "amount": 10})
        assert r.status_code == 200
        body = r.json()
        assert body["accepted"] is True
        assert body["request"]["status"] == "simulado"
        assert body["request"]["is_confirmed"] is False

    def test_invalid_uid(self, client):
        r = client.post("/api/requests", json={"uid": "nope", "region": "BR"})
        assert r.status_code == 200
        body = r.json()
        assert body["accepted"] is False
        assert body["rejection_code"] == "uid_invalido"

    def test_invalid_region(self, client):
        r = client.post("/api/requests", json={"uid": "123456", "region": "ZZ"})
        assert r.json()["rejection_code"] == "region_no_soportada"

    def test_amount_over_max_is_422(self, client):
        r = client.post("/api/requests", json={"uid": "123456", "region": "BR", "amount": 99999})
        assert r.status_code == 422


class TestLookupAndMetrics:
    def test_get_request_and_events(self, client):
        created = client.post(
            "/api/requests", json={"uid": "555666777", "region": "BR", "amount": 5}
        ).json()
        req_id = created["request"]["id"]

        r = client.get(f"/api/requests/{req_id}")
        assert r.status_code == 200
        assert r.json()["uid"] == "555666777"

        events = client.get(f"/api/requests/{req_id}/events").json()
        assert len(events) >= 1
        assert events[0]["to_status"] == "solicitado"

    def test_missing_request_is_404(self, client):
        assert client.get("/api/requests/999999").status_code == 404

    def test_metrics_reflect_rejections(self, client):
        client.post("/api/requests", json={"uid": "bad", "region": "BR"})
        m = client.get("/api/metrics").json()
        assert m["total_requests"] >= 1
        assert m["rejected_requests"] >= 1
        assert m["confirmed_requests"] == 0

    def test_list_filters(self, client):
        client.post("/api/requests", json={"uid": "101010101", "region": "SAC"})
        rows = client.get("/api/requests", params={"region": "SAC"}).json()
        assert all(r["region"] == "SAC" for r in rows)


class TestAdminPanel:
    def test_admin_renders(self, client):
        client.post("/api/requests", json={"uid": "121212121", "region": "BR"})
        r = client.get("/admin")
        assert r.status_code == 200
        assert "KEVIN" in r.text
        assert "Panel de administracion" in r.text

    def test_admin_never_claims_confirmation_without_evidence(self, client):
        client.post("/api/requests", json={"uid": "131313131", "region": "BR"})
        r = client.get("/admin")
        # Dry-run rows must be labelled 'simulado', and the panel must warn.
        assert "simulado" in r.text
        assert "evidencia" in r.text.lower()
