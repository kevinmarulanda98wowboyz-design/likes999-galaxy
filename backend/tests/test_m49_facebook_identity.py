"""Mission 49: Facebook linkage vs Free Fire identity.

The mission's central question: does a Facebook login/link say anything about a
Free Fire account? The audited public evidence says no -- the game's own profile
response exposes only ``BasicInfo{UID, PlayerNickname, Likes}`` and carries no
social account id. These tests pin the two rules that follow:

1. A linked social account id is *not* a Free Fire UID (different issuers), so a
   reading whose reported identity belongs to another issuer is refused.
2. A source that claims real data must report a verifiable Free Fire identity;
   without it the reading is not confirmable (fail closed).

And the operator-facing honesty rule: a successful login/link is never evidence
of a like operation.
"""

from __future__ import annotations

import datetime as dt

from app.counter_source import observe_counter
from app.operation_verification import OperationOutcome, classify_operation_result
from app.player_profile import (
    Field,
    FieldStatus,
    PlayerProfile,
    ProfileFetch,
    ProfileFetchStatus,
)
from app.profile_source import parse_documented_profile
from app.verification import Observation, ObservationSource

NOW = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)


def _fetch(*, reported_uid, issuer, likes=1000, uid="100000001", region="BR"):
    p = PlayerProfile(uid=uid, source="real-http")
    p.reported_uid = reported_uid
    p.reported_uid_issuer = issuer
    p.region = Field(region, FieldStatus.DISPONIBLE)
    p.likes = Field(likes, FieldStatus.DISPONIBLE)
    return ProfileFetch(uid=uid, status=ProfileFetchStatus.COMPLETA, profile=p, region=region)


# --------------------------------------------------------------------------- #
# The parser records the issuer, and the game's own id wins
# --------------------------------------------------------------------------- #
def test_free_fire_account_id_is_recorded_with_its_issuer():
    payload = {"basicInfo": {"accountId": "100000001", "region": "BR", "liked": 5000}}
    fetch = parse_documented_profile("100000001", payload, source_key="real-http", region_hint="BR")
    assert fetch.profile.reported_uid == "100000001"
    assert fetch.profile.reported_uid_issuer == "free_fire"


def test_social_only_payload_is_labelled_with_the_social_issuer():
    payload = {
        "basicInfo": {"region": "BR", "liked": 5000},
        "socialInfo": {"facebookId": "5551234567"},
    }
    fetch = parse_documented_profile("100000001", payload, source_key="real-http", region_hint="BR")
    assert fetch.profile.reported_uid == "5551234567"
    assert fetch.profile.reported_uid_issuer == "facebook"


def test_game_id_wins_over_social_id_when_both_present():
    payload = {
        "basicInfo": {"accountId": "100000001", "region": "BR", "liked": 5000},
        "socialInfo": {"facebookId": "5551234567"},
    }
    fetch = parse_documented_profile("100000001", payload, source_key="real-http", region_hint="BR")
    assert fetch.profile.reported_uid == "100000001"
    assert fetch.profile.reported_uid_issuer == "free_fire"


def test_no_identity_leaves_both_fields_empty():
    payload = {"basicInfo": {"region": "BR", "liked": 5000}}
    fetch = parse_documented_profile("100000001", payload, source_key="real-http", region_hint="BR")
    assert fetch.profile.reported_uid == ""
    assert fetch.profile.reported_uid_issuer == ""


# --------------------------------------------------------------------------- #
# A Facebook identity can never stand in for a Free Fire UID
# --------------------------------------------------------------------------- #
def test_facebook_identity_is_refused_for_a_free_fire_uid():
    fetch = _fetch(reported_uid="5551234567", issuer="facebook")
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is False
    assert cand.to_observation() is None
    assert "emisor" in cand.reason.lower()


def test_facebook_id_equal_to_uid_is_still_refused_by_issuer():
    # Even if the numbers happened to match, a Facebook id is not a game uid.
    fetch = _fetch(reported_uid="100000001", issuer="facebook")
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is False
    assert "emisor" in cand.reason.lower()


# --------------------------------------------------------------------------- #
# A real source must report a verifiable Free Fire identity (fail closed)
# --------------------------------------------------------------------------- #
def test_real_source_without_reported_identity_is_not_confirmable():
    fetch = _fetch(reported_uid="", issuer="")
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is False
    assert cand.to_observation() is None
    assert "identidad" in cand.reason.lower()


def test_real_source_with_matching_identity_is_confirmable():
    fetch = _fetch(reported_uid="100000001", issuer="free_fire")
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is True
    assert cand.likes == 1000


def test_real_source_with_other_free_fire_uid_is_refused():
    fetch = _fetch(reported_uid="999999999", issuer="free_fire")
    cand = observe_counter(fetch, uid="100000001", region="BR")
    assert cand.eligible_for_confirmation is False
    assert "otro UID" in cand.reason


# --------------------------------------------------------------------------- #
# A successful login/link is never evidence of a like operation
# --------------------------------------------------------------------------- #
def test_linked_identity_alone_never_confirms_a_like_operation():
    # The only "evidence" is a profile that now carries a linked facebook id and
    # an unchanged counter: linking is not a delivery.
    before = Observation(
        uid="100000001", region="BR", likes=1000,
        source=ObservationSource.PROFILE_READ, observed_at=NOW - dt.timedelta(seconds=30),
    )
    after = Observation(
        uid="100000001", region="BR", likes=1000,
        source=ObservationSource.PROFILE_READ, observed_at=NOW,
    )
    result = classify_operation_result(before, after, now=NOW)
    assert result.outcome is OperationOutcome.SIN_CAMBIO
    assert result.causal is False


def test_identity_verification_does_not_produce_a_delta():
    # Recording a verified identity is not a like delivery: no counter movement.
    fetch = _fetch(reported_uid="100000001", issuer="free_fire", likes=1000)
    cand = observe_counter(fetch, uid="100000001", region="BR")
    obs = cand.to_observation()
    assert obs is not None
    assert obs.likes == 1000  # the counter, unchanged; identity adds no likes
