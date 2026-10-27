"""Unit tests for the authentication/authorization primitives.

These complement ``test_api.py``: here we test the crypto and lookup logic in
isolation, including properties (pepper dependence, constant-time compare,
prefix parsing) that are hard to assert through HTTP alone.
"""

from __future__ import annotations

import pytest

from app import db as db_module
from app.config import settings
from app.db import ApiClient
from app.domain import Role, role_at_least, role_rank
from app.security import (
    generate_api_key,
    hash_api_key,
    hash_password,
    parse_key_prefix,
    verify_api_key,
    verify_password,
)

from conftest import TEST_PEPPER


class TestKeyGeneration:
    def test_key_shape(self):
        full, prefix, digest = generate_api_key()
        assert full.startswith("k999_")
        assert prefix in full
        assert len(digest) == 64

    def test_keys_are_unique(self):
        keys = {generate_api_key()[0] for _ in range(50)}
        assert len(keys) == 50

    def test_prefix_parsing(self):
        full, prefix, _ = generate_api_key()
        assert parse_key_prefix(full) == prefix

    def test_malformed_prefix_is_empty(self):
        assert parse_key_prefix("garbage") == ""
        assert parse_key_prefix("k999_onlyonepart") == ""

    def test_hash_is_deterministic_for_same_key(self):
        full, _, _ = generate_api_key()
        assert hash_api_key(full) == hash_api_key(full)

    def test_hash_depends_on_pepper(self):
        full, _, _ = generate_api_key()
        with_pepper = hash_api_key(full, pepper="pepper-a")
        other_pepper = hash_api_key(full, pepper="pepper-b")
        assert with_pepper != other_pepper

    def test_hash_does_not_contain_the_secret(self):
        full, _, digest = generate_api_key()
        secret_part = full.split("_", 2)[2]
        assert secret_part not in digest


class TestVerifyApiKey:
    def _add(self, session, name="c", role=Role.OPERATOR, active=True):
        full, prefix, digest = generate_api_key()
        session.add(
            ApiClient(
                name=name, role=role.value, key_prefix=prefix, key_hash=digest, active=active
            )
        )
        session.commit()
        return full

    def test_valid_key_returns_client(self, session):
        full = self._add(session)
        client = verify_api_key(session, full)
        assert client is not None
        assert client.name == "c"

    def test_wrong_secret_is_rejected(self, session):
        full = self._add(session)
        tampered = full[:-1] + ("a" if full[-1] != "a" else "b")
        assert verify_api_key(session, tampered) is None

    def test_unknown_prefix_is_rejected(self, session):
        self._add(session)
        assert verify_api_key(session, "k999_ffffffff_whatever") is None

    def test_inactive_client_is_rejected(self, session):
        full = self._add(session, active=False)
        assert verify_api_key(session, full) is None

    def test_revoked_client_is_rejected(self, session):
        import datetime as dt

        full = self._add(session)
        client = verify_api_key(session, full)
        client.revoked_at = dt.datetime.now(dt.timezone.utc)
        session.commit()
        assert verify_api_key(session, full) is None

    def test_empty_key_is_rejected(self, session):
        assert verify_api_key(session, "") is None

    def test_last_used_is_recorded(self, session):
        full = self._add(session)
        assert verify_api_key(session, full).last_used_at is not None


class TestPasswordHashing:
    def test_roundtrip(self):
        stored = hash_password("s3cret-password")
        assert verify_password("s3cret-password", stored) is True

    def test_wrong_password_fails(self):
        stored = hash_password("s3cret-password")
        assert verify_password("wrong", stored) is False

    def test_hash_format(self):
        stored = hash_password("x")
        assert stored.startswith("pbkdf2_sha256$")
        assert len(stored.split("$")) == 4

    def test_plaintext_is_not_recoverable_from_the_hash(self):
        # A short password could appear by chance inside base64, so use one long
        # enough that a substring match would be a real defect.
        password = "correct-horse-battery-staple-999"
        stored = hash_password(password)
        assert password not in stored

    def test_salt_makes_hashes_differ(self):
        assert hash_password("same") != hash_password("same")

    def test_plaintext_fallback_still_works_for_dev(self):
        assert verify_password("plain", "plain") is True
        assert verify_password("nope", "plain") is False

    def test_empty_stored_never_matches(self):
        assert verify_password("anything", "") is False

    def test_corrupt_hash_is_rejected_not_crashed(self):
        assert verify_password("x", "pbkdf2_sha256$notanumber$bad$bad") is False


