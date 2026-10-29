"""Mission 46: the read-only counter bridge and its honesty rules.

The bridge turns an independent profile read into a stored observation. These
tests pin the rules that keep a reading honest: a sample source can never
confirm, a missing counter is never 0, and a complete read from a real source
is the only thing eligible for confirmation.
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
from app.verification import (
    LikeVerificationEngine,
    ObservationSource,
    VerificationVerdict,
)


def _fetch(likes, *, status=ProfileFetchStatus.COMPLETA, region="BR", source="real-http"):
    profile = PlayerProfile(uid="100000001", source=source)
    # A real source reports which account it answered about; without it the
    # reading is not confirmable (M49).
    profile.reported_uid = "100000001"
    profile.reported_uid_issuer = "free_fire"
    profile.region = Field(region, FieldStatus.DISPONIBLE)
    profile.likes = likes
    return ProfileFetch(
        uid="100000001", status=status, profile=profile, region=region
    )


# --------------------------------------------------------------------------- #
# 1. The happy path: a real, complete read is eligible
# --------------------------------------------------------------------------- #
def test_complete_real_read_is_eligible():
    fetch = _fetch(Field(1234, FieldStatus.DISPONIBLE))
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is True
    assert cand.likes == 1234
    assert cand.source == ObservationSource.PROFILE_READ.value
    obs = cand.to_observation()
    assert obs is not None and obs.is_independent


# --------------------------------------------------------------------------- #
# 2. A sample/offline source can never confirm
# --------------------------------------------------------------------------- #
def test_sample_source_is_not_eligible_even_with_a_value():
    fetch = _fetch(Field(1234, FieldStatus.DISPONIBLE), source="offline-sample:1.0.0")
    cand = observe_counter(fetch, uid="100000001", region="BR", returns_real_data=False)
    assert cand.eligible_for_confirmation is False
    assert cand.likes == 1234  # the value is reported, but it cannot confirm
    assert "muestra" in cand.reason.lower() or "offline" in cand.reason.lower()


# --------------------------------------------------------------------------- #
# 3. A missing counter is never 0
# --------------------------------------------------------------------------- #
def test_missing_counter_is_none_and_ineligible():
    fetch = _fetch(Field(None, FieldStatus.AUSENTE))
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.likes is None
    assert cand.eligible_for_confirmation is False
    assert cand.to_observation() is None


def test_private_counter_is_ineligible():
    fetch = _fetch(Field(None, FieldStatus.PRIVADO))
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.likes is None
    assert cand.eligible_for_confirmation is False


# --------------------------------------------------------------------------- #
# 4. Non-integer / negative values are refused
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bad", ["1234", 12.5, True, -5])
def test_non_integer_counter_is_ineligible(bad):
    fetch = _fetch(Field(bad, FieldStatus.DISPONIBLE))
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is False
    assert cand.likes is None


# --------------------------------------------------------------------------- #
# 5. Not-found / error fetches are refused
# --------------------------------------------------------------------------- #
def test_not_found_fetch_is_ineligible():
    fetch = ProfileFetch(uid="1", status=ProfileFetchStatus.NO_ENCONTRADO)
    cand = observe_counter(fetch, uid="1", region="BR")
    assert cand.eligible_for_confirmation is False
    assert cand.likes is None


def test_partial_profile_still_yields_a_complete_counter_reading():
    # A partial *profile* (other sections missing) does not make the counter
    # value itself partial: the counter field is ``disponible``. The reading is
    # eligible, and the profile-level partialness is recorded separately.
    fetch = _fetch(Field(10, FieldStatus.DISPONIBLE), status=ProfileFetchStatus.PARCIAL)
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is True
    assert cand.partial is False
    assert cand.fetch_partial is True
    assert cand.to_observation().partial is False


# --------------------------------------------------------------------------- #
# 6. End to end: the bridge feeds the engine a confirmable pair
# --------------------------------------------------------------------------- #
def test_two_bridged_reads_confirm_an_increase():
    now = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    before = observe_counter(
        _fetch(Field(1000, FieldStatus.DISPONIBLE)),
        uid="100000001",
        region="BR",
        now=now - dt.timedelta(seconds=30),
    ).to_observation()
    after = observe_counter(
        _fetch(Field(1050, FieldStatus.DISPONIBLE)),
        uid="100000001",
        region="BR",
        now=now,
    ).to_observation()
    result = LikeVerificationEngine().compare(before, after, now=now)
    assert result.verdict is VerificationVerdict.CONFIRMADO
    assert result.confirmed is True
    assert result.delta == 50


def test_a_sample_reading_never_confirms_through_the_engine():
    now = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    # Even if the sample values increased, the bridge marks them ineligible, so
    # no observation is produced and the engine cannot confirm.
    before = observe_counter(
        _fetch(Field(1000, FieldStatus.DISPONIBLE), source="offline-sample:1"),
        uid="100000001",
        region="BR",
        returns_real_data=False,
        now=now - dt.timedelta(seconds=30),
    )
    after = observe_counter(
        _fetch(Field(1050, FieldStatus.DISPONIBLE), source="offline-sample:1"),
        uid="100000001",
        region="BR",
        returns_real_data=False,
        now=now,
    )
    assert before.to_observation() is None
    assert after.to_observation() is None
