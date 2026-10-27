"""MISIÓN 3 — Participant registry + admin API foundation.

The twelve required cases, exercised through the real HTTP API and the real
service layer against temporary SQLite databases with synthetic data. No test
contacts a network, a real UID or a like provider.
"""

from __future__ import annotations

import concurrent.futures as cf

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app import ratelimit as ratelimit_module
from app.db import Follower, FollowerEvent
from app.followers import (
    FollowerError,
    purge_expired_deleted,
    register_follower,
    validate_uid,
    withdraw_consent,
)
from app.main import app
from app.providers.profile import (
    OfflineCatalogResolver,
    ProfileResolver,
    ProfileResult,
    ResolutionStatus,
)


@pytest.fixture()
def keys(api_keys):
    return api_keys()


def _client_for(keys, role: str) -> TestClient:
    c = TestClient(app)
    c.headers.update({"X-API-Key": keys[role]})
    return c


@pytest.fixture()
def operator(temp_db, session, keys, set_setting):
    set_setting("active_provider", "simulated")
    return _client_for(keys, "operator")


@pytest.fixture()
def viewer(temp_db, session, keys, set_setting):
    return _client_for(keys, "viewer")


@pytest.fixture()
def admin(temp_db, session, keys, set_setting):
    return _client_for(keys, "admin")


# =========================================================================== #
# 1. Valid registration
# =========================================================================== #
def test_case1_valid_registration(operator, session):
    r = operator.post(
        "/api/followers",
        json={"uid": "123456789", "region": "BR", "consent": True, "nickname": "Ana"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["uid"] == "123456789"
    assert body["declared_region"] == "BR"
    assert body["verified_region"] == ""
    assert body["state"] == "active"
    assert body["consent_given"] is True
    assert body["consent_at"] is not None
    assert body["created_at"] is not None
    assert body["validation_state"] == "pendiente"


def test_case1_registration_stores_no_password_fields(operator, session):
    operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    )
    columns = {c.name for c in Follower.__table__.columns}
    for forbidden in ("password", "token", "cookie", "session", "secret"):
        assert not any(forbidden in c for c in columns)


# =========================================================================== #
# 2. Malformed UID
# =========================================================================== #
@pytest.mark.parametrize("bad_uid", [
    "",            # empty
    "abcdefghi",   # letters
    "12345",       # too short
    "1234567890123",  # too long
    "12 34 56",
    "123-456",
    "123.456",
    "1e9",
    None,
])
def test_case2_malformed_uid_is_refused(operator, bad_uid):
    r = operator.post(
        "/api/followers", json={"uid": bad_uid, "region": "BR", "consent": True}
    )
    assert r.status_code in (400, 422), bad_uid


def test_case2_uid_with_sql_metacharacters_is_refused(operator):
    r = operator.post(
        "/api/followers",
        json={"uid": "1'; DROP TABLE followers; --", "region": "BR", "consent": True},
    )
    assert r.status_code in (400, 422)
    # The table survived.
    assert operator.get("/api/followers").status_code == 200


# =========================================================================== #
# 3. Consent absent, false or wrong type
# =========================================================================== #
@pytest.mark.parametrize("payload", [
    {"uid": "123456789", "region": "BR"},                        # absent
    {"uid": "123456789", "region": "BR", "consent": False},      # false
    {"uid": "123456789", "region": "BR", "consent": "yes"},      # wrong type
    {"uid": "123456789", "region": "BR", "consent": 1},          # wrong type
    {"uid": "123456789", "region": "BR", "consent": "true"},     # wrong type
    {"uid": "123456789", "region": "BR", "consent": None},       # wrong type
])
def test_case3_consent_must_be_explicit_true(operator, payload):
    r = operator.post("/api/followers", json=payload)
    assert r.status_code in (400, 422)


def test_case3_rejected_registration_creates_no_row(operator, session):
    operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": False}
    )
    assert session.query(Follower).count() == 0


# =========================================================================== #
# 4. Duplicates and concurrency
# =========================================================================== #
def test_case4_sequential_duplicate_is_409(operator):
    first = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    )
    assert first.status_code == 201
    second = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    )
    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "seguidor_duplicado"


def test_case4_same_uid_different_region_is_allowed(operator):
    a = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    )
    b = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "SAC", "consent": True}
    )
    assert a.status_code == 201 and b.status_code == 201
    assert a.json()["id"] != b.json()["id"]


