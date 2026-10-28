"""Mission 21 regression tests: residual-risk closure and operational hardening.

Each test pins one finding from ``docs/MISSION21_HARDENING.md`` so a later change
cannot silently reopen it. They exercise the real code: the real ASGI app over
the real HTTP stack, the real SQLite database, and -- for the two findings that
are *about* being shared across processes -- real child processes talking to the
same database file.

Findings covered:

* F-M21-1  the rate-limit budget must be shared across workers and survive a
           restart, not reset per process (proved with a real subprocess);
* F-M21-2  a logout must stay revoked across workers and restarts (proved with a
           real subprocess);
* F-M21-3  concurrent increments must not exceed the limit (atomic UPSERT);
* F-M21-4  HSTS must be emitted only over HTTPS and only when opted in;
* F-M21-5  the logout must clear the cookie with the attributes it was set with;
* F-M21-6  the test-only resets must never delete rows from a real database.

The write path staying dry-run (no real likes) is re-asserted as a guard.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app import main
from app import ratelimit as ratelimit_module
from app import shared_state
from app import sessions as sessions_module
from app.config import settings
from app.sessions import (
    SESSION_COOKIE,
    create_session,
    reset_revocations_for_tests,
    verify_session,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture()
def client(temp_db, set_setting):
    set_setting("dry_run", True)
    reset_revocations_for_tests()
    with TestClient(main.app) as c:
        yield c
    reset_revocations_for_tests()


def _child(db_file: Path, code: str, secret: str) -> subprocess.CompletedProcess:
    """Run ``code`` in a fresh interpreter against the same database file.

    This is a real second process, which is the whole point: an in-process dict
    would not be shared with it, so these tests can only pass when the state
    lives in the database.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("LIKES999_")}
    env["LIKES999_DATABASE_URL"] = f"sqlite:///{db_file}"
    env["LIKES999_SESSION_SECRET"] = secret
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


# =========================================================================== #
# F-M21-1  Shared, persistent rate-limit budget
# =========================================================================== #
class TestSharedRateLimit:
    def test_budget_is_shared_with_another_process(self, temp_db, set_setting):
        """A budget spent in one process blocks the next one.

        With a per-process counter each process would get a fresh ``limit``; the
        child spends the whole budget, so the parent must be refused.
        """
        set_setting("admin_reads_per_hour", 2)
        code = (
            "from app import ratelimit\n"
            "print(ratelimit.check_bucket('shared-bucket', 2))\n"
            "print(ratelimit.check_bucket('shared-bucket', 2))\n"
        )
        out = _child(temp_db, code, settings.session_secret)
        assert out.returncode == 0, out.stderr
        assert "(True, 0)" in out.stdout

        allowed, retry = ratelimit_module.check_bucket("shared-bucket", 2)
        assert allowed is False
        assert retry > 0

    def test_budget_survives_a_restart(self, temp_db, set_setting):
        """Clearing the in-process fallback (a restart) must not reset the budget."""
        set_setting("admin_reads_per_hour", 1)
        assert ratelimit_module.check_bucket("persist-bucket", 1) == (True, 0)
        # Simulate a restart: only the in-process fallback is dropped.
        ratelimit_module.reset_rate_limits_for_tests(shared=False)
        allowed, retry = ratelimit_module.check_bucket("persist-bucket", 1)
        assert allowed is False
        assert retry > 0

    def test_retry_after_is_within_the_window(self, temp_db, set_setting):
        set_setting("admin_reads_per_hour", 1)
        ratelimit_module.check_bucket("window-bucket", 1)
        allowed, retry = ratelimit_module.check_bucket("window-bucket", 1)
        assert allowed is False
        assert 0 < retry <= shared_state.WINDOW_SECONDS

    def test_zero_limit_disables_the_cap(self, temp_db):
        assert ratelimit_module.check_bucket("no-cap", 0) == (True, 0)
        assert ratelimit_module.check_bucket("no-cap", -5) == (True, 0)


# =========================================================================== #
# F-M21-3  Atomicity under concurrency
# =========================================================================== #
class TestAtomicity:
    def test_concurrent_increments_never_exceed_the_limit(self, temp_db):
        """N threads racing on one bucket must yield exactly ``limit`` passes.

        A read-then-write counter would let several threads all read "under the
        limit" and all pass; the single UPSERT statement cannot.
        """
        limit = 5
        threads = 24
        results: list[bool] = []
        lock = threading.Lock()

        def worker() -> None:
            allowed, _ = ratelimit_module.check_bucket("race-bucket", limit)
            with lock:
                results.append(allowed)

        workers = [threading.Thread(target=worker) for _ in range(threads)]
        for t in workers:
            t.start()
        for t in workers:
            t.join()

        assert len(results) == threads
        assert sum(results) == limit


