"""Tests for the LIKE VERIFICATION ENGINE.

The engine's whole purpose is honesty about uncertainty, so these tests are
mostly about what it *refuses* to claim. A passing suite here means the system
cannot be talked into reporting a delivery it did not measure.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.verification import (
    INDEPENDENT_SOURCES,
    LikeVerificationEngine,
    Observation,
    ObservationSource,
    ObservationValidity,
    VerificationPolicy,
    VerificationVerdict,
)

NOW = dt.datetime(2026, 10, 27, 12, 0, 0, tzinfo=dt.timezone.utc)


def obs(likes, source, *, seconds_ago=0, uid="100000001", region="BR", partial=False):
    return Observation(
        uid=uid,
        region=region,
        likes=likes,
        source=source,
        observed_at=NOW - dt.timedelta(seconds=seconds_ago),
        partial=partial,
    )


# --------------------------------------------------------------------------- #
# Scenario 1: no source available -> unverified, never an invented confirmation
# --------------------------------------------------------------------------- #
def test_missing_observations_are_unverified_not_confirmed():
    engine = LikeVerificationEngine()
    result = engine.compare(None, None, now=NOW)
    assert result.verdict is VerificationVerdict.NO_VERIFICABLE
    assert result.confirmed is False
    assert result.delta is None


def test_missing_after_observation_is_unverified():
    engine = LikeVerificationEngine()
    result = engine.compare(obs(100, ObservationSource.PROFILE_READ), None)
    assert result.verdict is VerificationVerdict.NO_VERIFICABLE
    assert result.confirmed is False


# --------------------------------------------------------------------------- #
# Scenario 2: a provider's own reading never confirms
# --------------------------------------------------------------------------- #
def test_provider_dispatch_source_cannot_confirm_even_with_a_real_increase():
    engine = LikeVerificationEngine()
    result = engine.compare(
        obs(100, ObservationSource.PROVIDER_DISPATCH, seconds_ago=60),
        obs(200, ObservationSource.PROVIDER_DISPATCH), now=NOW)
    assert result.verdict is VerificationVerdict.INCONCLUSO
    assert result.confirmed is False
    assert any("no es verificacion independiente" in r for r in result.reasons)


def test_provider_self_report_is_not_an_independent_source():
    assert ObservationSource.PROVIDER_DISPATCH not in INDEPENDENT_SOURCES
    assert ObservationSource.SIMULATED not in INDEPENDENT_SOURCES


# --------------------------------------------------------------------------- #
# Scenario 3: two independent readings showing an increase DO confirm
# --------------------------------------------------------------------------- #
def test_two_independent_readings_confirm_a_measured_increase():
    engine = LikeVerificationEngine()
    result = engine.compare(
        obs(1000, ObservationSource.PROFILE_READ, seconds_ago=120),
        obs(1100, ObservationSource.PROFILE_READ), now=NOW)
    assert result.verdict is VerificationVerdict.CONFIRMADO
    assert result.confirmed is True
    assert result.delta == 100


def test_manual_reading_counts_as_independent():
    engine = LikeVerificationEngine()
    result = engine.compare(
        obs(500, ObservationSource.MANUAL, seconds_ago=60),
        obs(520, ObservationSource.MANUAL), now=NOW)
    assert result.confirmed is True


# --------------------------------------------------------------------------- #
# Scenario 4: stale data
# --------------------------------------------------------------------------- #
def test_stale_baseline_blocks_confirmation():
    engine = LikeVerificationEngine(VerificationPolicy(max_baseline_age_seconds=300))
    result = engine.compare(
        obs(1000, ObservationSource.PROFILE_READ, seconds_ago=7200),
        obs(1100, ObservationSource.PROFILE_READ), now=NOW)
    assert result.confirmed is False
    assert result.verdict is VerificationVerdict.INCONCLUSO


def test_assess_flags_an_old_observation_as_obsoleta():
    engine = LikeVerificationEngine(VerificationPolicy(max_baseline_age_seconds=60))
    assessed = engine.assess(
        obs(1000, ObservationSource.PROFILE_READ, seconds_ago=600), now=NOW
    )
    assert assessed.validity is ObservationValidity.OBSOLETA


# --------------------------------------------------------------------------- #
# Scenario 5: impossible jumps / inconsistencies
# --------------------------------------------------------------------------- #
def test_implausible_jump_is_flagged_and_blocks_confirmation():
    engine = LikeVerificationEngine(VerificationPolicy(max_plausible_jump=1000))
    result = engine.compare(
        obs(10, ObservationSource.PROFILE_READ, seconds_ago=60),
        obs(999_999, ObservationSource.PROFILE_READ), now=NOW)
    assert result.confirmed is False
    assert result.verdict is VerificationVerdict.INCONCLUSO


def test_negative_counter_is_inconsistent():
    engine = LikeVerificationEngine()
    assessed = engine.assess(
        Observation(uid="1", region="BR", likes=-5, source=ObservationSource.PROFILE_READ),
        now=NOW,
    )
    assert assessed.validity is ObservationValidity.INCONSISTENTE


def test_partial_response_is_flagged_and_blocks_confirmation():
    engine = LikeVerificationEngine()
    result = engine.compare(
        obs(100, ObservationSource.PROFILE_READ, seconds_ago=60),
        obs(150, ObservationSource.PROFILE_READ, partial=True), now=NOW)
    assert result.confirmed is False
    assert result.verdict is VerificationVerdict.INCONCLUSO


# --------------------------------------------------------------------------- #
# Scenario 6: counter decrease
# --------------------------------------------------------------------------- #
def test_counter_decrease_is_reported_as_desconso_not_confirmed():
    engine = LikeVerificationEngine()
    result = engine.compare(
        obs(500, ObservationSource.PROFILE_READ, seconds_ago=60),
        obs(400, ObservationSource.PROFILE_READ), now=NOW)
    assert result.verdict is VerificationVerdict.DESCENSO
    assert result.confirmed is False
    assert result.delta == -100


def test_no_change_is_sin_cambio():
    engine = LikeVerificationEngine()
    result = engine.compare(
        obs(500, ObservationSource.PROFILE_READ, seconds_ago=60),
        obs(500, ObservationSource.PROFILE_READ), now=NOW)
    assert result.verdict is VerificationVerdict.SIN_CAMBIO
    assert result.confirmed is False


# --------------------------------------------------------------------------- #
# Scenario 7: mismatched UIDs must not be compared
# --------------------------------------------------------------------------- #
def test_different_uids_are_not_comparable():
    engine = LikeVerificationEngine()
    result = engine.compare(
        obs(100, ObservationSource.PROFILE_READ, uid="111111"),
        obs(200, ObservationSource.PROFILE_READ, uid="222222"), now=NOW)
    assert result.verdict is VerificationVerdict.NO_VERIFICABLE
    assert result.confirmed is False


# --------------------------------------------------------------------------- #
# Scenario 8: an increase is never auto-attributed when evidence is mixed
# --------------------------------------------------------------------------- #
def test_one_independent_and_one_provider_reading_is_inconclusive():
    engine = LikeVerificationEngine()
    result = engine.compare(
        obs(100, ObservationSource.PROFILE_READ, seconds_ago=60),
        obs(200, ObservationSource.PROVIDER_DISPATCH), now=NOW)
    assert result.confirmed is False
    assert result.verdict is VerificationVerdict.INCONCLUSO


def test_result_serialisation_is_stable():
    engine = LikeVerificationEngine()
    payload = engine.compare(
        obs(10, ObservationSource.PROFILE_READ, seconds_ago=30),
        obs(20, ObservationSource.PROFILE_READ), now=NOW).to_dict()
    assert set(payload) == {"verdict", "confirmed", "delta", "before", "after", "reasons"}
    assert payload["confirmed"] is True