def test_case4_concurrent_duplicates_create_one_row(operator, session):
    def attempt(_):
        c = TestClient(app)
        c.headers.update(operator.headers)
        return c.post(
            "/api/followers", json={"uid": "555555555", "region": "BR", "consent": True}
        ).status_code

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(attempt, range(8)))
    assert codes.count(201) == 1
    assert codes.count(409) == 7
    assert session.query(Follower).filter(Follower.uid == "555555555").count() == 1


def test_case4_duplicate_after_withdrawal_is_allowed(operator, session):
    fid = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    ).json()["id"]
    operator.delete(f"/api/followers/{fid}")
    again = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    )
    assert again.status_code == 201


# =========================================================================== #
# 5. Consent withdrawal
# =========================================================================== #
def test_case5_withdrawal_marks_deleted_and_stamps_event(operator, session):
    fid = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    ).json()["id"]
    r = operator.delete(f"/api/followers/{fid}")
    assert r.status_code == 200
    assert r.json()["state"] == "deleted"
    assert r.json()["consent_given"] is False
    assert r.json()["consent_at"] is None

    kinds = [
        e.kind
        for e in session.query(FollowerEvent).filter(FollowerEvent.follower_id == fid)
    ]
    assert "consentimiento_retirado" in kinds


def test_case5_withdrawal_is_not_repeatable(operator):
    fid = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    ).json()["id"]
    assert operator.delete(f"/api/followers/{fid}").status_code == 200
    assert operator.delete(f"/api/followers/{fid}").status_code == 404


# =========================================================================== #
# 6. Deletion and residual data
# =========================================================================== #
def test_case6_no_identifying_residue_remains(operator, session):
    fid = operator.post(
        "/api/followers",
        json={
            "uid": "123456789",
            "region": "BR",
            "consent": True,
            "nickname": "Nombre Real",
            "consent_reference": "ref-externa-abc",
        },
    ).json()["id"]
    operator.delete(f"/api/followers/{fid}")

    row = session.get(Follower, fid)
    assert row.uid == ""
    assert row.declared_region == ""
    assert row.nickname == ""
    assert row.consent_reference == ""
    assert row.consent_at is None
    assert row.consent_given is False
    assert row.last_likes is None
    assert row.verified_region == ""


def test_case6_withdrawn_record_is_unreachable_by_id(operator):
    fid = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    ).json()["id"]
    operator.delete(f"/api/followers/{fid}")
    assert operator.get(f"/api/followers/{fid}").status_code == 404


def test_case6_no_event_ever_contains_the_uid(operator, session):
    fid = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    ).json()["id"]
    operator.post(f"/api/followers/{fid}/validate")
    operator.delete(f"/api/followers/{fid}")

    events = session.query(FollowerEvent).filter(FollowerEvent.follower_id == fid)
    for e in events:
        assert "123456789" not in (e.detail or "")


def test_case6_retention_purge_removes_old_withdrawn_rows(session):
    follower = register_follower(
        session, uid="123456789", region="BR", consent=True
    )
    withdraw_consent(session, follower)

    # Inside the window: nothing is purged.
    assert purge_expired_deleted(session, retention_days=30) == 0
    assert session.get(Follower, follower.id) is not None

    # Past the window: the row and its events are gone.
    import datetime as dt

    future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)
    assert purge_expired_deleted(session, retention_days=30, now=future) == 1
    assert session.get(Follower, follower.id) is None
    assert (
        session.query(FollowerEvent)
        .filter(FollowerEvent.follower_id == follower.id)
        .count()
        == 0
    )


def test_case6_retention_purge_never_touches_active_records(session):
    active = register_follower(session, uid="111111111", region="BR", consent=True)
    import datetime as dt

    future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=365)
    assert purge_expired_deleted(session, retention_days=30, now=future) == 0
    assert session.get(Follower, active.id) is not None


def test_case6_purge_endpoint_requires_admin(operator, admin):
    assert operator.post("/api/followers/purge").status_code == 403
    r = admin.post("/api/followers/purge")
    assert r.status_code == 200
    assert r.json()["retention_days"] >= 0


# =========================================================================== #
# 7. Declared vs verified region stay separate
# =========================================================================== #
def test_case7_declared_region_is_never_promoted(operator):
    body = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "SAC", "consent": True}
    ).json()
    assert body["declared_region"] == "SAC"
    assert body["verified_region"] == ""


