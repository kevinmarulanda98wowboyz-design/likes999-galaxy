"""Regression tests for the defects found in the Mission 2 audit.

Each test here failed (or would have failed) before its fix. They are grouped
by defect id so the link between finding and guard is explicit.

D1  The pipeline confirmed a delivery using a counter read from the same
    provider that dispatched, ignoring the gateway's ``can_confirm`` decision.
D2  Withdrawal left ``uid`` and ``declared_region`` in the row, contradicting
    its own docstring ("every data field is cleared").
D3  Concurrent registrations of the same (uid, region) created several rows:
    the dedup was a read-then-write with no database constraint behind it.
D4  ``idempotency_key`` was accepted by the schema and then silently dropped.
D5  The follower ``uid`` filter passed raw text to ``LIKE``, so ``%`` listed
    every record.
D6  An unregistered active provider raised ``ProviderError`` out of the
    endpoint as a 500 instead of a clean rejection.
"""

from __future__ import annotations

import concurrent.futures as cf

import pytest

from app import providers as providers_module
from app.domain import ProviderOutcome, VerificationOutcome
from app.followers import (
    FollowerError,
    list_followers,
    register_follower,
    withdraw_consent,
)
from app.providers import register, reset_registry_for_tests
from app.providers.capabilities import Capability, Package, ProviderCapabilities
from app.providers.simulated import SimulatedProvider
from app.service import submit_request


@pytest.fixture()
def client(temp_db, session, api_keys, set_setting):
    from fastapi.testclient import TestClient

    from app.main import app

    keys = api_keys()
    set_setting("active_provider", "simulated")
    c = TestClient(app)
    c.headers.update({"X-API-Key": keys["operator"]})
    return c


# --------------------------------------------------------------------------- #
# D1: confirmation must consult the gateway
# --------------------------------------------------------------------------- #
def _provider(key: str, *, independent: bool) -> SimulatedProvider:
    """A simulated provider with or without INDEPENDENT_VERIFICATION."""
    caps = {
        Capability.READ_COUNTER,
        Capability.DISPATCH,
        Capability.COST_ESTIMATE,
        Capability.PACKAGE_CATALOG,
    }
    if independent:
        caps.add(Capability.INDEPENDENT_VERIFICATION)

    class _P(SimulatedProvider):
        pass

    _P.key = key
    _P.capabilities = ProviderCapabilities(
        capabilities=frozenset(caps),
        regions=("BR", "SAC", "US", "NA"),
        packages=SimulatedProvider.capabilities.packages,
    )
    return _P(base_latency_ms=0)


def test_d1_self_reported_delta_cannot_confirm(session, set_setting, temp_db):
    """A provider whose only reader is itself must not produce 'confirmado'."""
    provider = _provider("no-indep", independent=False)
    reset_registry_for_tests()
    register(provider)
    set_setting("active_provider", "no-indep")
    set_setting("dry_run", False)

    result = submit_request(session, uid="123456789", region="BR", amount=50, force_dry_run=False)
    req = result.request
    # The counter did move (the adapter bumped it), so the delta is recorded...
    assert req.likes_added == 50
    # ...but it is not attributed, because the reader is the dispatcher.
    assert req.status == "no_confirmado"
    assert req.is_confirmed is False
    assert req.verification_outcome == VerificationOutcome.NO_INDEPENDIENTE.value


def test_d1_independent_provider_still_confirms(session, set_setting, temp_db):
    """The guard must not break the legitimate confirmation path."""
    provider = _provider("with-indep", independent=True)
    reset_registry_for_tests()
    register(provider)
    set_setting("active_provider", "with-indep")
    set_setting("dry_run", False)

    result = submit_request(session, uid="123456789", region="BR", amount=50, force_dry_run=False)
    assert result.request.status == "confirmado"
    assert result.request.is_confirmed is True


# --------------------------------------------------------------------------- #
# D2: withdrawal clears the identifying fields
# --------------------------------------------------------------------------- #
def test_d2_withdrawal_clears_uid_and_region(session):
    follower = register_follower(
        session, uid="987654321", region="BR", consent=True, nickname="Alguien"
    )
    withdraw_consent(session, follower)
    assert follower.uid == ""
    assert follower.declared_region == ""
    assert follower.nickname == ""
    assert follower.state == "deleted"


def test_d2_withdrawal_keeps_the_row_auditable(session):
    """Erasing the data must not erase the fact that a withdrawal happened."""
    from app.followers import follower_events

    follower = register_follower(session, uid="987654321", region="BR", consent=True)
    fid = follower.id
    withdraw_consent(session, follower)
    kinds = [e.kind for e in follower_events(session, fid)]
    assert "consentimiento_retirado" in kinds


def test_d2_two_withdrawals_do_not_collide(session):
    """Blanked rows share ('', '') so the partial index must exclude them."""
    a = register_follower(session, uid="111111111", region="BR", consent=True)
    b = register_follower(session, uid="222222222", region="BR", consent=True)
    withdraw_consent(session, a)
    withdraw_consent(session, b)  # must not raise a uniqueness error
    assert a.state == "deleted" and b.state == "deleted"


