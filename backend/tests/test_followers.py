"""Tests for FOLLOWER LAB.

These assert the privacy and consent invariants: no record without consent, no
region by inference, no duplicate, and a withdrawal that really erases.
"""

from __future__ import annotations

import pytest

from app.followers import (
    FollowerError,
    follower_events,
    get_follower,
    list_followers,
    record_observation,
    register_follower,
    set_state,
    stats,
    withdraw_consent,
)


def _register(session, uid="123456789", region="BR", **kw):
    return register_follower(session, uid=uid, region=region, consent=True, **kw)


# --------------------------------------------------------------------------- #
# Scenario 18: consent is mandatory
# --------------------------------------------------------------------------- #
def test_registration_without_consent_is_refused(session):
    with pytest.raises(FollowerError) as exc:
        register_follower(session, uid="123456789", region="BR", consent=False)
    assert exc.value.code == "consentimiento_requerido"


def test_consent_must_be_a_real_boolean(session):
    # Truthy strings are not consent.
    with pytest.raises(FollowerError) as exc:
        register_follower(session, uid="123456789", region="BR", consent="yes")
    assert exc.value.code == "consentimiento_requerido"


def test_registration_records_consent_timestamp(session):
    follower = _register(session)
    assert follower.consent_given is True
    assert follower.consent_at is not None
    assert follower.state == "active"


# --------------------------------------------------------------------------- #
# Scenario 1/2: uid and region validation
# --------------------------------------------------------------------------- #
def test_invalid_uid_is_refused(session):
    with pytest.raises(FollowerError) as exc:
        register_follower(session, uid="abc-def", region="BR", consent=True)
    assert exc.value.code == "uid_invalido"


def test_unsupported_region_is_refused(session):
    with pytest.raises(FollowerError) as exc:
        register_follower(session, uid="123456789", region="MARS", consent=True)
    assert exc.value.code == "region_no_soportada"


def test_region_is_never_inferred_when_missing(session):
    with pytest.raises(FollowerError) as exc:
        register_follower(session, uid="123456789", region="", consent=True)
    assert exc.value.code == "region_requerida"


def test_declared_region_is_stored_but_verified_stays_empty(session):
    follower = _register(session, region="BR")
    assert follower.declared_region == "BR"
    # A declaration is not a verification.
    assert follower.verified_region == ""


# --------------------------------------------------------------------------- #
# Scenario 13: duplicates
# --------------------------------------------------------------------------- #
def test_duplicate_uid_and_region_is_refused(session):
    _register(session)
    with pytest.raises(FollowerError) as exc:
        _register(session)
    assert exc.value.code == "seguidor_duplicado"


def test_same_uid_different_region_is_allowed(session):
    _register(session, region="BR")
    other = _register(session, region="SAC")
    assert other.declared_region == "SAC"


def test_after_withdrawal_the_uid_can_register_again(session):
    follower = _register(session)
    withdraw_consent(session, follower)
    # The erased record must not block a fresh registration.
    again = _register(session)
    assert again.state == "active"


# --------------------------------------------------------------------------- #
# Scenario 18: withdrawal erases
# --------------------------------------------------------------------------- #
def test_withdrawal_clears_data_and_hides_the_record(session):
    follower = _register(session, nickname="Alguien")
    fid = follower.id
    withdraw_consent(session, follower)
    assert follower.state == "deleted"
    assert follower.consent_given is False
    assert follower.consent_at is None
    assert follower.nickname == ""

    page = list_followers(session)
    assert all(item.id != fid for item in page.items)


def test_withdrawal_is_auditable(session):
    follower = _register(session)
    withdraw_consent(session, follower)
    kinds = [e.kind for e in follower_events(session, follower.id)]
    assert "consentimiento_retirado" in kinds


def test_deleted_record_cannot_be_reactivated(session):
    follower = _register(session)
    withdraw_consent(session, follower)
    with pytest.raises(FollowerError) as exc:
        set_state(session, follower, "active")
    assert exc.value.code == "seguidor_eliminado"


# --------------------------------------------------------------------------- #
# State management
# --------------------------------------------------------------------------- #
def test_pause_and_resume(session):
    follower = _register(session)
    set_state(session, follower, "paused")
    assert follower.state == "paused"
    set_state(session, follower, "active")
    assert follower.state == "active"


def test_invalid_state_is_refused(session):
    follower = _register(session)
    with pytest.raises(FollowerError) as exc:
        set_state(session, follower, "exploded")
    assert exc.value.code == "estado_invalido"


# --------------------------------------------------------------------------- #
# Observations require a source
# --------------------------------------------------------------------------- #
def test_observation_requires_a_source(session):
    follower = _register(session)
    with pytest.raises(FollowerError) as exc:
        record_observation(session, follower, likes=100, source="")
    assert exc.value.code == "fuente_requerida"


def test_observation_rejects_a_negative_counter(session):
    follower = _register(session)
    with pytest.raises(FollowerError) as exc:
        record_observation(session, follower, likes=-1, source="profile_read")
    assert exc.value.code == "contador_invalido"


def test_observation_is_recorded_with_its_source(session):
    follower = _register(session)
    record_observation(session, follower, likes=1234, source="profile_read")
    assert follower.last_likes == 1234
    assert follower.last_likes_source == "profile_read"
    assert follower.last_observed_at is not None


# --------------------------------------------------------------------------- #
# Pagination and limits
# --------------------------------------------------------------------------- #
def test_listing_is_paginated_and_capped(session):
    for i in range(5):
        _register(session, uid=f"1234567{i:02d}")
    page = list_followers(session, page=1, page_size=2)
    assert len(page.items) == 2
    assert page.total == 5
    assert page.to_dict()["pages"] == 3


def test_page_size_is_clamped_to_the_maximum(session):
    _register(session)
    page = list_followers(session, page=1, page_size=10_000)
    assert page.page_size == 100


def test_listing_filters_by_region(session):
    _register(session, uid="123456781", region="BR")
    _register(session, uid="123456782", region="SAC")
    page = list_followers(session, region="BR")
    assert page.total == 1
    assert page.items[0].declared_region == "BR"


def test_stats_excludes_deleted_from_active_count(session):
    follower = _register(session)
    _register(session, uid="123456780")
    withdraw_consent(session, follower)
    result = stats(session)
    assert result["active"] == 1
    assert result["deleted"] == 1
    assert "BR" in result["allowed_regions"]