def test_case7_non_authoritative_resolver_never_validates(session):
    follower = register_follower(session, uid="123456789", region="BR", consent=True)
    # The offline catalog is not authoritative.
    follower = validate_uid(session, follower)
    assert follower.validation_state == "pendiente"
    assert follower.verified_region == ""


class _AuthoritativeResolver(ProfileResolver):
    key = "test-authoritative"
    is_authoritative = True

    def __init__(self, status, region=None):
        self._status = status
        self._region = region

    def resolve(self, uid):
        return ProfileResult(
            uid=uid,
            status=self._status,
            region=self._region,
            source="test-authoritative",
        )


def test_case7_authoritative_resolver_sets_verified_region(session):
    follower = register_follower(session, uid="123456789", region="BR", consent=True)
    resolver = _AuthoritativeResolver(ResolutionStatus.RESUELTA, region="US")
    follower = validate_uid(session, follower, resolver=resolver)
    assert follower.validation_state == "validado"
    assert follower.verified_region == "US"
    # The declaration is untouched: the two are separate facts.
    assert follower.declared_region == "BR"


def test_case7_authoritative_not_found_marks_no_encontrado(session):
    follower = register_follower(session, uid="123456789", region="BR", consent=True)
    resolver = _AuthoritativeResolver(ResolutionStatus.NO_ENCONTRADO)
    follower = validate_uid(session, follower, resolver=resolver)
    assert follower.validation_state == "no_encontrado"


def test_case7_ambiguous_answer_is_never_valid(session):
    follower = register_follower(session, uid="123456789", region="BR", consent=True)
    resolver = _AuthoritativeResolver(
        ResolutionStatus.AMBIGUA
    )
    follower = validate_uid(session, follower, resolver=resolver)
    assert follower.validation_state == "pendiente"
    assert follower.verified_region == ""


def test_case7_offline_catalog_is_not_authoritative():
    assert OfflineCatalogResolver().is_authoritative is False


# =========================================================================== #
# 8. Unauthenticated access to administrative functions
# =========================================================================== #
@pytest.mark.parametrize("method,path", [
    ("get", "/api/followers"),
    ("get", "/api/followers/1"),
    ("get", "/api/followers/1/events"),
    ("get", "/api/followers/stats"),
    ("post", "/api/followers"),
    ("post", "/api/followers/1/validate"),
    ("post", "/api/followers/purge"),
    ("delete", "/api/followers/1"),
])
def test_case8_no_key_is_401(temp_db, set_setting, method, path):
    c = TestClient(app)
    r = getattr(c, method)(path)
    assert r.status_code == 401


def test_case8_admin_panel_requires_basic_auth(temp_db, set_setting):
    c = TestClient(app)
    assert c.get("/admin").status_code == 401


# =========================================================================== #
# 9. Authorised vs denied by permission
# =========================================================================== #
def test_case9_viewer_may_read_but_not_write(viewer):
    assert viewer.get("/api/followers").status_code == 200
    r = viewer.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    )
    assert r.status_code == 403


def test_case9_viewer_cannot_validate_or_purge(viewer):
    assert viewer.post("/api/followers/1/validate").status_code == 403
    assert viewer.post("/api/followers/purge").status_code == 403


def test_case9_operator_cannot_purge(operator):
    assert operator.post("/api/followers/purge").status_code == 403


def test_case9_operator_may_write_and_validate(operator):
    fid = operator.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    ).json()["id"]
    assert operator.post(f"/api/followers/{fid}/validate").status_code == 200


def test_case9_revoked_key_loses_access(admin, temp_db):
    created = admin.post(
        "/api/clients", json={"name": "temporal", "role": "operator"}
    ).json()
    c = TestClient(app)
    c.headers.update({"X-API-Key": created["api_key"]})
    assert c.get("/api/followers").status_code == 200

    admin.post(f"/api/clients/{created['client']['id']}/revoke")
    assert c.get("/api/followers").status_code == 401


# =========================================================================== #
# 10. Pagination and query limits
# =========================================================================== #
def test_case10_listing_is_paginated(operator):
    for i in range(7):
        operator.post(
            "/api/followers",
            json={"uid": f"10000000{i}", "region": "BR", "consent": True},
        )
    page = operator.get("/api/followers?page=1&page_size=3").json()
    assert len(page["items"]) == 3
    assert page["total"] == 7
    assert page["pages"] == 3
    page3 = operator.get("/api/followers?page=3&page_size=3").json()
    assert len(page3["items"]) == 1


