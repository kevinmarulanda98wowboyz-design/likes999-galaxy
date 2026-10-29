"""Mission 40 — real profile lookup: contract, safety and separation tests.

These fill the coverage gaps the mission asked for and pin the fix added in
this mission: a provider that answers ``HTTP 200`` with an *error* body
(``{"success": false, ...}``) must be reported as an explicit error, never as
an empty "profile". Everything runs against the real app / real parser with a
mock HTTP transport, so no network call leaves the process.
"""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app import galaxy as galaxy_module
from app import db as db_module
from app.catalog import ItemCatalog
from app.db import init_db
from app.galaxy import GalaxyService, ProfileCache
from app.main import app
from app.player_profile import ProfileErrorCode, ProfileFetchStatus
from app.profile_source import HttpProfileSource, parse_documented_profile
from app.providers import dispatch_allowed


def _catalog() -> ItemCatalog:
    return ItemCatalog.from_bytes(json.dumps({"version": "t", "items": []}).encode())


def _http_service(handler) -> GalaxyService:
    src = HttpProfileSource(
        base_url="https://api.example.invalid/api/v1",
        api_key="super-secret-key-do-not-leak",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    return GalaxyService(
        catalog=_catalog(),
        source=src,
        cache=ProfileCache(ttl_seconds=300),
        max_concurrent_fetches=8,
    )


@pytest.fixture(autouse=True)
def _restore_service():
    yield
    galaxy_module.set_galaxy_service(None)


@pytest.fixture()
def client(temp_db):
    init_db()
    with TestClient(app) as c:
        yield c


# --------------------------------------------------------------------------- #
# 1. Provider error bodies served with HTTP 200 (the fix of this mission)
# --------------------------------------------------------------------------- #
class TestErrorEnvelopeWith200:
    def test_auth_error_body_with_200_is_authentication_not_a_profile(self):
        f = parse_documented_profile(
            "12345678",
            {"success": False, "error": "Authentication Required", "code": "AUTH_001"},
            source_key="remote-http:1.0.0",
            region_hint="br",
        )
        assert f.status is ProfileFetchStatus.ERROR
        assert f.error_code == ProfileErrorCode.AUTENTICACION.value

    def test_not_found_body_with_200_is_not_found(self):
        f = parse_documented_profile(
            "12345678",
            {"success": False, "error": "Player not found", "code": "NOT_FOUND"},
            source_key="remote-http:1.0.0",
            region_hint="br",
        )
        assert f.status is ProfileFetchStatus.ERROR
        assert f.error_code == ProfileErrorCode.NO_ENCONTRADO.value

    def test_rate_limit_body_with_200_is_limit(self):
        f = parse_documented_profile(
            "12345678",
            {"success": False, "message": "rate limit reached", "code": "RATE_429"},
            source_key="remote-http:1.0.0",
            region_hint="br",
        )
        assert f.error_code == ProfileErrorCode.LIMITE_ALCANZADO.value

    def test_unknown_error_body_is_fuente_error_not_a_profile(self):
        f = parse_documented_profile(
            "12345678",
            {"success": False, "error": "something exploded"},
            source_key="remote-http:1.0.0",
            region_hint="br",
        )
        assert f.status is ProfileFetchStatus.ERROR
        assert f.error_code == ProfileErrorCode.FUENTE_ERROR.value

    def test_a_real_profile_body_is_still_parsed(self):
        f = parse_documented_profile(
            "12345678",
            {"basicInfo": {"accountId": "1", "nickname": "Real", "liked": 55, "region": "BR"}},
            source_key="remote-http:1.0.0",
            region_hint="br",
        )
        assert f.status is ProfileFetchStatus.PARCIAL
        assert f.profile.nickname.value == "Real"
        assert f.profile.likes.value == 55

    def test_end_to_end_200_error_body_is_an_error_not_an_empty_profile(self, client):
        def handler(request):
            return httpx.Response(
                200,
                json={"success": False, "error": "Authentication Required", "code": "AUTH_001"},
            )

        galaxy_module.set_galaxy_service(_http_service(handler))
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        j = r.json()
        assert j["status"] == "error"
        assert j["error_code"] == "autenticacion"
        assert j.get("profile") in (None, {})


# --------------------------------------------------------------------------- #
# 2. UID and region validation (valid and invalid)
# --------------------------------------------------------------------------- #
class TestValidation:
    @pytest.mark.parametrize("bad", ["", "abc", "12 34", "１２３", "<script>", "0x1f"])
    def test_invalid_uid_is_explained_not_crashed(self, client, bad):
        r = client.post("/api/public/profile", json={"uid": bad})
        assert r.status_code == 200, r.text
        assert r.json()["status"] in ("error", "no_consultado")

    def test_valid_uid_is_echoed(self, client):
        r = client.post("/api/public/profile", json={"uid": "100000001"})
        assert r.json()["uid"] == "100000001"

    def test_invalid_region_is_explained(self, client):
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "ZZ"})
        assert r.json()["region_status"] == "desconocida"


