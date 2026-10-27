"""Shared test fixtures.

Each test gets an isolated SQLite file so persistence can be asserted without
cross-test contamination.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db as db_module  # noqa: E402
from app import providers as providers_module  # noqa: E402
from app.config import settings  # noqa: E402


def _set(setting_name: str, value: object) -> None:
    """Override a field on the frozen settings singleton for one test."""
    object.__setattr__(settings, setting_name, value)


@pytest.fixture()
def temp_db(tmp_path):
    db_file = tmp_path / "test_likes999.db"
    db_module.reset_engine(f"sqlite:///{db_file}")
    db_module.init_db()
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
    ]
    snapshot = {k: getattr(settings, k) for k in keys}
    providers_module.reset_registry_for_tests()
    yield
    for k, v in snapshot.items():
        _set(k, v)
    providers_module.reset_registry_for_tests()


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
