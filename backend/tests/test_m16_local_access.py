"""Mission 16 regression tests: local-access hardening for the web trial.

The web trial opens the *public portal* to the operator's phone on the same
Wi-Fi. That bind must not also expose the admin panel, the data API or the
docs. ``LIKES999_TEST_MODE`` enforces this: only loopback clients may reach
those prefixes; the public pages stay reachable from any device.

The tests drive the real HTTP stack with a controlled client address, so the
"remote device" and "same machine" cases are both exercised for real. No mocks.

Only synthetic UIDs, IPs and tokens are used.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app import providers as providers_module
from app.config import settings

#: A private-LAN address, i.e. what a phone on the same Wi-Fi looks like.
REMOTE = ("192.168.1.50", 40000)
#: The machine itself.
LOCAL = ("127.0.0.1", 40000)


def _client(addr, set_setting, *, test_mode: bool):
    set_setting("test_mode", test_mode)
    providers_module.reset_registry_for_tests()
    return TestClient(main.app, client=addr)


@pytest.fixture()
def remote_phone(temp_db, set_setting):
    with _client(REMOTE, set_setting, test_mode=True) as c:
        yield c


@pytest.fixture()
def same_machine(temp_db, set_setting):
    with _client(LOCAL, set_setting, test_mode=True) as c:
        yield c


class TestTestModeBlocksRemotePrivilegedAccess:
    def test_remote_phone_cannot_reach_admin(self, remote_phone):
        for path in ("/admin", "/admin/login", "/admin/participantes", "/admin/solicitudes"):
            assert remote_phone.get(path).status_code == 403, path

    def test_remote_phone_cannot_reach_api(self, remote_phone):
        assert remote_phone.get("/api/requests").status_code == 403
        assert remote_phone.get("/api/metrics").status_code == 403

    def test_remote_phone_cannot_reach_docs(self, remote_phone):
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert remote_phone.get(path).status_code == 403, path

    def test_remote_phone_can_reach_public_pages(self, remote_phone):
        # The whole point of the LAN bind: the phone exercises the public flow.
        # ``/`` ya no es una pagina HTML del backend: redirige a la app de
        # ``/v2``, que solo existe si el frontend esta compilado. La superficie
        # HTML historica se comprueba en ``/galaxy``.
        for path in ("/galaxy", "/portal", "/privacidad", "/portal/consulta", "/health"):
            assert remote_phone.get(path).status_code == 200, path

    def test_remote_phone_can_use_the_public_flow(self, remote_phone):
        r = remote_phone.post(
            "/portal/solicitud",
            data={"uid": "910000001", "region": "BR", "consent": "true"},
        )
        assert r.status_code == 200
        assert "token" in r.text


class TestTestModeAllowsLoopbackPrivilegedAccess:
    def test_same_machine_reaches_admin_login(self, same_machine):
        assert same_machine.get("/admin/login").status_code == 200

    def test_same_machine_reaches_api(self, same_machine):
        # 401 (no credentials), not 403: the middleware let it through.
        assert same_machine.get("/api/requests").status_code == 401


class TestTestModeOffKeepsDefaultBehaviour:
    def test_without_test_mode_remote_reaches_admin_login(self, temp_db, set_setting):
        # The restriction is opt-in: normal deployments are unchanged.
        with _client(REMOTE, set_setting, test_mode=False) as c:
            assert c.get("/admin/login").status_code == 200
            assert c.get("/api/requests").status_code == 401


class TestTestModeIsRefusedInProduction:
    def test_production_rejects_test_mode(self, set_setting):
        set_setting("test_mode", True)
        set_setting("environment", "production")
        set_setting("api_key_pepper", "x" * 16)
        set_setting("admin_password", "a-real-password")
        set_setting("session_secret", "y" * 40)
        set_setting("session_cookie_secure", True)
        problems = settings.validate_for_environment()
        assert any("TEST_MODE" in p for p in problems)
