"""Mission 20 regression tests: administrative backend audit.

Each test pins one finding from ``docs/MISSION20_ADMIN_AUDIT.md`` so a later
change cannot silently reopen it. They are behavioural: the real ASGI app is
driven through the real HTTP stack, the real cookie login and the real CSRF
path. Nothing mocks the control under test.

Findings covered:

* F-M20-1  every response must carry hardening headers (the backend, unlike the
           standalone portal runner hardened in M19, sent none);
* F-M20-2  logout must revoke the session token server-side, not only delete the
           cookie, so a captured cookie cannot be replayed;
* F-M20-3  the administrative JSON reads that expose participant/request data
           must be rate-limited like ``/api/followers``, closing enumeration.

The write path staying dry-run (no real likes) is covered elsewhere
(``test_security_phase3``) and re-asserted here as a guard.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app import db as db_module
from app import ratelimit as ratelimit_module
from app.config import settings
from app.domain import Role
from app.sessions import (
    SESSION_COOKIE,
    csrf_token,
    reset_revocations_for_tests,
    verify_session,
)

from tests.conftest import make_client


@pytest.fixture()
def client(temp_db, set_setting):
    set_setting("dry_run", True)
    reset_revocations_for_tests()
    with TestClient(main.app) as c:
        yield c
    reset_revocations_for_tests()


def _login(client: TestClient) -> str:
    r = client.post(
        "/admin/login",
        data={"username": "admin", "password": "test-admin-password"},
        follow_redirects=False,
    )
    assert r.status_code == 303, r.text
    token = client.cookies.get(SESSION_COOKIE)
    assert token
    return token


# --------------------------------------------------------------------------- #
# F-M20-1  Security headers
# --------------------------------------------------------------------------- #
HARDENED_PATHS = ("/galaxy", "/portal", "/privacidad", "/health", "/admin/login")


@pytest.mark.parametrize("path", HARDENED_PATHS)
def test_every_response_carries_hardening_headers(client, path):
    r = client.get(path)
    assert r.status_code == 200, r.text
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    csp = r.headers["Content-Security-Policy"]
    assert "default-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "form-action 'self'" in csp


def test_the_root_redirect_carries_the_hardening_headers(client):
    """La raiz ya no es HTML: redirige a la app de ``/v2``.

    La capa de cabeceras se aplica a todas las respuestas, tambien a este 307.
    """
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "/v2"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_headers_present_on_error_and_redirect_responses(client):
    """A 401 redirect and a 4xx must not bypass the header layer."""
    r = client.get("/admin", follow_redirects=False)
    assert r.status_code in (303, 401)
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "Content-Security-Policy" in r.headers


def test_api_json_response_also_carries_headers(client, session):
    key = make_client(session, "m20-viewer", Role.VIEWER)
    r = client.get("/api/providers", headers={"X-API-Key": key})
    assert r.status_code == 200, r.text
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_handler_can_override_a_default_header():
    """setdefault semantics: the middleware must not clobber a deliberate value."""
    import asyncio

    from starlette.responses import Response

    async def _call_next(_request):
        return Response("ok", headers={"X-Frame-Options": "SAMEORIGIN"})

    class _Request:
        class url:
            scheme = "http"
            path = "/"

    resp = asyncio.run(main._security_headers(_Request(), _call_next))
    assert resp.headers["X-Frame-Options"] == "SAMEORIGIN"
    # A header the handler did *not* set still gets the hardened default.
    assert resp.headers["X-Content-Type-Options"] == "nosniff"


# --------------------------------------------------------------------------- #
# F-M20-2  Logout revokes the token
# --------------------------------------------------------------------------- #
def test_logout_revokes_the_session_token(client):
    token = _login(client)
    assert verify_session(token) == "admin"

    r = client.post(
        "/admin/logout", data={"csrf_token": csrf_token(token)}, follow_redirects=False
    )
    assert r.status_code == 303

    # The token must be rejected even when presented again from a clean client.
    assert verify_session(token) is None
    other = TestClient(main.app)
    other.cookies.set(SESSION_COOKIE, token)
    r = other.get("/admin", headers={"accept": "text/html"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/admin/login"


def test_logout_without_csrf_is_refused_and_does_not_revoke(client):
    token = _login(client)
    r = client.post("/admin/logout", data={}, follow_redirects=False)
    assert r.status_code == 403
    # A forged logout must not be able to invalidate a live session.
    assert verify_session(token) == "admin"


def test_revoke_ignores_malformed_and_forged_tokens(client):
    from app.sessions import revoke_session

    # Neither call should raise, and neither should poison the registry.
    revoke_session(None)
    revoke_session("not-a-token")
    revoke_session("Zm9yZ2Vk.bad-signature")
    token = _login(client)
    assert verify_session(token) == "admin"


# --------------------------------------------------------------------------- #
# F-M20-3  Administrative JSON reads are rate-limited
# --------------------------------------------------------------------------- #
def test_request_list_is_rate_limited_like_followers(client, session, set_setting):
    key = make_client(session, "m20-enumerator", Role.VIEWER)
    set_setting("admin_reads_per_hour", 3)
    ratelimit_module.reset_rate_limits_for_tests()
    headers = {"X-API-Key": key}

    codes = [client.get("/api/requests", headers=headers).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert codes[3] == 429 and codes[4] == 429


def test_metrics_and_observation_history_are_rate_limited(client, session, set_setting):
    key = make_client(session, "m20-enum2", Role.VIEWER)
    set_setting("admin_reads_per_hour", 2)
    ratelimit_module.reset_rate_limits_for_tests()
    headers = {"X-API-Key": key}

    assert client.get("/api/metrics", headers=headers).status_code == 200
    assert client.get("/api/requests/1", headers=headers).status_code in (200, 404)
    # Budget exhausted -> the next administrative read is refused.
    r = client.get("/api/verification/observations", params={"uid": "1"}, headers=headers)
    assert r.status_code == 429
    assert r.json()["detail"]["code"] == "limite_lecturas"


# --------------------------------------------------------------------------- #
# Guard: the audit must not have enabled a real send
# --------------------------------------------------------------------------- #
def test_dry_run_stays_on_and_simulated_provider_cannot_confirm(client, session):
    assert settings.dry_run is True
    key = make_client(session, "m20-submit", Role.OPERATOR)
    r = client.post(
        "/api/requests",
        headers={"X-API-Key": key},
        json={"uid": "123456789", "region": "BR", "amount": 10},
    )
    assert r.status_code in (200, 400, 409, 422)
    if r.status_code == 200:
        body = r.json()
        # A simulated run must never be presented as a confirmed delivery.
        assert body["request"]["is_confirmed"] is False