def test_d2_uid_can_register_again_after_withdrawal(session):
    follower = register_follower(session, uid="987654321", region="BR", consent=True)
    withdraw_consent(session, follower)
    again = register_follower(session, uid="987654321", region="BR", consent=True)
    assert again.state == "active"
    assert again.uid == "987654321"


# --------------------------------------------------------------------------- #
# D3: the duplicate check survives concurrency
# --------------------------------------------------------------------------- #
def test_d3_concurrent_registration_creates_one_row(session, temp_db):
    def attempt(_):
        from app import db as db_module

        s = db_module.SessionLocal()
        try:
            register_follower(s, uid="111222333", region="SAC", consent=True)
            return "ok"
        except FollowerError as exc:
            return exc.code
        finally:
            s.close()

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(8)))

    assert results.count("ok") == 1
    assert results.count("seguidor_duplicado") == 7

    from app import db as db_module

    rows = (
        db_module.SessionLocal()
        .query(db_module.Follower)
        .filter(db_module.Follower.uid == "111222333")
        .count()
    )
    assert rows == 1


def test_d3_unique_index_exists(temp_db):
    """The constraint is the actual fix; assert it is present."""
    from sqlalchemy import inspect

    from app import db as db_module

    indexes = {i["name"]: i for i in inspect(db_module._engine).get_indexes("followers")}
    assert "uq_followers_active_uid_region" in indexes
    assert indexes["uq_followers_active_uid_region"]["unique"] == 1


def test_d3_sequential_duplicate_still_rejected(session):
    register_follower(session, uid="111222333", region="BR", consent=True)
    with pytest.raises(FollowerError) as exc:
        register_follower(session, uid="111222333", region="BR", consent=True)
    assert exc.value.code == "seguidor_duplicado"


def test_d3_same_uid_different_region_allowed(session):
    register_follower(session, uid="111222333", region="BR", consent=True)
    other = register_follower(session, uid="111222333", region="SAC", consent=True)
    assert other.declared_region == "SAC"


# --------------------------------------------------------------------------- #
# D5: the uid filter cannot enumerate everything
# --------------------------------------------------------------------------- #
def test_d5_wildcard_filter_returns_nothing(session):
    register_follower(session, uid="777888999", region="US", consent=True)
    register_follower(session, uid="111222333", region="BR", consent=True)
    assert list_followers(session, uid="%").total == 0
    assert list_followers(session, uid="_").total == 0
    assert list_followers(session, uid="%%").total == 0


def test_d5_partial_digit_filter_still_works(session):
    register_follower(session, uid="777888999", region="US", consent=True)
    register_follower(session, uid="111222333", region="BR", consent=True)
    assert list_followers(session, uid="777").total == 1
    assert list_followers(session, uid="888999").total == 1
    # Non-digit noise is stripped rather than treated as a pattern.
    assert list_followers(session, uid="77a7").total == 1


# --------------------------------------------------------------------------- #
# D6: a misconfigured provider is a clean rejection, not a 500
# --------------------------------------------------------------------------- #
def test_d6_unregistered_provider_rejects_cleanly(session, set_setting, temp_db):
    reset_registry_for_tests()
    set_setting("active_provider", "no-existe")
    set_setting("dry_run", False)

    result = submit_request(session, uid="123456789", region="BR", amount=10, force_dry_run=False)
    assert result.accepted is False
    assert result.rejection_code == "proveedor_no_configurado"
    assert result.request.status == "rechazado"


def test_d6_unregistered_provider_endpoint_returns_4xx(client, set_setting):
    set_setting("active_provider", "no-existe")
    response = client.post("/api/requests", json={"uid": "123456789", "region": "BR", "amount": 10})
    assert response.status_code < 500
    body = response.json()
    assert body["accepted"] is False
    assert body["rejection_code"] == "proveedor_no_configurado"
    assert body["request"]["status"] == "rechazado"


# --------------------------------------------------------------------------- #
# D4: idempotency key is honoured or explicitly ignored
# --------------------------------------------------------------------------- #
def test_d4_repeated_idempotency_key_does_not_create_two_requests(session, set_setting, temp_db):
    """Two submits with the same key and payload must not both take effect."""
    set_setting("dedup_cooldown_seconds", 0)
    set_setting("dry_run", True)

    first = submit_request(
        session, uid="123456789", region="BR", amount=10,
        force_dry_run=True, idempotency_key="clave-1",
    )
    second = submit_request(
        session, uid="123456789", region="BR", amount=10,
        force_dry_run=True, idempotency_key="clave-1",
    )
    assert first.accepted is True
    assert second.accepted is False
    assert second.rejection_code == "idempotencia_duplicada"
    # The second call must return the original request, not a new row.
    assert second.request.id == first.request.id