def test_case10_page_size_is_capped(operator, set_setting):
    set_setting("admin_max_page_size", 100)
    r = operator.get("/api/followers?page_size=10000")
    # The HTTP layer refuses an out-of-range page size rather than silently
    # honouring it.
    assert r.status_code == 422


def test_case10_admin_reads_are_rate_limited(operator, set_setting):
    set_setting("admin_reads_per_hour", 3)
    ratelimit_module.reset_rate_limits_for_tests()
    codes = [operator.get("/api/followers").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert codes[3] == 429
    assert codes[4] == 429

    blocked = operator.get("/api/followers")
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "limite_lecturas"
    assert "Retry-After" in blocked.headers


def test_case10_rate_limit_is_per_client(operator, admin, set_setting):
    set_setting("admin_reads_per_hour", 2)
    ratelimit_module.reset_rate_limits_for_tests()
    assert operator.get("/api/followers").status_code == 200
    assert operator.get("/api/followers").status_code == 200
    assert operator.get("/api/followers").status_code == 429
    # A different client has its own budget.
    assert admin.get("/api/followers").status_code == 200


# =========================================================================== #
# 11. Isolation between participants
# =========================================================================== #
def test_case11_records_do_not_leak_into_each_other(operator):
    a = operator.post(
        "/api/followers", json={"uid": "111111111", "region": "BR", "consent": True}
    ).json()
    b = operator.post(
        "/api/followers", json={"uid": "222222222", "region": "SAC", "consent": True}
    ).json()

    got_a = operator.get(f"/api/followers/{a['id']}").json()
    got_b = operator.get(f"/api/followers/{b['id']}").json()
    assert got_a["uid"] == "111111111" and got_a["declared_region"] == "BR"
    assert got_b["uid"] == "222222222" and got_b["declared_region"] == "SAC"

    filtered = operator.get("/api/followers?uid=111111111").json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["uid"] == "111111111"


def test_case11_events_are_scoped_to_one_follower(operator, session):
    a = operator.post(
        "/api/followers", json={"uid": "111111111", "region": "BR", "consent": True}
    ).json()
    b = operator.post(
        "/api/followers", json={"uid": "222222222", "region": "BR", "consent": True}
    ).json()

    events_a = operator.get(f"/api/followers/{a['id']}/events").json()
    assert all(e["follower_id"] == a["id"] for e in events_a)
    assert all(e["follower_id"] != b["id"] for e in events_a)


def test_case11_deleting_one_does_not_affect_another(operator):
    a = operator.post(
        "/api/followers", json={"uid": "111111111", "region": "BR", "consent": True}
    ).json()
    b = operator.post(
        "/api/followers", json={"uid": "222222222", "region": "BR", "consent": True}
    ).json()

    operator.delete(f"/api/followers/{a['id']}")
    still_there = operator.get(f"/api/followers/{b['id']}")
    assert still_there.status_code == 200
    assert still_there.json()["uid"] == "222222222"


# =========================================================================== #
# 12. Regression: previous modules still hold their invariants
# =========================================================================== #
def test_case12_gateway_never_allows_real_dispatch():
    from app.providers import dispatch_allowed, list_providers

    for provider in list_providers():
        if provider.performs_real_side_effects:
            allowed, _ = dispatch_allowed(provider)
            assert allowed is False, provider.key


def test_case12_requests_are_still_only_simulated(operator):
    r = operator.post(
        "/api/requests", json={"uid": "123456789", "region": "BR", "amount": 10}
    )
    assert r.json()["request"]["status"] == "simulado"
    assert r.json()["request"]["is_confirmed"] is False


def test_case12_unknown_provider_is_a_clean_rejection(operator, set_setting):
    set_setting("active_provider", "no-existe")
    r = operator.post("/api/requests", json={"uid": "123456789", "region": "BR"})
    assert r.status_code == 200
    assert r.json()["accepted"] is False
    assert r.json()["rejection_code"] == "proveedor_no_configurado"


def test_case12_wildcard_filter_still_cannot_enumerate(operator):
    operator.post(
        "/api/followers", json={"uid": "111111111", "region": "BR", "consent": True}
    )
    assert operator.get("/api/followers?uid=%25").json()["total"] == 0


def test_case12_no_send_endpoint_exists(operator):
    for path in ("/api/sendlikes", "/api/add-auto", "/api/send"):
        assert operator.post(path, json={"uid": "123456789"}).status_code == 404
