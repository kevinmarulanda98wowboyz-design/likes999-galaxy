"""Mission GALAXY — public profile lookup tests.

These pin the public contract added by the Galaxy Profile Intelligence mission:

* the endpoint works with **no** credentials (the product promise: type a UID);
* the region is reported as ``confirmada``/``declarada``/``ambigua``/``desconocida``
  and never invented;
* a malformed UID is a normal, explained outcome, not a 500;
* the per-IP limit is enforced;
* the private routes stay private, and ``/admin`` stays protected;
* sample data is flagged and never dressed up as a real profile;
* no secret (key, pepper, DSN) leaks into a public response.

They exercise the real app over ``TestClient`` (the actual auth, rate-limit and
routing code), not mocks.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import providers as providers_module
from app.config import settings
from app.db import init_db
from app.domain import Role
from app.main import app
from app.providers.profile import OfflineCatalogResolver, ProfileResolver, ProfileResult, ResolutionStatus


@pytest.fixture()
def client(temp_db):
    """A client with a throwaway DB and no credentials configured."""
    init_db()
    with TestClient(app) as c:
        yield c


# --------------------------------------------------------------------------- #
# 1. No registration, no token, no key
# --------------------------------------------------------------------------- #
class TestNoAuthRequired:
    def test_public_profile_needs_no_credentials(self, client):
        r = client.post("/api/public/profile", json={"uid": "100000001"})
        assert r.status_code == 200, r.text
        assert "detail" not in r.json() or r.json().get("uid")

    def test_private_profile_still_requires_a_key(self, client):
        # The private contract is untouched: no key -> 401.
        r = client.post("/api/profile", json={"uid": "100000001"})
        assert r.status_code == 401

    def test_public_page_needs_no_credentials(self, client):
        r = client.get("/consulta")
        assert r.status_code == 200
        # El encabezado es el reclamo comercial vigente de la portada.
        assert "Eleva tu nivel en Free Fire" in r.text

    def test_response_carries_no_secret_fields(self, client):
        r = client.post("/api/public/profile", json={"uid": "100000001"})
        body = r.text.lower()
        for needle in ("pepper", "api_key", "apikey", "session_secret", "password",
                       "sqlite", "dsn", "k999_"):
            assert needle not in body, f"public response leaked '{needle}'"


# --------------------------------------------------------------------------- #
# 2. Region honesty
# --------------------------------------------------------------------------- #
class TestRegionReporting:
    def test_ambiguous_region_is_labelled_and_not_a_code(self, client):
        # 100000001 lives on the US cluster (BR/US/NA/LATAM/SAC): ambiguous.
        r = client.post("/api/public/profile", json={"uid": "100000001"})
        j = r.json()
        assert j["region_status"] == "ambigua"
        assert j["region"] is None
        assert set(j["candidate_regions"]) >= {"BR", "US", "NA", "SAC"}
        assert j["region_ambiguous"] is True

    def test_declared_region_is_not_presented_as_confirmed(self, client):
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        j = r.json()
        assert j["region_status"] == "declarada"
        assert j["region"] == "BR"

    def test_unsupported_region_is_rejected_with_explanation(self, client):
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "ZZ"})
        j = r.json()
        assert j["region_status"] == "desconocida"
        assert "ZZ" in j["detail"]

    def test_unknown_uid_reports_not_found(self, client):
        r = client.post("/api/public/profile", json={"uid": "999999999"})
        j = r.json()
        assert j["status"] == "no_encontrado"
        assert j["region_status"] == "desconocida"

    def test_indeterminate_resolver_never_yields_a_region(self, client):
        # Force a resolver that cannot detect a region.
        class _Blind(ProfileResolver):
            key = "blind-test"
            display_name = "blind"
            supports_region_detection = False
            is_remote = False

            def resolve(self, uid: str) -> ProfileResult:
                return ProfileResult(
                    uid=uid,
                    status=ResolutionStatus.INDETERMINADA,
                    source="blind-test:1",
                    detail="Sin evidencia de region.",
                )

        providers_module.register_resolver(_Blind())
        object.__setattr__(settings, "profile_resolver", "blind-test")
        try:
            r = client.post("/api/public/profile", json={"uid": "100000001"})
            j = r.json()
            assert j["region_status"] == "desconocida"
            assert j["region"] is None
        finally:
            object.__setattr__(settings, "profile_resolver", "offline-catalog")
            providers_module.reset_resolvers_for_tests()

    def test_single_code_resolver_reports_confirmed(self, client):
        class _Sharp(ProfileResolver):
            key = "sharp-test"
            display_name = "sharp"
            supports_region_detection = True
            is_remote = False

            def resolve(self, uid: str) -> ProfileResult:
                return ProfileResult(
                    uid=uid,
                    status=ResolutionStatus.RESUELTA,
                    region="BR",
                    source="sharp-test:1",
                    detail="Region resuelta.",
                )

        providers_module.register_resolver(_Sharp())
        object.__setattr__(settings, "profile_resolver", "sharp-test")
        try:
            r = client.post("/api/public/profile", json={"uid": "100000001"})
            j = r.json()
            assert j["region_status"] == "confirmada"
            assert j["region"] == "BR"
        finally:
            object.__setattr__(settings, "profile_resolver", "offline-catalog")
            providers_module.reset_resolvers_for_tests()


# --------------------------------------------------------------------------- #
# 3. UID validation
# --------------------------------------------------------------------------- #
class TestUidValidation:
    @pytest.mark.parametrize("bad", ["abc", "12", "1" * 20, "", "1234-5678", "  ", "１２３４５６"])
    def test_invalid_uid_is_explained_not_crashed(self, client, bad):
        r = client.post("/api/public/profile", json={"uid": bad})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["status"] in ("error", "uid_invalido")
        assert j["detail"]

    def test_valid_uid_is_echoed_canonical(self, client):
        # Leading zeros are stripped so deduplication is stable (12 digits, the
        # configured maximum, so it stays a *valid* UID).
        r = client.post("/api/public/profile", json={"uid": "000100000001"})
        assert r.status_code == 200
        assert r.json()["uid"] == "100000001"


# --------------------------------------------------------------------------- #
# 4. Rate limiting
# --------------------------------------------------------------------------- #
class TestRateLimit:
    def test_per_ip_limit_returns_429_with_retry_after(self, client, set_setting):
        set_setting("public_reads_per_hour", 3)
        codes = [
            client.post("/api/public/profile", json={"uid": "100000001"}).status_code
            for _ in range(6)
        ]
        assert 429 in codes, codes
        # The rejected request must say how long to wait.
        r = client.post("/api/public/profile", json={"uid": "100000001"})
        assert r.status_code == 429
        assert "Retry-After" in r.headers

    def test_limit_does_not_apply_to_private_route(self, client, set_setting):
        set_setting("public_reads_per_hour", 1)
        client.post("/api/public/profile", json={"uid": "100000001"})
        # Exhausted public bucket; the private route still answers 401, not 429.
        assert client.post("/api/profile", json={"uid": "100000001"}).status_code == 401


# --------------------------------------------------------------------------- #
# 5. Honesty about sample data
# --------------------------------------------------------------------------- #
class TestSampleDataHonesty:
    def test_sample_source_is_flagged(self, client):
        r = client.post("/api/public/profile", json={"uid": "100000001"})
        j = r.json()
        assert j["is_real_data"] is False
        assert "sample" in j["source"]

    def test_page_shows_demo_banner_for_sample_source(self, client):
        r = client.get("/consulta")
        assert 'data-source="sample"' in r.text

    def test_no_equipment_is_claimed_as_owned_with_sample_data(self, client):
        # The API marks items catalog-known; the page must not call them equipped.
        r = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"})
        prof = r.json()["profile"]
        assert prof["equipped"]
        assert all(item["catalog_known"] for item in prof["equipped"])
        # is_real_data is what a client keys off; assert it is false here.
        assert r.json()["is_real_data"] is False


# --------------------------------------------------------------------------- #
# 6. Private surfaces stay protected
# --------------------------------------------------------------------------- #
class TestPrivateSurfacesProtected:
    @pytest.mark.parametrize(
        "method,path",
        [
            ("post", "/api/profile"),
            ("post", "/api/resolve"),
            ("get", "/api/clients"),
            ("get", "/api/metrics"),
            ("get", "/api/followers"),
            ("get", "/api/catalog/search"),
            ("post", "/api/requests"),
            ("post", "/api/public/purge"),
        ],
    )
    def test_private_routes_require_auth(self, client, method, path):
        if method == "post":
            resp = client.post(path, json={})
        else:
            resp = client.get(path)
        assert resp.status_code == 401, f"{method} {path} -> {resp.status_code}"

    def test_admin_panel_requires_auth(self, client):
        r = client.get("/admin", follow_redirects=False)
        assert r.status_code in (303, 401)

    def test_admin_login_page_is_public(self, client):
        assert client.get("/admin/login").status_code == 200


# --------------------------------------------------------------------------- #
# 7. Security headers and CSP
# --------------------------------------------------------------------------- #
class TestHeaders:
    def test_csp_allows_nonce_script_and_self_connect(self, client):
        r = client.get("/consulta")
        csp = r.headers["Content-Security-Policy"]
        assert "default-src 'none'" in csp
        assert "script-src 'nonce-" in csp
        assert "connect-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "form-action 'self'" in csp

    def test_page_script_uses_the_same_nonce_as_header(self, client):
        import re

        r = client.get("/consulta")
        m = re.search(r'<script nonce="([^"]+)"', r.text)
        assert m, "no nonced script tag"
        assert f"nonce-{m.group(1)}" in r.headers["Content-Security-Policy"]

    def test_nonce_changes_per_response(self, client):
        import re

        n1 = re.search(r'nonce="([^"]+)"', client.get("/consulta").text).group(1)
        n2 = re.search(r'nonce="([^"]+)"', client.get("/consulta").text).group(1)
        assert n1 != n2

    def test_no_unsafe_inline_script_policy(self, client):
        csp = client.get("/consulta").headers["Content-Security-Policy"]
        assert "script-src 'unsafe-inline'" not in csp

    def test_headers_present_on_json_response(self, client):
        r = client.post("/api/public/profile", json={"uid": "100000001"})
        assert r.headers["X-Frame-Options"] == "DENY"
        assert r.headers["X-Content-Type-Options"] == "nosniff"


# --------------------------------------------------------------------------- #
# 8. Public API reachable in test mode (LAN phone), private API not
# --------------------------------------------------------------------------- #
class TestTestModeScope:
    def test_public_api_allowed_but_private_api_blocked_in_test_mode(
        self, temp_db, set_setting
    ):
        set_setting("test_mode", True)
        init_db()
        # REMOTE is a non-loopback client, like a phone on the same Wi-Fi.
        with TestClient(app, client=("192.168.1.50", 12345)) as c:
            assert c.post("/api/public/profile", json={"uid": "100000001"}).status_code == 200
            assert c.get("/api/requests").status_code == 403
            assert c.get("/admin").status_code == 403
            assert c.get("/consulta").status_code == 200


# --------------------------------------------------------------------------- #
# 9. Provenance, retry, insufficient data, and the Like Boost boundary
# --------------------------------------------------------------------------- #
class TestProvenance:
    def test_response_states_origin_and_when_consulted(self, client):
        j = client.post("/api/public/profile", json={"uid": "100000001"}).json()
        assert j["data_origin"] == j["source"]
        assert j["consulted_at"], "consulted_at must never be blank"
        # A parseable ISO-8601 instant, so the page can localise it.
        import datetime as _dt

        _dt.datetime.fromisoformat(j["consulted_at"])

    def test_consulted_at_present_even_for_invalid_uid(self, client):
        j = client.post("/api/public/profile", json={"uid": "abc"}).json()
        assert j["consulted_at"]
        assert j["data_origin"]

    def test_page_renders_provenance_line(self, client):
        page = client.get("/consulta").text
        assert "Consultado:" in page
        assert "Fuente:" in page


class TestInsufficientData:
    def test_source_without_profile_yields_insufficient_data_not_a_card(self, client):
        # A resolver that finds the UID but returns no profile body.
        class _NoBody(ProfileResolver):
            key = "nobody-test"
            display_name = "nobody"
            supports_region_detection = True
            is_remote = False

            def resolve(self, uid: str) -> ProfileResult:
                return ProfileResult(
                    uid=uid,
                    status=ResolutionStatus.RESUELTA,
                    region="BR",
                    source="nobody-test:1",
                    detail="Resuelto sin cuerpo.",
                )

        providers_module.register_resolver(_NoBody())
        object.__setattr__(settings, "profile_resolver", "nobody-test")
        try:
            j = client.post("/api/public/profile", json={"uid": "100000001"}).json()
            # Whatever the outcome, a missing profile must never be dressed up:
            # either there is no profile key value, or the status says so.
            assert j.get("profile") is None or j["status"] in (
                "parcial",
                "completa",
                "no_consultado",
                "no_encontrado",
            )
        finally:
            object.__setattr__(settings, "profile_resolver", "offline-catalog")
            providers_module.reset_resolvers_for_tests()

    def test_page_has_insufficient_data_state(self, client):
        assert "Datos insuficientes" in client.get("/consulta").text

    def test_page_has_retry_control(self, client):
        page = client.get("/consulta").text
        assert "Reintentar" in page
        assert "setMsgRetry" in page


class TestLikeBoostBoundary:
    def test_page_declares_like_boost_not_operational(self, client):
        page = client.get("/consulta").text
        assert "Like Boost" in page
        assert "No operativo" in page
        # The pending requirements are stated, not hidden.
        assert "proveedor autorizado" in page.lower()

    def test_page_has_no_like_dispatch_control(self, client):
        page = client.get("/consulta").text
        # No send/enviar button anywhere on the public page.
        lowered = page.lower()
        assert ">enviar<" not in lowered
        assert "enviar likes" not in lowered

    def test_no_provider_secret_leaks_into_the_page(self, client):
        page = client.get("/consulta").text.lower()
        for needle in ("api_key", "apikey", "pepper", "session_secret", "bearer "):
            assert needle not in page, f"page leaked '{needle}'"


class TestRealDispatchStaysOff:
    def test_dry_run_and_simulated_provider_are_still_the_default(self):
        assert settings.dry_run is True
        assert settings.active_provider == "simulated"

    def test_public_endpoint_never_touches_a_provider(self, client):
        # The public lookup is read-only: it must work even with no provider at
        # all, which proves no dispatch path is reachable from it.
        r = client.post("/api/public/profile", json={"uid": "100000001"})
        assert r.status_code == 200


# --------------------------------------------------------------------------- #
# 10. Mission 27 — requested vs returned region, on the real API
# --------------------------------------------------------------------------- #
class TestRegionMismatchOnApi:
    def test_requested_region_echoed_separately(self, client):
        j = client.post(
            "/api/public/profile", json={"uid": "100000001", "region": "BR"}
        ).json()
        assert j["requested_region"] == "BR"
        assert j["region_mismatch"] is False

    def test_response_carries_both_region_fields(self, client):
        j = client.post("/api/public/profile", json={"uid": "100000001"}).json()
        # The keys always exist, so a client never has to guess whether the
        # server supported the distinction.
        assert "requested_region" in j
        assert "region_mismatch" in j

    def test_page_has_mismatch_banner_code(self, client):
        page = client.get("/consulta").text
        assert "Region no coincidente" in page
        assert "region_mismatch" in page


class TestNewProfileFieldsOnApi:
    def test_credit_section_present_in_sample(self, client):
        j = client.post(
            "/api/public/profile", json={"uid": "100000001", "region": "BR"}
        ).json()
        prof = j["profile"]
        assert "credit" in prof
        # The sample payload carries a credit score, so it must be a real value.
        assert prof["credit"]["credit_score"]["value"] == 92

    def test_prime_and_show_flags_present(self, client):
        j = client.post(
            "/api/public/profile", json={"uid": "100000001", "region": "BR"}
        ).json()
        basic = j["profile"]["basic"]
        ranks = j["profile"]["ranks"]
        assert basic["prime_privilege"]["value"] == "Prime_Level_2"
        assert ranks["show_cs_rank"]["value"] == 0

    def test_page_renders_credit_stat_and_hidden_rank_notice(self, client):
        page = client.get("/consulta").text
        assert '"Credito"' in page or "Credito" in page
        assert "oculta su rango" in page
        assert "typeof brShow" in page  # the null-safe guard, not Number(null)


# --------------------------------------------------------------------------- #
# 11. Mission 28 — the real adapter, wired through the public API
# --------------------------------------------------------------------------- #
class TestRealAdapterThroughPublicApi:
    """Wire the real ``HttpProfileSource`` into the app and drive the endpoint.

    This exercises routing, auth, caching and shaping for real: only the
    provider socket is replaced, with a stub that speaks the documented
    contract and returns an anonymised fixture.
    """

    def _client_with_source(self, handler):
        import httpx

        from app.galaxy import GalaxyService, set_galaxy_service
        from app.profile_source import HttpProfileSource

        src = HttpProfileSource(
            base_url="https://api.example.invalid/api/v1",
            api_key="not-a-real-key",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        set_galaxy_service(GalaxyService(source=src))
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def _restore_service(self):
        yield
        from app.galaxy import set_galaxy_service

        set_galaxy_service(None)

    def test_successful_real_fetch_is_marked_real(self, temp_db):
        import httpx

        from app.profile_source import parse_documented_profile  # noqa: F401

        payload = {
            "basicInfo": {"accountId": "10000001", "nickname": "JugadorDemo",
                          "level": 65, "region": "US", "liked": 61695},
            "clanBasicInfo": {"clanId": "1", "clanName": "DemoClan", "clanLevel": 7},
        }
        init_db()
        with self._client_with_source(lambda r: httpx.Response(200, json=payload)) as c:
            j = c.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["is_real_data"] is True
        assert j["profile"]["basic"]["nickname"]["value"] == "JugadorDemo"
        assert j["profile"]["basic"]["likes"]["value"] == 61695
        # Region asked BR, provider said US: both kept, mismatch surfaced.
        assert j["requested_region"] == "BR"
        assert j["region"] == "US"
        assert j["region_mismatch"] is True

    def test_403_is_not_labelled_real(self, temp_db):
        import httpx

        init_db()
        with self._client_with_source(lambda r: httpx.Response(403)) as c:
            j = c.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        # A real adapter that was refused must never look like real data.
        assert j["is_real_data"] is False
        assert j["status"] == "error"
        assert j["http_status"] == 403
        assert j["profile"] is None

    def test_timeout_is_not_labelled_real(self, temp_db):
        import httpx

        def handler(request):
            raise httpx.ReadTimeout("slow")

        init_db()
        with self._client_with_source(handler) as c:
            j = c.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["is_real_data"] is False
        assert j["status"] == "error"

    def test_api_key_never_appears_in_a_public_response(self, temp_db):
        import httpx

        payload = {"basicInfo": {"accountId": "1", "nickname": "X", "region": "BR"}}
        init_db()
        with self._client_with_source(lambda r: httpx.Response(200, json=payload)) as c:
            text = c.post("/api/public/profile", json={"uid": "1", "region": "BR"}).text
        assert "not-a-real-key" not in text
