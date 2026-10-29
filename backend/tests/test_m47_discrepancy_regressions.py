"""Mission 47: regression tests for the discrepancies found by the deep hunt.

Each test reproduces a defect that was *demonstrated* on the pre-fix code, so a
passing suite here means the defect cannot come back. The defects were about the
verifier accepting readings it should refuse:

* D1/D14  identity: a service answering about a *different* account, or a parser
          that overwrote the requested uid so the mismatch was invisible.
* D2/D4   region: comparing a BR counter with a US counter of the same uid.
* D6/D12  ordering: a "before" read *after* the "after".
* D10     freshness: a cached/old profile timestamped as if it were fresh.

These are honesty defects: each one could make the engine report a delivery it
did not measure, which is exactly what the project must never do.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.counter_source import observe_counter
from app.player_profile import (
    Field,
    FieldStatus,
    PlayerProfile,
    ProfileFetch,
    ProfileFetchStatus,
)
from app.profile_source import parse_documented_profile
from app.verification import (
    LikeVerificationEngine,
    Observation,
    ObservationSource,
    ObservationValidity,
    VerificationVerdict,
)

NOW = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)


def _profile(*, likes, uid="100000001", region="BR", fetched_at=None, reported_uid="100000001"):
    p = PlayerProfile(uid=uid, source="real-http", fetched_at=fetched_at)
    p.reported_uid = reported_uid
    p.reported_uid_issuer = "free_fire" if reported_uid else ""
    p.region = Field(region, FieldStatus.DISPONIBLE)
    p.likes = Field(likes, FieldStatus.DISPONIBLE)
    return p


def _fetch(profile, *, uid="100000001", region="BR", status=ProfileFetchStatus.COMPLETA):
    return ProfileFetch(uid=uid, status=status, profile=profile, region=region)


def _obs(likes, *, region="BR", uid="1", seconds_ago=0, source=ObservationSource.PROFILE_READ):
    return Observation(
        uid=uid,
        region=region,
        likes=likes,
        source=source,
        observed_at=NOW - dt.timedelta(seconds=seconds_ago),
    )


# --------------------------------------------------------------------------- #
# D14 — the parser must preserve the service-reported account id
# --------------------------------------------------------------------------- #
def test_parser_preserves_reported_account_id():
    payload = {"basicInfo": {"accountId": "999999999", "region": "BR", "liked": 5000}}
    fetch = parse_documented_profile(
        "100000001", payload, source_key="real-http", region_hint="BR"
    )
    assert fetch.profile is not None
    # Before the fix this was silently "100000001" (the requested uid).
    assert fetch.profile.reported_uid == "999999999"


def test_parser_without_account_id_leaves_reported_uid_empty():
    payload = {"basicInfo": {"region": "BR", "liked": 5000}}
    fetch = parse_documented_profile(
        "100000001", payload, source_key="real-http", region_hint="BR"
    )
    assert fetch.profile.reported_uid == ""


# --------------------------------------------------------------------------- #
# D1 — a profile about another account is refused
# --------------------------------------------------------------------------- #
def test_profile_of_another_uid_is_refused():
    payload = {"basicInfo": {"accountId": "999999999", "region": "BR", "liked": 5000}}
    fetch = parse_documented_profile(
        "100000001", payload, source_key="real-http", region_hint="BR"
    )
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is False
    assert cand.to_observation() is None
    assert "otro UID" in cand.reason


def test_matching_reported_uid_is_accepted():
    payload = {"basicInfo": {"accountId": "100000001", "region": "BR", "liked": 5000}}
    fetch = parse_documented_profile(
        "100000001", payload, source_key="real-http", region_hint="BR"
    )
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is True
    assert cand.likes == 5000


# --------------------------------------------------------------------------- #
# D2 — the profile's own region is authoritative; a mismatch is surfaced
# --------------------------------------------------------------------------- #
def test_profile_region_is_authoritative_over_requested():
    fetch = _fetch(_profile(likes=1000, region="US"), region="BR")
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.region == "US"  # not the requested BR
    assert cand.region_mismatch is True
    assert cand.requested_region == "BR"


def test_matching_region_has_no_mismatch_flag():
    fetch = _fetch(_profile(likes=1000, region="BR"), region="BR")
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.region == "BR"
    assert cand.region_mismatch is False


# --------------------------------------------------------------------------- #
# D4 — the engine refuses to compare two different regions
# --------------------------------------------------------------------------- #
def test_engine_refuses_cross_region_comparison():
    result = LikeVerificationEngine().compare(
        _obs(100, region="BR", seconds_ago=10),
        _obs(200, region="US"),
        now=NOW,
    )
    assert result.verdict is VerificationVerdict.NO_VERIFICABLE
    assert result.confirmed is False


def test_engine_refuses_empty_vs_filled_region():
    result = LikeVerificationEngine().compare(
        _obs(100, region="", seconds_ago=10),
        _obs(200, region="BR"),
        now=NOW,
    )
    assert result.verdict is VerificationVerdict.NO_VERIFICABLE


# --------------------------------------------------------------------------- #
# D6/D12 — an out-of-order pair is not comparable
# --------------------------------------------------------------------------- #
def test_engine_refuses_out_of_order_pair():
    result = LikeVerificationEngine().compare(
        _obs(100, seconds_ago=0),
        _obs(200, seconds_ago=30),
        now=NOW,
    )
    assert result.verdict is VerificationVerdict.NO_VERIFICABLE
    assert result.confirmed is False


def test_engine_refuses_future_before_past_after():
    result = LikeVerificationEngine().compare(
        _obs(100, seconds_ago=-3600),
        _obs(200, seconds_ago=0),
        now=NOW,
    )
    assert result.verdict is VerificationVerdict.NO_VERIFICABLE


# --------------------------------------------------------------------------- #
# D10 — freshness comes from when the profile was read, not when we parsed it
# --------------------------------------------------------------------------- #
def test_reading_is_timestamped_with_the_fetch_time_not_the_parse_time():
    old = NOW - dt.timedelta(hours=2)
    fetch = _fetch(_profile(likes=1000, fetched_at=old))
    cand = observe_counter(fetch, uid="100000001", region="BR", now=NOW)
    assert cand.observed_at == old


def test_stale_cached_profile_cannot_confirm():
    old = NOW - dt.timedelta(hours=2)  # older than the 3600s baseline window
    engine = LikeVerificationEngine()
    before = observe_counter(
        _fetch(_profile(likes=1000, fetched_at=old)),
        uid="100000001",
        region="BR",
        now=NOW - dt.timedelta(seconds=10),
    ).to_observation()
    after = observe_counter(
        _fetch(_profile(likes=1050, fetched_at=old)),
        uid="100000001",
        region="BR",
        now=NOW,
    ).to_observation()
    assert engine.assess(before, now=NOW).validity is ObservationValidity.OBSOLETA
    result = engine.compare(before, after, now=NOW)
    assert result.confirmed is False
    assert result.verdict is VerificationVerdict.INCONCLUSO


def test_fresh_profile_without_timestamp_falls_back_to_parse_time():
    fetch = _fetch(_profile(likes=1000, fetched_at=None))
    cand = observe_counter(fetch, uid="100000001", region="BR", now=NOW)
    assert cand.observed_at == NOW


# --------------------------------------------------------------------------- #
# The good path still works after the fixes
# --------------------------------------------------------------------------- #
def test_two_fresh_matching_reads_still_confirm():
    engine = LikeVerificationEngine()
    before = observe_counter(
        _fetch(_profile(likes=1000, fetched_at=NOW - dt.timedelta(seconds=30))),
        uid="100000001",
        region="BR",
        now=NOW - dt.timedelta(seconds=30),
    ).to_observation()
    after = observe_counter(
        _fetch(_profile(likes=1050, fetched_at=NOW)),
        uid="100000001",
        region="BR",
        now=NOW,
    ).to_observation()
    result = engine.compare(before, after, now=NOW)
    assert result.confirmed is True
    assert result.delta == 50