class TestRoleOrdering:
    def test_rank_order(self):
        assert role_rank("admin") > role_rank("operator") > role_rank("viewer")

    def test_unknown_role_ranks_lowest(self):
        assert role_rank("hacker") == 0

    @pytest.mark.parametrize(
        "role,minimum,expected",
        [
            ("admin", Role.VIEWER, True),
            ("admin", Role.ADMIN, True),
            ("operator", Role.VIEWER, True),
            ("operator", Role.OPERATOR, True),
            ("operator", Role.ADMIN, False),
            ("viewer", Role.OPERATOR, False),
            ("viewer", Role.VIEWER, True),
            ("bogus", Role.VIEWER, False),
        ],
    )
    def test_role_at_least(self, role, minimum, expected):
        assert role_at_least(role, minimum) is expected


class TestBootstrap:
    def test_bootstrap_creates_admin_when_configured(self, session, set_setting):
        from app.security import ensure_bootstrap_admin

        set_setting("bootstrap_api_key", "k999_beef_custom-bootstrap-key-value")
        created = ensure_bootstrap_admin(session)
        assert created is not None
        client = verify_api_key(session, created)
        assert client is not None
        assert client.role == "admin"

    def test_bootstrap_is_noop_when_clients_exist(self, session, set_setting):
        from app.security import ensure_bootstrap_admin

        set_setting("bootstrap_api_key", "k999_beef_custom-bootstrap-key-value")
        ensure_bootstrap_admin(session)
        assert ensure_bootstrap_admin(session) is None

    def test_bootstrap_does_nothing_without_key(self, session):
        from app.security import ensure_bootstrap_admin

        assert ensure_bootstrap_admin(session) is None


class TestProductionConfigValidation:
    def test_dev_has_no_problems(self, set_setting):
        set_setting("environment", "dev")
        assert settings.validate_for_environment() == []

    def test_production_requires_pepper(self, set_setting):
        set_setting("environment", "production")
        set_setting("api_key_pepper", "")
        problems = settings.validate_for_environment()
        assert any("PEPPER" in p for p in problems)

    def test_production_requires_admin_credentials(self, set_setting):
        set_setting("environment", "production")
        set_setting("api_key_pepper", TEST_PEPPER)
        set_setting("admin_password", "")
        set_setting("admin_password_hash", "")
        problems = settings.validate_for_environment()
        assert any("ADMIN_PASSWORD" in p for p in problems)

    def test_production_ok_with_required_settings(self, set_setting):
        set_setting("environment", "production")
        set_setting("api_key_pepper", TEST_PEPPER)
        set_setting("admin_password_hash", hash_password("x"))
        # Production now also requires a stable session secret and Secure cookies.
        set_setting("session_secret", "s" * 48)
        set_setting("session_cookie_secure", True)
        assert settings.validate_for_environment() == []

    def test_production_requires_a_session_secret(self, set_setting):
        set_setting("environment", "production")
        set_setting("api_key_pepper", TEST_PEPPER)
        set_setting("admin_password_hash", hash_password("x"))
        set_setting("session_secret", "")
        problems = settings.validate_for_environment()
        assert any("SESSION_SECRET" in p for p in problems)

    def test_production_requires_secure_session_cookie(self, set_setting):
        set_setting("environment", "production")
        set_setting("api_key_pepper", TEST_PEPPER)
        set_setting("admin_password_hash", hash_password("x"))
        set_setting("session_secret", "s" * 48)
        set_setting("session_cookie_secure", False)
        problems = settings.validate_for_environment()
        assert any("COOKIE_SECURE" in p for p in problems)
