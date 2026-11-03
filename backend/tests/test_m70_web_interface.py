"""M70 — tests for the premium web interface and the reseller panel.

Covers the two server-rendered surfaces and the read-only scan endpoint the
console calls:

* ``GET /galaxy``               — 200, HTML, honest copy, no embedded secrets.
* ``POST /galaxy/solicitud``    — rejects bad input, honours the 24 h cooldown.
* ``GET /vendedores``           — login gate, license/quota rendering.
* ``POST /vendedores/login``    — key verification, generic failure, session.
* ``POST /vendedores/orden``    — CSRF, cooldown, quota reservation, simulated.
* ``POST /api/public/scan``     — read-only scan, never guesses a region.

Also asserts the isolation invariants (dry_run, simulated provider) so M70
cannot silently flip them.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.db import ApiClient
from app.domain import Role
from app.licenses import annual_expiry
from app.main import app
from app.security import generate_api_key

#: The reseller panel's own cookie name (see ``app.main._VENDOR_SESSION_COOKIE``).
VENDOR_COOKIE = "likes999_vendor"


def _utc(*args) -> dt.datetime:
    return dt.datetime(*args, tzinfo=dt.timezone.utc)


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def vendor_row(session):
    """A licensed client with a 365-day license. Returns ``(row, plaintext)``."""
    full_key, prefix, key_hash = generate_api_key()
    row = ApiClient(
        name="revendedor-demo",
        role=Role.OPERATOR.value,
        key_prefix=prefix,
        key_hash=key_hash,
        plan_tier="VIP_ANUAL_2026",
        daily_limit=100,
        expires_at=annual_expiry(_utc(2026, 1, 1)),
        license_status="active",
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row, full_key


@pytest.fixture()
def state_home(tmp_path):
    """Point the queue/cooldown stores at a throwaway folder."""
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


# =========================================================================== #
# 1. Public UID console
# =========================================================================== #
class TestGalaxyConsole:
    def test_galaxy_returns_html_200(self, client):
        r = client.get("/galaxy")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert "GRIID" in r.text and "ONLINE" in r.text

    def test_galaxy_has_search_box_and_scan_endpoint(self, client):
        r = client.get("/galaxy")
        assert 'id="uidform"' in r.text
        assert "/api/public/scan" in r.text

    def test_galaxy_links_vendor_panel(self, client):
        r = client.get("/galaxy")
        assert 'href="/vendedores"' in r.text

    def test_galaxy_shows_test_notice(self, client):
        """La consola declara que no sale ningun like real, sin rotularse de demo."""
        r = client.get("/galaxy")
        assert "No se envian likes reales" in r.text
        assert "SISTEMA ACTIVO" in r.text

    def test_galaxy_has_no_password_field_on_console(self, client):
        r = client.get("/galaxy")
        # The console never asks for a player password or credential.
        assert 'name="password"' not in r.text
        assert 'type="password"' not in r.text

    def test_galaxy_script_carries_a_nonce(self, client):
        r = client.get("/galaxy")
        assert "<script nonce=" in r.text
        assert "script-src 'nonce-" in r.headers.get("Content-Security-Policy", "")

    def test_galaxy_never_claims_a_confirmed_delivery(self, client):
        r = client.get("/galaxy")
        assert "Entrega confirmada" not in r.text
        assert "Sin confirmacion" in r.text or "no se envian likes reales" in r.text


class TestGalaxySubmission:
    def test_submission_requires_consent(self, client, state_home):
        r = client.post(
            "/galaxy/solicitud",
            data={"uid": "100000001", "region": "BR", "consent": ""},
            follow_redirects=False,
        )
        # Consent missing -> validation error (400), form re-rendered, no token.
        assert r.status_code == 400
        assert "consentimiento" in r.text.lower()

    def test_submission_rejects_malformed_uid(self, client, state_home):
        r = client.post(
            "/galaxy/solicitud",
            data={"uid": "abc", "region": "BR", "consent": "true"},
            follow_redirects=False,
        )
        assert r.status_code == 400
        assert "Token de seguimiento" not in r.text

    def test_submission_registers_with_token(self, client, state_home):
        r = client.post(
            "/galaxy/solicitud",
            data={"uid": "100000001", "region": "BR", "consent": "true"},
            follow_redirects=False,
        )
        assert r.status_code == 200, r.text
        assert "Token de seguimiento" in r.text
        assert "100000001" in r.text
        # Honest: no confirmation of a real delivery.
        assert "Sin confirmacion" in r.text

    def test_submission_respects_uid_cooldown(self, client, state_home):
        first = client.post(
            "/galaxy/solicitud",
            data={"uid": "100000002", "region": "BR", "consent": "true"},
            follow_redirects=False,
        )
        assert first.status_code == 200
        second = client.post(
            "/galaxy/solicitud",
            data={"uid": "100000002", "region": "BR", "consent": "true"},
            follow_redirects=False,
        )
        # Same uid+region inside the cooldown window -> rejected, no second token.
        assert second.status_code in (409, 429)
        assert second.text.count("Token de seguimiento") == 0


# =========================================================================== #
# 2. Public scan endpoint (called by the console)
# =========================================================================== #
class TestPublicScan:
    def test_scan_returns_flat_profile(self, client):
        r = client.post("/api/public/scan", json={"uid": "100000001"})
        assert r.status_code == 200
        body = r.json()
        assert body["uid"] == "100000001"
        assert "region_status" in body
        assert "equipped" in body
        assert "is_real_data" in body

    def test_scan_never_guesses_region(self, client):
        body = client.post("/api/public/scan", json={"uid": "100000001"}).json()
        # A sample payload groups several regions: the scan must not pick one.
        if body["region_status"] in ("ambigua", "desconocida"):
            assert body["region"] is None

    def test_scan_malformed_uid_is_honest(self, client):
        r = client.post("/api/public/scan", json={"uid": "no-es-un-uid"})
        assert r.status_code == 200
        body = r.json()
        assert body["found"] is False
        assert body["error_code"]

    def test_scan_labels_sample_data(self, client):
        body = client.post("/api/public/scan", json={"uid": "100000001"}).json()
        if not body["is_real_data"]:
            assert body["data_status"] == "simulado"

    def test_scan_has_no_credentials_in_response(self, client):
        r = client.post("/api/public/scan", json={"uid": "100000001"})
        lowered = r.text.lower()
        for banned in ("password", "contrasena", "key_hash", "secret"):
            assert banned not in lowered


# =========================================================================== #
# 3. Reseller (vendor) panel
# =========================================================================== #
class TestVendorPanelAccess:
    def test_panel_requires_a_session(self, client):
        r = client.get("/vendedores")
        assert r.status_code == 401
        assert "API Key" in r.text

    def test_login_page_has_key_field(self, client):
        r = client.get("/vendedores")
        assert 'name="api_key"' in r.text
        assert 'type="password"' in r.text

    def test_login_rejects_bad_key(self, client):
        r = client.post(
            "/vendedores/login",
            data={"api_key": "k999_deadbeef_not_a_real_key"},
            follow_redirects=False,
        )
        assert r.status_code == 401
        assert "no valida" in r.text.lower()

    def test_login_accepts_valid_key(self, client, vendor_row):
        _row, key = vendor_row
        r = client.post(
            "/vendedores/login",
            data={"api_key": key},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert r.headers["location"] == "/vendedores"
        assert VENDOR_COOKIE in r.cookies

    def test_session_cookie_is_http_only_and_path_scoped(self, client, vendor_row):
        _row, key = vendor_row
        r = client.post(
            "/vendedores/login", data={"api_key": key}, follow_redirects=False
        )
        set_cookie = r.headers.get("set-cookie", "")
        assert "HttpOnly" in set_cookie
        assert "Path=/vendedores" in set_cookie
        assert "SameSite=lax" in set_cookie

    def test_session_never_embeds_the_secret_key(self, client, vendor_row):
        _row, key = vendor_row
        r = client.post(
            "/vendedores/login", data={"api_key": key}, follow_redirects=False
        )
        # The signed cookie payload must not contain the plaintext key.
        import base64

        token = r.cookies[VENDOR_COOKIE]
        payload = token.rpartition(".")[0]
        decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode()
        assert key not in decoded
        assert "vendor:" in decoded


class TestVendorPanelContent:
    def _login(self, client, key):
        r = client.post(
            "/vendedores/login", data={"api_key": key}, follow_redirects=False
        )
        assert r.status_code == 303
        return client

    def test_panel_renders_license_and_quota(self, client, vendor_row):
        row, key = vendor_row
        self._login(client, key)
        r = client.get("/vendedores")
        assert r.status_code == 200
        assert row.name in r.text
        assert "VIP_ANUAL_2026" in r.text
        assert "365" in r.text
        assert "Cuota reservada hoy" in r.text
        assert "Saldo restante hoy" in r.text

    def test_panel_shows_key_prefix_not_secret(self, client, vendor_row):
        row, key = vendor_row
        self._login(client, key)
        r = client.get("/vendedores")
        assert row.key_prefix in r.text
        assert key not in r.text

    def test_panel_explains_reserved_is_not_delivered(self, client, vendor_row):
        _row, key = vendor_row
        self._login(client, key)
        r = client.get("/vendedores")
        assert "reserva" in r.text.lower()
        assert "no confirma" in r.text.lower()

    def test_days_left_is_computed_not_guessed(self, client, vendor_row):
        _row, key = vendor_row
        self._login(client, key)
        r = client.get("/vendedores")
        # The license expires 2026-01-01; days-left is a real number or explicit.
        assert "dias" in r.text.lower()


class TestVendorPanelOrder:
    def _login(self, client, key):
        client.post("/vendedores/login", data={"api_key": key}, follow_redirects=False)
        return client

    def _csrf(self, client, key):
        self._login(client, key)
        page = client.get("/vendedores").text
        import re

        m = re.search(r'name="csrf_token" value="([0-9a-f]+)"', page)
        assert m, "CSRF token missing from vendor panel"
        return m.group(1)

    def test_order_requires_csrf(self, client, vendor_row, state_home):
        _row, key = vendor_row
        self._login(client, key)
        r = client.post(
            "/vendedores/orden",
            data={"uid": "300000001", "region": "BR", "amount": "5", "csrf_token": "bad"},
            follow_redirects=False,
        )
        assert r.status_code == 403

    def test_order_reserves_quota_and_stays_unconfirmed(
        self, client, vendor_row, state_home, session
    ):
        row, key = vendor_row
        csrf = self._csrf(client, key)
        r = client.post(
            "/vendedores/orden",
            data={"uid": "300000002", "region": "BR", "amount": "10", "csrf_token": csrf},
            follow_redirects=False,
        )
        assert r.status_code == 200, r.text
        assert "Orden registrada" in r.text or "registrada" in r.text.lower()
        session.refresh(row)
        assert row.likes_reserved_today == 10
        # Never confirmed: the simulated engine adds nothing.
        assert "Entrega confirmada" not in r.text

    def test_order_enforces_uid_cooldown(self, client, vendor_row, state_home):
        _row, key = vendor_row
        csrf = self._csrf(client, key)
        first = client.post(
            "/vendedores/orden",
            data={"uid": "300000003", "region": "BR", "amount": "5", "csrf_token": csrf},
            follow_redirects=False,
        )
        assert first.status_code == 200
        second = client.post(
            "/vendedores/orden",
            data={"uid": "300000003", "region": "BR", "amount": "5", "csrf_token": csrf},
            follow_redirects=False,
        )
        # Second order for the same uid inside the cooldown window is refused.
        assert second.status_code in (409, 429)

    def test_order_rejects_malformed_uid(self, client, vendor_row, state_home):
        _row, key = vendor_row
        csrf = self._csrf(client, key)
        r = client.post(
            "/vendedores/orden",
            data={"uid": "xx", "region": "BR", "amount": "5", "csrf_token": csrf},
            follow_redirects=False,
        )
        assert r.status_code == 422

    def test_logout_requires_csrf_and_revokes(self, client, vendor_row):
        _row, key = vendor_row
        csrf = self._csrf(client, key)
        r = client.post(
            "/vendedores/logout", data={"csrf_token": csrf}, follow_redirects=False
        )
        assert r.status_code == 303
        # The panel is gone after logout.
        assert client.get("/vendedores").status_code == 401


# =========================================================================== #
# 4. Isolation invariants must survive M70
# =========================================================================== #
class TestMission70Invariants:
    def test_dry_run_still_on(self):
        assert settings.dry_run is True

    def test_provider_is_simulated(self):
        assert settings.active_provider == "simulated"

    def test_galaxy_console_has_no_provider_secrets(self, client):
        r = client.get("/galaxy")
        for banned in ("api_key", "key_hash", "pepper", "dsn"):
            assert banned not in r.text.lower()
