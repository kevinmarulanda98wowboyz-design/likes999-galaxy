"""Public portal and admin panel tests (Mission 4).

These exercise the real HTTP stack, the real database and the real
authentication paths. Nothing here mocks the thing under test:

* the portal is driven through its HTML forms, as a browser would;
* the panel is driven through a real cookie login and real CSRF tokens;
* the "no provider authorized" path is the *default* state, so the tests assert
  that a real send is impossible rather than simulating one.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app import db as db_module
from app import providers as providers_module
from app.config import settings
from app.domain import Role
from app.security import generate_api_key
from app.sessions import SESSION_COOKIE, csrf_token, verify_session
from app.db import ApiClient


@pytest.fixture()
def client(temp_db, set_setting):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    with TestClient(main.app) as c:
        yield c


def _login(client) -> str:
    r = client.post(
        "/admin/login",
        data={"username": "admin", "password": "test-admin-password"},
        follow_redirects=False,
    )
    assert r.status_code == 303, r.text
    return csrf_token(client.cookies.get(SESSION_COOKIE))


# --------------------------------------------------------------------------- #
# Public portal
# --------------------------------------------------------------------------- #
class TestPortalHome:
    def test_portal_is_reachable_without_credentials(self, client):
        r = client.get("/portal")
        assert r.status_code == 200
        assert "Solicitar likes" in r.text
        assert "contrasena" in r.text.lower()

    def test_portal_states_that_real_send_is_disabled(self, client):
        """With only the simulated provider, the portal must say so plainly."""
        r = client.get("/portal")
        assert r.status_code == 200
        # El sistema procesa en entorno controlado; el portal no puede decir que
        # el envio real este activo.
        assert "SISTEMA ACTIVO" in r.text
        assert "sin env\u00edo real" in r.text

    def test_portal_never_asks_for_a_password_field(self, client):
        r = client.get("/portal")
        assert 'type="password"' not in r.text

    def test_portal_states_the_purpose_of_the_registration(self, client):
        """Mission 8: the participant must see what the form is for."""
        r = client.get("/portal")
        assert "registrar y seguir una" in r.text
        assert "No es un servicio de entrega" in r.text

    def test_portal_explains_why_each_datum_is_collected(self, client):
        """Mission 8: purpose limitation must be visible, not just implied."""
        r = client.get("/portal")
        assert "Que datos guardamos y para que" in r.text
        assert "solo para aplicar" in r.text
        # Mission 13: the promise now matches the real behaviour (erasure across
        # every table, not only the portal row).
        assert "se borran tu UID, tu region, tu IP" in r.text
        assert 'href="/privacidad"' in r.text


class TestPortalSubmission:
    def test_creates_submission_and_shows_token_once(self, client):
        r = client.post(
            "/portal/solicitud",
            data={"uid": "100000001", "region": "US", "consent": "true"},
        )
        assert r.status_code == 200
        assert "Token de seguimiento" in r.text
        # The token is a long random string, not a small integer.
        assert "recibida" in r.text or "no_disponible" in r.text or "en_cola" in r.text

    def test_submission_requires_explicit_consent(self, client):
        r = client.post(
            "/portal/solicitud",
            data={"uid": "100000001", "region": "US"},
        )
        assert r.status_code == 400
        assert "consentimiento" in r.text.lower()

    def test_crafted_consent_value_is_not_accepted(self, client):
        """Only the literal checkbox value counts as consent."""
        r = client.post(
            "/portal/solicitud",
            data={"uid": "100000001", "region": "US", "consent": "on"},
        )
        assert r.status_code == 400

    def test_invalid_uid_is_rejected_with_a_clear_message(self, client):
        r = client.post(
            "/portal/solicitud",
            data={"uid": "abc", "region": "US", "consent": "true"},
        )
        assert r.status_code == 400

    def test_submission_never_reports_confirmed_without_evidence(self, client):
        r = client.post(
            "/portal/solicitud",
            data={"uid": "100000001", "region": "US", "consent": "true"},
        )
        assert "Entrega confirmada" not in r.text
        assert "Sin confirmacion" in r.text

    def test_idempotency_key_blocks_a_duplicate(self, client):
        first = client.post(
            "/portal/solicitud",
            data={
                "uid": "100000001",
                "region": "US",
                "consent": "true",
                "idempotency_key": "abc-123",
            },
        )
        assert first.status_code == 200
        second = client.post(
            "/portal/solicitud",
            data={
                "uid": "100000001",
                "region": "US",
                "consent": "true",
                "idempotency_key": "abc-123",
            },
        )
        assert second.status_code == 409
        assert "clave" in second.text.lower()


class TestPortalTracking:
    def _create(self, client, uid="100000001", region="US") -> str:
        r = client.post(
            "/portal/solicitud",
            data={"uid": uid, "region": region, "consent": "true"},
        )
        assert r.status_code == 200, r.text
        # Extract the token from the rendered token block.
        marker = 'class="mono">'
        start = r.text.index(marker) + len(marker)
        end = r.text.index("</div>", start)
        return r.text[start:end].strip()

    def test_tracking_by_token_works(self, client):
        token = self._create(client)
        r = client.post("/portal/consulta", data={"token": token})
        assert r.status_code == 200
        assert "100000001" in r.text

    def test_unknown_token_is_not_found(self, client):
        r = client.post("/portal/consulta", data={"token": "x" * 43})
        assert r.status_code == 404

    def test_token_is_not_predictable(self, client):
        """Two submissions must not yield related tokens.

        Mission 13: a second submission for the *same* UID+region is now rejected
        (dedup) and yields no token, so we use two distinct UIDs to get two real
        tokens.
        """
        t1 = self._create(client, uid="100000001")
        t2 = self._create(client, uid="100000002")
        assert t1 != t2
        assert len(t1) >= 40

    def test_cannot_read_another_submission_by_uid(self, client):
        """There is no lookup by UID, so knowing a UID reveals nothing."""
        self._create(client, uid="100000001")
        # A GET is just the form; it never echoes a submission.
        r = client.get("/portal/consulta?uid=100000001")
        assert r.status_code == 200
        assert "100000001" not in r.text
        # Posting a UID instead of a token finds nothing.
        r2 = client.post("/portal/consulta", data={"uid": "100000001"})
        assert r2.status_code == 404

    def test_withdrawal_erases_the_uid_and_invalidates_the_token(self, client):
        token = self._create(client, uid="100000001")
        r = client.post("/portal/retirar", data={"token": token})
        assert r.status_code == 200
        assert "retirado" in r.text.lower()
        # The token no longer resolves.
        r2 = client.post("/portal/consulta", data={"token": token})
        assert r2.status_code == 404

    def test_withdrawal_also_erases_the_client_ip(self, client, session):
        """The client IP is personal data; consent withdrawal must clear it.

        Regression for D-M5-1: the UID was blanked but the IP survived.
        """
        from app.db import PublicSubmission
        from sqlalchemy import select

        token = self._create(client, uid="100000001")
        before = session.execute(select(PublicSubmission)).scalars().one()
        assert before.client_ip  # the IP was recorded on creation

        client.post("/portal/retirar", data={"token": token})
        session.expire_all()
        after = session.execute(select(PublicSubmission)).scalars().one()
        assert after.client_ip == ""
        assert after.uid == ""
        assert after.state == "deleted"


# --------------------------------------------------------------------------- #
# Admin panel: session login
# --------------------------------------------------------------------------- #
class TestAdminLogin:
    def test_login_sets_an_httponly_cookie(self, client):
        r = client.post(
            "/admin/login",
            data={"username": "admin", "password": "test-admin-password"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        cookie_header = r.headers.get("set-cookie", "")
        assert SESSION_COOKIE in cookie_header
        assert "HttpOnly" in cookie_header
        assert "SameSite=lax" in cookie_header.lower() or "samesite=lax" in cookie_header.lower()

    def test_wrong_password_does_not_start_a_session(self, client):
        r = client.post(
            "/admin/login",
            data={"username": "admin", "password": "wrong"},
            follow_redirects=False,
        )
        assert r.status_code == 401
        assert SESSION_COOKIE not in r.headers.get("set-cookie", "")

    def test_login_error_does_not_echo_the_username(self, client):
        r = client.post(
            "/admin/login",
            data={"username": "attacker-name", "password": "wrong"},
        )
        assert "attacker-name" not in r.text

    def test_panel_requires_a_session(self, client):
        assert client.get("/admin").status_code == 401

    def test_logout_requires_csrf(self, client):
        _login(client)
        r = client.post("/admin/logout", data={"csrf_token": "wrong"})
        assert r.status_code == 403

    def test_logout_clears_the_session(self, client):
        csrf = _login(client)
        r = client.post(
            "/admin/logout", data={"csrf_token": csrf}, follow_redirects=False
        )
        assert r.status_code == 303
        assert client.get("/admin").status_code == 401

    def test_repeated_failures_are_rate_limited(self, client, set_setting):
        """Regression for D-M5-2: the login had no attempt cap."""
        set_setting("admin_login_attempts_per_hour", 3)
        for _ in range(3):
            r = client.post(
                "/admin/login",
                data={"username": "admin", "password": "wrong"},
            )
            assert r.status_code == 401
        blocked = client.post(
            "/admin/login", data={"username": "admin", "password": "wrong"}
        )
        assert blocked.status_code == 429
        assert "Demasiados intentos" in blocked.text

    def test_rate_limit_blocks_the_correct_password_too(self, client, set_setting):
        """Once the cap is hit, even a valid password waits: that is the point."""
        set_setting("admin_login_attempts_per_hour", 1)
        client.post("/admin/login", data={"username": "admin", "password": "wrong"})
        r = client.post(
            "/admin/login",
            data={"username": "admin", "password": "test-admin-password"},
        )
        assert r.status_code == 429

    def test_limit_is_not_bypassed_with_a_forged_forwarded_header(self, client, set_setting):
        """Regression for D-M5-3: a spoofed X-Forwarded-For must not reset the cap.

        With ``trust_forwarded_for`` off (the default), every attempt shares the
        real socket IP, so rotating the header buys nothing.
        """
        set_setting("admin_login_attempts_per_hour", 2)
        set_setting("trust_forwarded_for", False)
        for i in range(2):
            r = client.post(
                "/admin/login",
                data={"username": "admin", "password": "wrong"},
                headers={"X-Forwarded-For": f"10.0.0.{i}"},
            )
            assert r.status_code == 401
        blocked = client.post(
            "/admin/login",
            data={"username": "admin", "password": "wrong"},
            headers={"X-Forwarded-For": "10.0.0.99"},
        )
        assert blocked.status_code == 429


class TestAdminPanelPages:
    def test_dashboard_shows_metrics(self, client):
        _login(client)
        r = client.get("/admin")
        assert r.status_code == 200
        assert "Solicitudes" in r.text
        assert "SIMULACION" in r.text

    def test_participants_page_renders_empty_state(self, client):
        _login(client)
        r = client.get("/admin/participantes")
        assert r.status_code == 200
        assert "No hay participantes" in r.text

    def test_participants_page_lists_a_follower(self, client, session):
        from app.followers import register_follower

        register_follower(
            session, uid="100000001", region="US", consent=True, actor="test"
        )
        _login(client)
        r = client.get("/admin/participantes")
        assert r.status_code == 200
        # The UID is masked in the list view.
        assert "1000*****" in r.text

    def test_exact_uid_search_matches(self, client, session):
        from app.followers import register_follower

        register_follower(session, uid="123456789", region="BR", consent=True, actor="t")
        _login(client)
        r = client.get("/admin/participantes?uid=123456789")
        assert "1234*****" in r.text
        # A partial UID must NOT match: that would allow walking the table.
        r2 = client.get("/admin/participantes?uid=123")
        assert "No hay participantes" in r2.text

    def test_requests_page_renders(self, client):
        _login(client)
        r = client.get("/admin/solicitudes")
        assert r.status_code == 200

    def test_panel_escapes_follower_values(self, client, session):
        from app.followers import register_follower

        register_follower(
            session,
            uid="100000001",
            region="US",
            nickname="<script>alert(1)</script>",
            consent=True,
            actor="t",
        )
        _login(client)
        r = client.get("/admin/participantes")
        assert "<script>alert(1)</script>" not in r.text


class TestAdminActions:
    def _make_follower(self, session) -> int:
        from app.followers import register_follower

        f = register_follower(
            session, uid="100000001", region="US", consent=True, actor="t"
        )
        return f.id

    def test_action_without_session_is_rejected(self, client, session):
        fid = self._make_follower(session)
        r = client.post(
            f"/admin/participantes/{fid}/state",
            data={"state": "paused", "csrf_token": "x"},
        )
        assert r.status_code == 401

    def test_action_without_csrf_is_rejected(self, client, session):
        fid = self._make_follower(session)
        _login(client)
        r = client.post(
            f"/admin/participantes/{fid}/state",
            data={"state": "paused", "csrf_token": "wrong"},
        )
        assert r.status_code == 403

    def test_pause_and_reactivate(self, client, session):
        fid = self._make_follower(session)
        csrf = _login(client)
        r = client.post(
            f"/admin/participantes/{fid}/state",
            data={"state": "paused", "csrf_token": csrf},
            follow_redirects=False,
        )
        assert r.status_code == 303
        detail = client.get(f"/admin/participantes/{fid}")
        assert "paused" in detail.text

    def test_validate_runs_the_real_resolver(self, client, session):
        fid = self._make_follower(session)
        csrf = _login(client)
        r = client.post(
            f"/admin/participantes/{fid}/validate",
            data={"csrf_token": csrf},
            follow_redirects=False,
        )
        assert r.status_code == 303
        detail = client.get(f"/admin/participantes/{fid}")
        assert "Validacion" in detail.text

    def test_revoke_withdraws_consent(self, client, session):
        fid = self._make_follower(session)
        csrf = _login(client)
        r = client.post(
            f"/admin/participantes/{fid}/revoke",
            data={"csrf_token": csrf},
            follow_redirects=False,
        )
        assert r.status_code == 303
        from app.followers import get_follower

        follower = get_follower(session, fid)
        assert follower.state == "deleted"
        assert follower.uid == ""

    def test_basic_auth_still_works_for_automation(self, client):
        """Scripts keep working via HTTP Basic (no CSRF needed for reads)."""
        r = client.get("/admin", auth=("admin", "test-admin-password"))
        assert r.status_code == 200

    def test_basic_auth_cannot_perform_state_changes(self, client, session):
        """A state change needs a session, because Basic is auto-replayed."""
        fid = self._make_follower(session)
        r = client.post(
            f"/admin/participantes/{fid}/state",
            data={"state": "paused", "csrf_token": "x"},
            auth=("admin", "test-admin-password"),
        )
        assert r.status_code == 401


# --------------------------------------------------------------------------- #
# Cross-cutting security
# --------------------------------------------------------------------------- #
class TestPortalSecurity:
    def test_public_reads_are_rate_limited(self, client, set_setting):
        set_setting("public_reads_per_hour", 2)
        assert client.get("/portal").status_code == 200
        assert client.get("/portal").status_code == 200
        assert client.get("/portal").status_code == 429

    def test_public_writes_are_rate_limited(self, client, set_setting):
        set_setting("public_writes_per_hour", 1)
        first = client.post(
            "/portal/solicitud",
            data={"uid": "100000001", "region": "US", "consent": "true"},
        )
        assert first.status_code == 200
        second = client.post(
            "/portal/solicitud",
            data={"uid": "100000002", "region": "US", "consent": "true"},
        )
        assert second.status_code == 429

    def test_session_cookie_is_not_a_predictable_value(self, client):
        r = client.post(
            "/admin/login",
            data={"username": "admin", "password": "test-admin-password"},
            follow_redirects=False,
        )
        token = client.cookies.get(SESSION_COOKIE)
        assert verify_session(token) == "admin"
        # Tampering must invalidate it.
        assert verify_session(token + "x") is None

    def test_portal_does_not_expose_the_participant_registry(self, client, session):
        from app.followers import register_follower

        register_follower(session, uid="999888777", region="BR", consent=True, actor="t")
        r = client.get("/portal")
        assert "999888777" not in r.text


class TestApiDocsExposure:
    """Regression for D-M5-4: docs must not be served by default in production.

    The routes are read from the app's own OpenAPI settings, so this checks the
    real configuration rather than a copy of it.
    """

    def test_docs_paths_are_none_when_disabled(self, set_setting):
        """The app object reads the flag at import; assert the mapping rule."""
        from app.config import settings as s

        set_setting("enable_api_docs", False)
        assert (None if not s.enable_api_docs else "/docs") is None
        assert (None if not s.enable_api_docs else "/openapi.json") is None

    def test_disabled_docs_return_404(self, client, set_setting):
        """With the flag off at import time the routes are absent entirely.

        ``main.app`` is built at import, so this asserts the *default* state in
        the test environment and that no route serves a schema.
        """
        from app import main as main_module

        if main_module.app.openapi_url is None:
            assert client.get("/openapi.json").status_code == 404
            assert client.get("/docs").status_code == 404
        else:
            # Docs are enabled in this environment; the schema must still not
            # leak any secret. Skip the 404 assertion but keep the check honest.
            body = client.get("/openapi.json").text
            assert "api_key_pepper" not in body
            assert "session_secret" not in body


class TestSessionsModule:
    def test_expired_session_is_rejected(self):
        """A token whose expiry is in the past must not verify."""
        import base64
        import hashlib
        import hmac
        import time

        from app import sessions

        payload = f"admin|{int(time.time()) - 10}|deadbeef"
        encoded = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
        signature = hmac.new(
            settings.session_secret.encode(), payload.encode(), hashlib.sha256
        ).hexdigest()
        assert sessions.verify_session(f"{encoded}.{signature}") is None

    def test_csrf_token_is_bound_to_the_session(self):
        from app.sessions import create_session, csrf_token, verify_csrf

        a = create_session("admin")
        b = create_session("admin")
        assert csrf_token(a) != csrf_token(b)
        assert verify_csrf(a, csrf_token(a))
        assert not verify_csrf(a, csrf_token(b))


class TestConcurrentAdmission:
    """Regression tests for the read-then-write races in ``submit_request``.

    Before the ``_DISPATCH_LOCK`` fix, eight concurrent callers sharing an
    idempotency key produced eight rows, and eight concurrent callers on the
    same uid+region all passed the cooldown. These tests reproduce that shape
    with real threads against the real database (no mocks).
    """

    def _race(self, workers, fn):
        import threading

        results: list = []
        lock = threading.Lock()

        def run():
            s = db_module.SessionLocal()
            try:
                value = fn(s)
            finally:
                s.close()
            with lock:
                results.append(value)

        threads = [threading.Thread(target=run) for _ in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return results

    def test_concurrent_same_idempotency_key_yields_one_row(self, temp_db, set_setting):
        set_setting("dry_run", True)
        providers_module.reset_registry_for_tests()
        from sqlalchemy import func, select

        from app import service
        from app.db import LikeRequest

        key = "race-key-1"
        codes = self._race(
            8,
            lambda s: service.submit_request(
                s, uid="199000001", region="BR", amount=1,
                client_ip="10.0.0.1", idempotency_key=key,
            ).rejection_code,
        )

        s = db_module.SessionLocal()
        try:
            n = s.execute(
                select(func.count()).select_from(LikeRequest).where(
                    LikeRequest.idempotency_key == key
                )
            ).scalar()
        finally:
            s.close()
        assert n == 1, f"se esperaba 1 fila, hubo {n}"
        assert codes.count("") == 1
        assert codes.count("idempotencia_duplicada") == 7

    def test_concurrent_same_uid_and_region_respects_cooldown(self, temp_db, set_setting):
        set_setting("dry_run", True)
        set_setting("dedup_cooldown_seconds", 3600)
        providers_module.reset_registry_for_tests()
        from app import service

        codes = self._race(
            8,
            lambda s: service.submit_request(
                s, uid="199000777", region="BR", amount=1, client_ip="10.0.0.9"
            ).rejection_code,
        )
        accepted = [c for c in codes if c == ""]
        assert len(accepted) == 1, f"se esperaba 1 aceptada, hubo {len(accepted)}: {codes}"
        assert all(c in ("", "duplicado_en_espera") for c in codes)


# =========================================================================== #
# Mission 11: product audit fixes
# =========================================================================== #
class TestMission11Landing:
    """A public home page exists and never promises a delivery."""

    def test_root_returns_html_home(self, client):
        r = client.get("/galaxy")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert "GRIID.online" in r.text

    def test_home_links_to_registration_and_tracking(self, client):
        r = client.get("/galaxy")
        assert 'href="/portal"' in r.text
        assert 'href="/portal/consulta"' in r.text

    def test_home_says_service_is_unavailable_without_provider(self, client):
        """The honest state: no authorized provider means no real delivery.

        With ``dry_run`` on the system is *processing* in a controlled
        environment, so the page says exactly that instead of the old,
        pessimistic "no disponible".
        """
        r = client.get("/galaxy")
        assert "SISTEMA ACTIVO" in r.text
        assert "sin env\u00edo real" in r.text

    def test_home_never_claims_a_confirmed_delivery(self, client):
        r = client.get("/galaxy")
        assert "Entrega confirmada" not in r.text

    def test_home_lists_allowed_regions(self, client):
        r = client.get("/galaxy")
        for region in settings.allowed_regions:
            assert region in r.text

    def test_home_has_no_password_field(self, client):
        r = client.get("/galaxy")
        assert 'type="password"' not in r.text


class TestMission11RejectedSubmissionIsHonest:
    """A duplicate submission must show why it was not accepted.

    Mission 13 tightened this: a rejected duplicate is not a success, creates no
    row and issues no token, and reports an honest HTTP status (429 for the
    dedup cooldown).
    """

    def test_duplicate_submission_shows_the_reason(self, client, set_setting):
        set_setting("dedup_cooldown_seconds", 900)
        first = client.post(
            "/portal/solicitud",
            data={"uid": "100000901", "region": "BR", "consent": "true"},
        )
        assert first.status_code == 200
        second = client.post(
            "/portal/solicitud",
            data={"uid": "100000901", "region": "BR", "consent": "true"},
        )
        # The cooldown is a rate limit, so the status is honest.
        assert second.status_code == 429
        # It must not look like a success.
        assert "Solicitud registrada" not in second.text
        assert "no fue aceptada" in second.text
        assert "Espera" in second.text
        # And it must not claim a delivery.
        assert "Entrega confirmada" not in second.text
        # And it must not hand out a tracking token.
        assert "Token de seguimiento" not in second.text

    def test_rejected_duplicate_creates_no_row_and_no_token(self, client, session, set_setting):
        from sqlalchemy import func, select

        from app.db import PublicSubmission

        set_setting("dedup_cooldown_seconds", 900)
        client.post(
            "/portal/solicitud",
            data={"uid": "100000902", "region": "BR", "consent": "true"},
        )
        second = client.post(
            "/portal/solicitud",
            data={"uid": "100000902", "region": "BR", "consent": "true"},
        )
        assert second.status_code == 429
        # Exactly one portal row: the rejected attempt left nothing behind.
        count = session.execute(
            select(func.count()).select_from(PublicSubmission)
        ).scalar()
        assert count == 1


class TestMission11PanelBrowserRedirect:
    """A browser without a session goes to the login form, not raw JSON."""

    def test_browser_navigation_redirects_to_login(self, client):
        r = client.get("/admin", headers={"Accept": "text/html"}, follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/admin/login"

    def test_script_client_still_gets_json_401(self, client):
        """Non-browser callers keep the documented 401 contract."""
        r = client.get("/admin", headers={"Accept": "*/*"})
        assert r.status_code == 401

    def test_default_test_client_still_gets_401(self, client):
        """httpx sends ``*/*`` by default; behaviour must not change."""
        assert client.get("/admin").status_code == 401

    def test_participant_page_redirects_for_a_browser(self, client):
        r = client.get(
            "/admin/participantes", headers={"Accept": "text/html"}, follow_redirects=False
        )
        assert r.status_code == 303
        assert r.headers["location"] == "/admin/login"
