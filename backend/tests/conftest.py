"""Shared test fixtures.

Each test gets an isolated SQLite file so persistence can be asserted without
cross-test contamination.

Security fixtures issue real API clients so tests exercise the actual
authentication path rather than bypassing it.
"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# La ruta de uploads se fija antes de importar app.config/app.uploads. Asi una
# prueba no puede escribir en el directorio de desarrollo ni en produccion,
# aunque el operador tenga LIKES999_UPLOADS_DIR exportado en su shell.
# El marcador evita crear una segunda raiz si ``conftest`` se importa tambien
# como modulo suelto desde una prueba historica.
_TEST_ROOT_MARKER = "LIKES999_TEST_UPLOADS_ROOT"
_existing_root = os.environ.get(_TEST_ROOT_MARKER)
if _existing_root and Path(_existing_root).is_dir():
    _TEST_UPLOADS_ROOT = Path(_existing_root)
else:
    _TEST_UPLOADS_ROOT = Path(tempfile.mkdtemp(prefix="likes999-test-uploads-"))
    os.environ[_TEST_ROOT_MARKER] = str(_TEST_UPLOADS_ROOT)
os.environ["LIKES999_UPLOADS_DIR"] = str(_TEST_UPLOADS_ROOT / "uploads")


def _cleanup_test_uploads() -> None:
    shutil.rmtree(_TEST_UPLOADS_ROOT, ignore_errors=True)


atexit.register(_cleanup_test_uploads)


def pytest_sessionfinish(session, exitstatus) -> None:
    _cleanup_test_uploads()


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db as db_module  # noqa: E402
from app import providers as providers_module  # noqa: E402
from app import ratelimit as ratelimit_module  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import ApiClient  # noqa: E402
from app.domain import Role  # noqa: E402
from app.security import generate_api_key  # noqa: E402

#: Test-only pepper so key hashing is exercised without real secrets.
TEST_PEPPER = "test-pepper-not-a-real-secret"


def _set(setting_name: str, value: object) -> None:
    """Override a field on the frozen settings singleton for one test."""
    object.__setattr__(settings, setting_name, value)


def make_client(session, name: str, role: Role) -> str:
    """Create an API client row and return its plaintext key."""
    full_key, prefix, key_hash = generate_api_key()
    session.add(
        ApiClient(name=name, role=role.value, key_prefix=prefix, key_hash=key_hash)
    )
    session.commit()
    return full_key


@pytest.fixture()
def temp_db(tmp_path):
    db_file = tmp_path / "test_likes999.db"
    db_module.reset_engine(f"sqlite:///{db_file}")
    db_module.init_db()
    # The shared rate-limit/revocation tables now live in the database, so clear
    # them *after* the engine points at this throwaway file. Doing it here (and
    # never in the autouse fixture) guarantees no test ever deletes rows from a
    # real database.
    from app import shared_state

    shared_state.reset_shared_state_for_tests()
    yield db_file
    db_module.reset_engine("sqlite:///:memory:")


@pytest.fixture()
def session(temp_db):
    s = db_module.SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture(autouse=True)
def _clean_ambient_garena_env(monkeypatch):
    """El pool lee ``os.environ`` directamente; una variable exportada en la
    terminal del operador (p. ej. ``LIKES999_GARENA_CONFIG`` apuntando a la
    captura local) cambiaria el resultado de la suite. Cada prueba que necesite
    una ruta la fija con ``monkeypatch.setenv``."""
    for name in (
        "LIKES999_GARENA_CONFIG",
        "LIKES999_GUESTS_DB",
        "LIKES999_GUEST_REGIONS",
        "GUEST_TOKEN_KEY",
        "GUEST_TOKEN_KEY_VERSION",
        "GUESTS_DISPATCH_ENABLED",
        "GUESTS_PAUSE_BETWEEN_SENDS",
        "GUESTS_ORDER_BUDGET_SECONDS",
        "LIKES999_LIKE_PAIR_TTL_HOURS",
        "LIKES999_CANARY_MIN_INTERVAL_MINUTES",
        "GARENA_MAIN_KEY",
        "GARENA_MAIN_IV",
        "GRIID_EXTERNAL_LIKES_URL",
        "GRIID_EXTERNAL_LIKES_KEY",
        "GRIID_EXTERNAL_LIKES_DAILY_QUOTA",
        "GRIID_EXTERNAL_LIKES_UID_QUOTA",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _restore_settings():
    """Snapshot and restore mutable settings around every test."""
    keys = [
        "dry_run",
        "active_provider",
        "dedup_cooldown_seconds",
        "max_requests_per_uid_per_day",
        "max_requests_per_ip_per_hour",
        "max_requests_global_per_hour",
        "allowed_regions",
        "uploads_dir",
        "story_uploads_dir",
        "tool_uploads_dir",
        "tool_max_bytes",
        "tool_user_quota_bytes",
        "tool_global_quota_bytes",
        "tool_user_max_files",
        "tool_daily_uploads",
        "story_media_secret",
        "api_key_pepper",
        "bootstrap_api_key",
        "admin_username",
        "admin_password",
        "admin_password_hash",
        "environment",
        "expose_database_dsn",
        "follower_retention_days",
        "admin_reads_per_hour",
        "admin_max_page_size",
        "admin_login_attempts_per_hour",
        "trust_forwarded_for",
        "enable_api_docs",
        "test_mode",
        "demo_seed",
        "session_secret",
        "session_ttl_seconds",
        "account_session_ttl_seconds",
        "session_cookie_secure",
        "public_reads_per_hour",
        "public_writes_per_hour",
        "public_retention_days",
        "request_retention_days",
        "observation_retention_days",
        "privacy_controller_name",
        "privacy_controller_contact",
        "orders_per_ip_per_window",
        "sensitive_per_ip_per_window",
        "whatsapp_webhook_per_ip_per_window",
        "rate_limit_window_seconds",
        "whatsapp_max_body_bytes",
        "whatsapp_verify_token",
        "whatsapp_app_secret",
        "whatsapp_idempotency_window_seconds",
        "email_provider",
        "email_from",
        "smtp_host",
        "smtp_port",
        "smtp_username",
        "smtp_password",
        "smtp_security",
        "smtp_timeout_seconds",
        "password_reset_pepper",
        "password_reset_code_ttl_seconds",
        "password_reset_token_ttl_seconds",
        "password_reset_max_attempts",
        "password_reset_request_cooldown_seconds",
        "password_reset_requests_per_hour",
        "password_reset_retention_days",
        "rewarded_ads_enabled",
        "rewarded_ads_provider",
        "gam_ssv_public_key_pem",
        "gam_ssv_key_id",
        "gam_ssv_max_age_seconds",
        "adsterra_reward_secret",
        "adsterra_reward_max_age_seconds",
    ]
    snapshot = {k: getattr(settings, k) for k in keys}
    # Every test runs with a known pepper and dev environment unless it says
    # otherwise; admin credentials are set so the panel is reachable.
    _set("api_key_pepper", TEST_PEPPER)
    _set("environment", "dev")
    _set("admin_username", "admin")
    _set("admin_password", "test-admin-password")
    _set("admin_password_hash", "")
    _set("bootstrap_api_key", "")
    # A stable session secret keeps signed cookies reproducible in tests.
    _set("session_secret", "test-session-secret-not-a-real-secret-0123456789")
    _set("session_cookie_secure", False)
    # Transporte de correo simulado solo en pruebas: la suite captura el código
    # mediante una función de entrega inyectada; nunca hay SMTP real ni red.
    _set("email_provider", "")
    _set("email_from", "GRIID <no-reply@example.com>")
    _set("smtp_host", "127.0.0.1")
    _set("smtp_port", 2525)
    _set("smtp_username", "")
    _set("smtp_password", "")
    _set("smtp_security", "starttls")
    _set("smtp_timeout_seconds", 2.0)
    _set("password_reset_pepper", "test-reset-pepper-not-a-real-secret")
    _set("password_reset_code_ttl_seconds", 600)
    _set("password_reset_token_ttl_seconds", 900)
    _set("password_reset_max_attempts", 5)
    _set("password_reset_request_cooldown_seconds", 0)
    _set("password_reset_requests_per_hour", 100)
    _set("password_reset_retention_days", 7)
    providers_module.reset_registry_for_tests()
    # Clear only the in-process fallbacks here. The shared tables are cleared by
    # the ``temp_db`` fixture, after the engine points at a throwaway database,
    # so this autouse fixture can never delete rows from a real database.
    ratelimit_module.reset_rate_limits_for_tests(shared=False)
    # M66 adds a separate per-process fallback bucket store; clear it too.
    from app import rate_limiter as rate_limiter_module

    rate_limiter_module.reset_for_tests(shared=False)
    yield
    for k, v in snapshot.items():
        _set(k, v)
    providers_module.reset_registry_for_tests()
    ratelimit_module.reset_rate_limits_for_tests(shared=False)
    rate_limiter_module.reset_for_tests(shared=False)


@pytest.fixture()
def set_setting():
    return _set


@pytest.fixture()
def make_provider():
    """Install a simulated provider with a given failure mode and activate it."""

    def _make(fail_mode=None, delta_applied=None, key="simulated_test"):
        provider = providers_module.SimulatedProvider(
            fail_mode=fail_mode, base_latency_ms=0, delta_applied=delta_applied
        )
        provider.key = key
        providers_module.register(provider)
        _set("active_provider", key)
        return provider

    return _make


@pytest.fixture()
def api_keys(session):
    """Issue one key per role and return ``{role: key}``."""

    def _make():
        return {
            "viewer": make_client(session, "test-viewer", Role.VIEWER),
            "operator": make_client(session, "test-operator", Role.OPERATOR),
            "admin": make_client(session, "test-admin", Role.ADMIN),
        }

    return _make


@pytest.fixture()
def admin_creds():
    """HTTP Basic credentials for the admin panel."""
    return ("admin", "test-admin-password")


@pytest.fixture()
def admin_session(client):
    """Log in to the panel and return ``(client, csrf_token)``.

    Exercises the real cookie-login path, including CSRF token derivation.
    """
    from app.sessions import SESSION_COOKIE, csrf_token

    r = client.post(
        "/admin/login",
        data={"username": "admin", "password": "test-admin-password"},
        follow_redirects=False,
    )
    assert r.status_code == 303, r.text
    token = client.cookies.get(SESSION_COOKIE)
    assert token
    return client, csrf_token(token)
