"""API-level tests using FastAPI's TestClient (real HTTP stack, real DB).

Every data endpoint is exercised *through* authentication: tests obtain real
API keys per role and assert that unauthenticated or under-privileged callers
cannot read or modify anything.
"""

from __future__ import annotations

import json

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


class TestHealthAndProviders:
    def test_health_is_public_but_hides_dsn(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["app"] == "LIKES 999"
        assert body["dry_run"] is True
        # The DSN must not leak by default.
        assert body["database"] == "<oculto>"

    def test_health_reports_a_revision_marker(self, client):
        """F-M79-1: /health names the deployed commit.

        A stale Render container (running an older commit than ``main``) is
        otherwise indistinguishable from a browser cache problem: the HTML
        looks old either way. This marker makes the deploy state observable.
        """
        body = client.get("/health").json()
        assert "revision" in body
        assert isinstance(body["revision"], str)
        assert body["revision"] != ""

    def test_health_revision_is_not_a_secret_dump(self, client):
        body = client.get("/health").json()
        text = json.dumps(body).lower()
        for forbidden in ("password", "pepper", "session", "token", "secret"):
            assert forbidden not in text

    def test_providers_requires_authentication(self, client):
        assert client.get("/api/providers").status_code == 401

    def test_providers_lists_only_safe_adapters_when_authenticated(self, client):
        r = client.get("/api/providers", headers=auth(client, "viewer"))
        assert r.status_code == 200
        keys = [p["key"] for p in r.json()]
        assert keys == ["simulated"]


class TestAuthenticationRequired:
    """No data endpoint may answer without a valid key."""

    @pytest.mark.parametrize(
        "method,path",
        [
            ("get", "/api/providers"),
            ("get", "/api/requests"),
            ("get", "/api/requests/1"),
            ("get", "/api/requests/1/events"),
            ("get", "/api/metrics"),
            ("get", "/api/clients"),
            ("get", "/api/whoami"),
        ],
    )
    def test_reads_are_401_without_key(self, client, method, path):
        r = getattr(client, method)(path)
        assert r.status_code == 401, path

    def test_write_is_401_without_key(self, client):
        r = client.post("/api/requests", json={"uid": "123456789", "region": "BR"})
        assert r.status_code == 401

    def test_invalid_key_is_401(self, client):
        r = client.get("/api/metrics", headers={"X-API-Key": "k999_deadbeef_nope"})
        assert r.status_code == 401

    def test_malformed_key_is_401(self, client):
        assert client.get("/api/metrics", headers={"X-API-Key": "garbage"}).status_code == 401

    def test_401_body_never_echoes_the_supplied_key(self, client):
        secret = "k999_abcd_supersecretvalue"
        r = client.get("/api/metrics", headers={"X-API-Key": secret})
        assert r.status_code == 401
        assert secret not in r.text


class TestRoleAuthorization:
    def test_viewer_cannot_submit(self, client):
        r = client.post(
            "/api/requests",
            json={"uid": "123456789", "region": "BR", "amount": 10},
            headers=auth(client, "viewer"),
        )
        assert r.status_code == 403

    def test_viewer_cannot_list_clients(self, client):
        assert client.get("/api/clients", headers=auth(client, "viewer")).status_code == 403

    def test_operator_cannot_list_clients(self, client):
        assert client.get("/api/clients", headers=auth(client, "operator")).status_code == 403

    def test_operator_can_submit_but_not_administer(self, client):
        ok = client.post(
            "/api/requests",
            json={"uid": "123456789", "region": "BR", "amount": 10},
            headers=auth(client, "operator"),
        )
        assert ok.status_code == 200
        assert ok.json()["accepted"] is True
        assert client.get("/api/clients", headers=auth(client, "operator")).status_code == 403

    def test_admin_can_list_clients(self, client):
        r = client.get("/api/clients", headers=auth(client, "admin"))
        assert r.status_code == 200
        assert len(r.json()) == 3

    def test_bearer_header_is_accepted(self, client):
        r = client.get(
            "/api/metrics", headers={"Authorization": f"Bearer {client.api_keys['viewer']}"}
        )
        assert r.status_code == 200


class TestResolveEndpoint:
    """``POST /api/resolve`` — read-only profile/region lookup."""

    def test_resolve_requires_authentication(self, client):
        r = client.post("/api/resolve", json={"uid": "100000001"})
        assert r.status_code == 401

    def test_viewer_may_resolve_a_profile(self, client):
        r = client.post(
            "/api/resolve", json={"uid": "200000002"}, headers=auth(client, "viewer")
        )
        assert r.status_code == 200
        body = r.json()
        assert body["resolved"] is True
        assert body["profile"]["status"] == "resuelta"
        assert body["profile"]["region"] == "IND"
        assert body["profile"]["nickname"] == "IndiaPlayer"

    def test_ambiguous_profile_reports_no_region(self, client):
        r = client.post(
            "/api/resolve", json={"uid": "100000001"}, headers=auth(client, "viewer")
        )
        assert r.status_code == 200
        body = r.json()
        assert body["resolved"] is False
        assert body["profile"]["status"] == "ambigua"
        # Must not default to BR.
        assert body["profile"]["region"] is None
        assert "BR" in body["profile"]["candidate_regions"]

    def test_unknown_uid_reports_no_encontrado(self, client):
        r = client.post(
            "/api/resolve", json={"uid": "999999999"}, headers=auth(client, "viewer")
        )
        assert r.status_code == 200
        body = r.json()
        assert body["resolved"] is False
        assert body["profile"]["status"] == "no_encontrado"

    def test_malformed_uid_reports_uid_invalido(self, client):
        r = client.post(
            "/api/resolve", json={"uid": "abc"}, headers=auth(client, "viewer")
        )
        assert r.status_code == 200
        body = r.json()
        assert body["resolved"] is False
        assert body["profile"]["status"] == "uid_invalido"

    def test_resolve_never_returns_secrets(self, client):
        r = client.post(
            "/api/resolve", json={"uid": "200000002"}, headers=auth(client, "viewer")
        )
        body = r.json()["profile"]
        # The profile payload has a fixed shape with no credential fields.
        assert set(body) == {
            "uid",
            "status",
            "nickname",
            "region",
            "likes",
            "source",
            "candidate_regions",
            "detail",
            "likes_verified",
            "resolver",
        }
        assert "password" not in r.text.lower()


class TestCreateRequest:
    def test_dry_run_request(self, client):
        r = client.post(
            "/api/requests",
            json={"uid": "123456789", "region": "BR", "amount": 10},
            headers=auth(client, "operator"),
        )
        assert r.status_code == 200
        body = r.json()
        assert body["accepted"] is True
        assert body["request"]["status"] == "simulado"
        assert body["request"]["is_confirmed"] is False

    def test_request_records_actor(self, client):
        r = client.post(
            "/api/requests",
            json={"uid": "123456789", "region": "BR", "amount": 10},
            headers=auth(client, "operator"),
        )
        assert r.json()["request"]["actor"] == "test-operator"

    def test_invalid_uid(self, client):
        r = client.post(
            "/api/requests",
            json={"uid": "nope", "region": "BR"},
            headers=auth(client, "operator"),
        )
        assert r.status_code == 200
        body = r.json()
        assert body["accepted"] is False
        assert body["rejection_code"] == "uid_invalido"

    def test_invalid_region(self, client):
        r = client.post(
            "/api/requests",
            json={"uid": "123456", "region": "ZZ"},
            headers=auth(client, "operator"),
        )
        assert r.json()["rejection_code"] == "region_no_soportada"

    def test_amount_over_max_is_422(self, client):
        r = client.post(
            "/api/requests",
            json={"uid": "123456", "region": "BR", "amount": 99999},
            headers=auth(client, "operator"),
        )
        assert r.status_code == 422


class TestLookupAndMetrics:
    def test_get_request_and_events(self, client):
        created = client.post(
            "/api/requests",
            json={"uid": "555666777", "region": "BR", "amount": 5},
            headers=auth(client, "operator"),
        ).json()
        req_id = created["request"]["id"]

        r = client.get(f"/api/requests/{req_id}", headers=auth(client, "viewer"))
        assert r.status_code == 200
        assert r.json()["uid"] == "555666777"

        events = client.get(
            f"/api/requests/{req_id}/events", headers=auth(client, "viewer")
        ).json()
        assert len(events) >= 1
        assert events[0]["to_status"] == "solicitado"

    def test_missing_request_is_404(self, client):
        r = client.get("/api/requests/999999", headers=auth(client, "viewer"))
        assert r.status_code == 404

    def test_metrics_reflect_rejections(self, client):
        client.post(
            "/api/requests",
            json={"uid": "bad", "region": "BR"},
            headers=auth(client, "operator"),
        )
        m = client.get("/api/metrics", headers=auth(client, "viewer")).json()
        assert m["total_requests"] >= 1
        assert m["rejected_requests"] >= 1
        assert m["confirmed_requests"] == 0

    def test_list_filters(self, client):
        client.post(
            "/api/requests",
            json={"uid": "101010101", "region": "SAC"},
            headers=auth(client, "operator"),
        )
        rows = client.get(
            "/api/requests", params={"region": "SAC"}, headers=auth(client, "viewer")
        ).json()
        assert all(r["region"] == "SAC" for r in rows)


class TestClientAdministration:
    def test_create_client_returns_key_once(self, client):
        r = client.post(
            "/api/clients",
            json={"name": "whatsapp-bot", "role": "operator"},
            headers=auth(client, "admin"),
        )
        assert r.status_code == 201
        body = r.json()
        assert body["api_key"].startswith("k999_")
        assert "key_hash" not in body["client"]

    def test_created_key_actually_works(self, client):
        key = client.post(
            "/api/clients",
            json={"name": "bot-2", "role": "operator"},
            headers=auth(client, "admin"),
        ).json()["api_key"]
        r = client.get("/api/whoami", headers={"X-API-Key": key})
        assert r.status_code == 200
        assert r.json()["name"] == "bot-2"

    def test_duplicate_name_is_409(self, client):
        payload = {"name": "dup", "role": "viewer"}
        client.post("/api/clients", json=payload, headers=auth(client, "admin"))
        r = client.post("/api/clients", json=payload, headers=auth(client, "admin"))
        assert r.status_code == 409

    def test_invalid_role_is_422(self, client):
        r = client.post(
            "/api/clients",
            json={"name": "badrole", "role": "superuser"},
            headers=auth(client, "admin"),
        )
        assert r.status_code == 422

    def test_revoked_key_stops_working(self, client):
        created = client.post(
            "/api/clients",
            json={"name": "temp", "role": "operator"},
            headers=auth(client, "admin"),
        ).json()
        key = created["api_key"]
        client_id = created["client"]["id"]

        assert client.get("/api/whoami", headers={"X-API-Key": key}).status_code == 200
        revoke = client.post(f"/api/clients/{client_id}/revoke", headers=auth(client, "admin"))
        assert revoke.status_code == 200
        assert revoke.json()["active"] is False
        assert client.get("/api/whoami", headers={"X-API-Key": key}).status_code == 401

    def test_client_listing_never_exposes_hashes(self, client):
        r = client.get("/api/clients", headers=auth(client, "admin"))
        assert "key_hash" not in r.text


class TestAdminPanel:
    def test_admin_requires_credentials(self, client):
        assert client.get("/admin").status_code == 401

    def test_admin_rejects_wrong_password(self, client):
        r = client.get("/admin", auth=("admin", "wrong"))
        assert r.status_code == 401

    def test_admin_rejects_wrong_username(self, client):
        r = client.get("/admin", auth=("nobody", "test-admin-password"))
        assert r.status_code == 401

    def test_admin_renders_when_authenticated(self, client, admin_creds):
        client.post(
            "/api/requests",
            json={"uid": "121212121", "region": "BR"},
            headers=auth(client, "operator"),
        )
        r = client.get("/admin", auth=admin_creds)
        assert r.status_code == 200
        assert "LIKES" in r.text
        assert "GALAXY" in r.text
        assert "Panel de administracion" in r.text

    def test_admin_never_claims_confirmation_without_evidence(self, client, admin_creds):
        client.post(
            "/api/requests",
            json={"uid": "131313131", "region": "BR"},
            headers=auth(client, "operator"),
        )
        r = client.get("/admin", auth=admin_creds)
        # Dry-run mode must be stated plainly, and the panel must say that a
        # confirmed figure needs evidence.
        assert "SIMULACION" in r.text
        assert "evidencia" in r.text.lower()

    def test_admin_panel_escapes_stored_values(self, client, admin_creds):
        """A malicious UID must not become live HTML in the panel (XSS fix)."""
        client.post(
            "/api/requests",
            json={"uid": "<script>alert(1)</script>", "region": "BR"},
            headers=auth(client, "operator"),
        )
        r = client.get("/admin/solicitudes", auth=admin_creds)
        assert r.status_code == 200
        # The dangerous sequence must never reach the page unescaped. The UID is
        # also masked, so we assert on the escaped leading characters.
        assert "<script>alert(1)</script>" not in r.text
        assert "&lt;scr" in r.text
