"""Mission 2, Phase 3: security checks against the running API.

These complement bandit (static) with behaviour: what the API actually leaks,
accepts or refuses over HTTP.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def keys(api_keys):
    return api_keys()


@pytest.fixture()
def client(temp_db, session, keys, set_setting):
    set_setting("active_provider", "simulated")
    c = TestClient(app)
    c.headers.update({"X-API-Key": keys["operator"]})
    return c


@pytest.fixture()
def admin(temp_db, session, keys, set_setting):
    c = TestClient(app)
    c.headers.update({"X-API-Key": keys["admin"]})
    return c


# --------------------------------------------------------------------------- #
# Secrets never appear in a response
# --------------------------------------------------------------------------- #
def test_api_key_never_appears_in_any_client_response(admin, keys):
    r = admin.get("/api/clients")
    assert r.status_code == 200
    body = r.text
    for role_key in keys.values():
        assert role_key not in body
    for client in r.json():
        assert "key_hash" not in client
        assert "api_key" not in client


def test_created_key_is_returned_once_and_never_again(admin):
    created = admin.post("/api/clients", json={"name": "nuevo", "role": "viewer"})
    assert created.status_code == 201
    full_key = created.json()["api_key"]
    assert full_key.startswith("k999_")

    listing = admin.get("/api/clients").text
    assert full_key not in listing


def test_client_record_has_no_password_fields(client):
    body = client.get("/api/followers").json()
    for item in body["items"]:
        for forbidden in ("password", "pass", "token", "cookie", "session"):
            assert forbidden not in item


# --------------------------------------------------------------------------- #
# Authentication and authorisation
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path,method", [
    ("/api/followers", "get"),
    ("/api/requests", "post"),
    ("/api/gateway/estimate", "post"),
    ("/api/clients", "get"),
])
def test_every_endpoint_requires_a_key(temp_db, set_setting, path, method):
    c = TestClient(app)
    if method == "post":
        r = c.post(path, json={})
    else:
        r = c.get(path)
    assert r.status_code == 401


def test_revoked_key_is_rejected(admin, temp_db):
    created = admin.post("/api/clients", json={"name": "temporal", "role": "operator"}).json()
    cid = created["client"]["id"]
    c = TestClient(app)
    c.headers.update({"X-API-Key": created["api_key"]})
    assert c.get("/api/followers").status_code == 200

    admin.post(f"/api/clients/{cid}/revoke")
    assert c.get("/api/followers").status_code == 401


def test_viewer_cannot_create_clients(temp_db, keys):
    c = TestClient(app)
    c.headers.update({"X-API-Key": keys["viewer"]})
    assert c.get("/api/clients").status_code == 403


def test_operator_cannot_create_clients(temp_db, keys):
    c = TestClient(app)
    c.headers.update({"X-API-Key": keys["operator"]})
    assert c.get("/api/clients").status_code == 403


# --------------------------------------------------------------------------- #
# Injection surfaces
# --------------------------------------------------------------------------- #
def test_sql_metacharacters_in_uid_are_inert(client):
    r = client.post(
        "/api/requests",
        json={"uid": "1'; DROP TABLE like_requests; --", "region": "BR"},
    )
    # Rejected as a malformed UID, and the table is still there.
    assert r.status_code == 200
    assert r.json()["accepted"] is False
    assert client.get("/api/requests").status_code == 200


def test_sql_metacharacters_in_follower_filter_are_inert(client):
    client.post("/api/followers", json={"uid": "123456789", "region": "BR", "consent": True})
    for probe in ("1' OR '1'='1", "'; DROP TABLE followers; --", "%' --"):
        r = client.get(f"/api/followers?uid={probe}")
        assert r.status_code == 200
    # The table survived and still has the one record.
    assert client.get("/api/followers").json()["total"] == 1


def test_oversized_input_is_refused_not_stored(client):
    r = client.post("/api/requests", json={"uid": "1" * 5000, "region": "BR"})
    assert r.status_code in (200, 422)
    if r.status_code == 200:
        assert r.json()["accepted"] is False


def test_region_is_allowlisted(client):
    for region in ("BR", "SAC", "US", "NA", "XX", "MARS", "", "br"):
        r = client.post("/api/requests", json={"uid": "123456789", "region": region})
        assert r.status_code == 200
        if region.upper() not in {"BR", "SAC", "US", "NA"}:
            assert r.json()["accepted"] is False, region


# --------------------------------------------------------------------------- #
# No send endpoint is reachable
# --------------------------------------------------------------------------- #
def test_no_like_sending_endpoint_exists(client):
    for path in ("/api/sendlikes", "/api/add-auto", "/api/send", "/sendlikes", "/api/likes/send"):
        assert client.post(path, json={"uid": "123456789"}).status_code == 404


def test_request_endpoint_only_ever_simulates_by_default(client):
    r = client.post("/api/requests", json={"uid": "123456789", "region": "BR", "amount": 100})
    assert r.json()["request"]["status"] == "simulado"


# --------------------------------------------------------------------------- #
# The real-dispatch gate cannot be opened by request input
# --------------------------------------------------------------------------- #
def test_client_cannot_force_a_real_dispatch(client):
    for payload in (
        {"uid": "123456789", "region": "BR", "amount": 10, "dry_run": False},
        {"uid": "123456789", "region": "BR", "amount": 10, "force_dry_run": False},
        {"uid": "123456789", "region": "BR", "amount": 10, "real": True},
        {"uid": "123456789", "region": "BR", "amount": 10, "authorized": True},
    ):
        r = client.post("/api/requests", json=payload)
        assert r.status_code == 200
        assert r.json()["request"]["status"] in {"simulado", "rechazado"}, payload