# --------------------------------------------------------------------------- #
# 3. Documented success schema, not-found, auth, limit
# --------------------------------------------------------------------------- #
class TestDocumentedOutcomes:
    def test_documented_success_schema(self, client):
        def handler(request):
            return httpx.Response(
                200,
                json={
                    "basicInfo": {
                        "accountId": "100000001",
                        "nickname": "Jugador",
                        "level": 70,
                        "region": "BR",
                        "liked": 1234,
                    }
                },
            )

        galaxy_module.set_galaxy_service(_http_service(handler))
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        j = r.json()
        assert j["status"] in ("completa", "parcial")
        assert j["profile"]["basic"]["nickname"]["value"] == "Jugador"
        assert j["profile"]["basic"]["likes"]["value"] == 1234

    @pytest.mark.parametrize(
        "status,expected",
        [(404, "no_encontrado"), (401, "autenticacion"), (403, "autenticacion"), (429, "limite_alcanzado")],
    )
    def test_error_statuses_map_to_distinct_codes(self, client, status, expected):
        def handler(request):
            return httpx.Response(status, json={"error": "x"})

        galaxy_module.set_galaxy_service(_http_service(handler))
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        assert r.json()["error_code"] == expected


# --------------------------------------------------------------------------- #
# 4. Transport failures: timeout, disconnect, unexpected HTTP, malformed JSON
# --------------------------------------------------------------------------- #
class TestTransportFailures:
    def test_timeout_is_error(self, client):
        def handler(request):
            raise httpx.TimeoutException("boom")

        galaxy_module.set_galaxy_service(_http_service(handler))
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        assert r.json()["error_code"] == "timeout"

    def test_disconnect_is_temporal(self, client):
        def handler(request):
            raise httpx.ConnectError("down")

        galaxy_module.set_galaxy_service(_http_service(handler))
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        assert r.json()["error_code"] == "error_temporal"

    def test_unexpected_http_is_error(self, client):
        def handler(request):
            return httpx.Response(418, text="teapot")

        galaxy_module.set_galaxy_service(_http_service(handler))
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        assert r.json()["status"] == "error"

    def test_malformed_json_is_error(self, client):
        def handler(request):
            return httpx.Response(200, text="<html>not json</html>")

        galaxy_module.set_galaxy_service(_http_service(handler))
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        assert r.json()["error_code"] == "respuesta_malformada"


# --------------------------------------------------------------------------- #
# 5. No key leakage into logs
# --------------------------------------------------------------------------- #
class TestNoSecretInLogs:
    def test_api_key_never_reaches_the_logs(self, client, caplog):
        def handler(request):
            return httpx.Response(500, json={"error": "server"})

        galaxy_module.set_galaxy_service(_http_service(handler))
        with caplog.at_level(logging.DEBUG):
            r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        assert r.status_code == 200
        assert "super-secret-key-do-not-leak" not in caplog.text

    def test_api_key_never_reaches_the_response(self, client):
        def handler(request):
            return httpx.Response(500, json={"error": "server"})

        galaxy_module.set_galaxy_service(_http_service(handler))
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        assert "super-secret-key-do-not-leak" not in r.text


# --------------------------------------------------------------------------- #
# 6. Profile lookup and like dispatch are separate; dispatch stays gated
# --------------------------------------------------------------------------- #
class TestSeparationFromDispatch:
    def test_profile_lookup_creates_no_like_request(self, client):
        from app.db import LikeRequest

        def handler(request):
            return httpx.Response(200, json={"basicInfo": {"accountId": "1", "nickname": "N"}})

        galaxy_module.set_galaxy_service(_http_service(handler))
        session = db_module.SessionLocal()
        try:
            before = session.query(LikeRequest).count()
        finally:
            session.close()
        client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        session = db_module.SessionLocal()
        try:
            after = session.query(LikeRequest).count()
        finally:
            session.close()
        # A profile lookup must not add a single like request.
        assert after == before

    def test_profile_source_exposes_no_dispatch_verb(self):
        src = HttpProfileSource(base_url="https://x.invalid", api_key="k")
        assert not hasattr(src, "request_likes")
        assert not hasattr(src, "dispatch")


# --------------------------------------------------------------------------- #
# 7. Invariants: dry-run and simulated provider stay active
# --------------------------------------------------------------------------- #
class TestInvariants:
    def test_dry_run_and_simulated_are_active(self):
        from app.config import settings

        assert settings.dry_run is True
        assert settings.active_provider == "simulated"

    def test_real_dispatch_stays_refused(self):
        from app.providers import TemplateLikeProvider, dispatch_allowed

        # The template is a real-side-effect adapter that is not authorized.
        allowed, reason = dispatch_allowed(TemplateLikeProvider())
        assert allowed is False
        assert reason