# =========================================================================== #
# F-M21-2  Shared, persistent session revocation
# =========================================================================== #
class TestSharedRevocation:
    def test_revocation_is_shared_with_another_process(self, temp_db):
        """A logout in another worker must invalidate the token here too."""
        token = create_session("admin")
        assert verify_session(token) == "admin"
        code = (
            "from app.sessions import revoke_session\n"
            f"revoke_session({token!r})\n"
            "print('revoked')\n"
        )
        out = _child(temp_db, code, settings.session_secret)
        assert out.returncode == 0, out.stderr
        assert "revoked" in out.stdout

        # Drop only the in-process fallback: the shared table must be enough.
        reset_revocations_for_tests(shared=False)
        assert verify_session(token) is None

    def test_revocation_survives_a_restart(self, temp_db):
        token = create_session("admin")
        sessions_module.revoke_session(token)
        reset_revocations_for_tests(shared=False)
        assert verify_session(token) is None

    def test_revocation_does_not_affect_other_tokens(self, temp_db):
        revoked = create_session("admin")
        survivor = create_session("admin")
        sessions_module.revoke_session(revoked)
        reset_revocations_for_tests(shared=False)
        assert verify_session(revoked) is None
        assert verify_session(survivor) == "admin"

    def test_logout_through_the_http_api_stays_revoked(self, client, temp_db):
        r = client.post(
            "/admin/login",
            data={"username": "admin", "password": "test-admin-password"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        token = client.cookies.get(SESSION_COOKIE)
        csrf = sessions_module.csrf_token(token)
        out = client.post(
            "/admin/logout",
            data={"csrf_token": csrf},
            follow_redirects=False,
        )
        assert out.status_code == 303

        reset_revocations_for_tests(shared=False)
        assert verify_session(token) is None


# =========================================================================== #
# F-M21-4  HSTS only over HTTPS, only when opted in
# =========================================================================== #
class TestHsts:
    def test_absent_by_default(self, temp_db, set_setting):
        set_setting("hsts_max_age_seconds", 0)
        with TestClient(main.app, base_url="https://testserver") as c:
            assert "strict-transport-security" not in c.get("/health").headers

    def test_not_sent_over_plain_http(self, temp_db, set_setting):
        """Enabling HSTS must not affect a plain-HTTP deployment."""
        set_setting("hsts_max_age_seconds", 31536000)
        with TestClient(main.app, base_url="http://testserver") as c:
            assert "strict-transport-security" not in c.get("/health").headers

    def test_sent_over_https_when_enabled(self, temp_db, set_setting):
        set_setting("hsts_max_age_seconds", 31536000)
        with TestClient(main.app, base_url="https://testserver") as c:
            value = c.get("/health").headers.get("strict-transport-security")
        assert value == "max-age=31536000"

    def test_includes_subdomains_only_when_asked(self, temp_db, set_setting):
        set_setting("hsts_max_age_seconds", 100)
        set_setting("hsts_include_subdomains", True)
        with TestClient(main.app, base_url="https://testserver") as c:
            value = c.get("/health").headers.get("strict-transport-security")
        assert value == "max-age=100; includeSubDomains"

    def test_production_rejects_hsts_without_secure_cookies(self, set_setting):
        set_setting("environment", "production")
        set_setting("hsts_max_age_seconds", 31536000)
        set_setting("session_cookie_secure", False)
        problems = settings.validate_for_environment()
        # Only assert the HSTS rule; other production rules may also fire.
        assert any("HSTS" in p for p in problems)


# =========================================================================== #
# F-M21-5  Logout clears the cookie with matching attributes
# =========================================================================== #
class TestLogoutCookie:
    def test_delete_cookie_matches_set_attributes(self, client, set_setting):
        set_setting("session_cookie_secure", False)
        login = client.post(
            "/admin/login",
            data={"username": "admin", "password": "test-admin-password"},
            follow_redirects=False,
        )
        set_cookie = login.headers.get("set-cookie", "")
        assert "Path=/admin" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite=lax" in set_cookie

        token = client.cookies.get(SESSION_COOKIE)
        out = client.post(
            "/admin/logout",
            data={"csrf_token": sessions_module.csrf_token(token)},
            follow_redirects=False,
        )
        cleared = out.headers.get("set-cookie", "")
        assert "Path=/admin" in cleared
        assert "HttpOnly" in cleared
        assert "SameSite=lax" in cleared


# =========================================================================== #
# F-M21-6  Test-only resets never touch a real database
# =========================================================================== #
class TestResetSafety:
    def test_in_process_reset_does_not_write_to_the_database(self, temp_db):
        """``shared=False`` must only clear memory, never issue a DELETE."""
        ratelimit_module.check_bucket("keep-me", 5)
        # A sentinel row we would notice being deleted.
        with db_module.SessionLocal() as session:
            from sqlalchemy import text

            session.execute(
                text(
                    "INSERT INTO rate_limit_counters (bucket, window_start, count) "
                    "VALUES ('sentinel', 1, 1)"
                )
            )
            session.commit()

        ratelimit_module.reset_rate_limits_for_tests(shared=False)
        reset_revocations_for_tests(shared=False)

        with db_module.SessionLocal() as session:
            from sqlalchemy import text

            rows = session.execute(
                text("SELECT COUNT(*) FROM rate_limit_counters")
            ).scalar_one()
        assert rows >= 1  # the sentinel survived


# =========================================================================== #
# Guard: the write path stays dry-run
# =========================================================================== #
class TestDryRunGuard:
    def test_submission_is_dry_run(self, client):
        r = client.post(
            "/portal/solicitud",
            data={"uid": "123456789", "region": "US", "consent": "true"},
        )
        assert r.status_code == 200
        assert "simulad" in r.text.lower() or "no se env" in r.text.lower()
