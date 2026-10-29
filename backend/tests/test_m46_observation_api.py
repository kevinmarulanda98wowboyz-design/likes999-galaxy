"""Mission 46: the ``/api/verification/observations/from-profile`` endpoint.

It turns a read-only profile lookup into a stored, independent counter
observation. These tests run against the real app and the real profile
pipeline, with a mock HTTP transport for the remote source so no network call
leaves the process.

The rule under test: only a complete read from a *real* source becomes an
observation; a sample/offline source is refused with 422, never silently stored.
"""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import galaxy as galaxy_module
from app.catalog import ItemCatalog
from app.db import SessionLocal, init_db
from app.galaxy import GalaxyService, ProfileCache
from app.main import app
from app.profile_source import HttpProfileSource, OfflineSampleProfileSource


def _catalog() -> ItemCatalog:
    return ItemCatalog.from_bytes(json.dumps({"version": "t", "items": []}).encode())


def _http_service(likes: int) -> GalaxyService:
    def handler(request):
        return httpx.Response(
            200,
            json={
                "basicInfo": {
                    "accountId": "100000001",
                    "nickname": "Jugador",
                    "region": "BR",
                    "liked": likes,
                }
            },
        )

    src = HttpProfileSource(
        base_url="https://api.example.invalid/api/v1",
        api_key="k-not-a-secret",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    return GalaxyService(
        catalog=_catalog(),
        source=src,
        cache=ProfileCache(ttl_seconds=0),
        max_concurrent_fetches=4,
    )


def _sample_service() -> GalaxyService:
    return GalaxyService(
        catalog=_catalog(),
        source=OfflineSampleProfileSource(catalog=_catalog()),
        cache=ProfileCache(ttl_seconds=0),
        max_concurrent_fetches=4,
    )


@pytest.fixture(autouse=True)
def _restore_service():
    yield
    galaxy_module.set_galaxy_service(None)


@pytest.fixture()
def client(temp_db):
    init_db()
    with TestClient(app) as c:
        yield c


def _hdr(keys, role="operator"):
    return {"X-API-Key": keys[role]}


# --------------------------------------------------------------------------- #
# 1. A real read is stored as an independent observation
# --------------------------------------------------------------------------- #
def test_real_read_is_stored_as_profile_read(client, api_keys):
    keys = api_keys()
    galaxy_module.set_galaxy_service(_http_service(1234))
    r = client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "100000001", "region": "BR"},
        headers=_hdr(keys),
    )
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["source"] == "profile_read"
    assert j["likes"] == 1234
    assert j["uid"] == "100000001"


def test_stored_reading_can_confirm_a_later_increase(client, api_keys):
    keys = api_keys()
    galaxy_module.set_galaxy_service(_http_service(1000))
    first = client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "100000001", "region": "BR"},
        headers=_hdr(keys),
    )
    assert first.status_code == 201
    before_id = first.json()["id"]

    galaxy_module.set_galaxy_service(_http_service(1050))
    second = client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "100000001", "region": "BR"},
        headers=_hdr(keys),
    )
    assert second.status_code == 201
    after_id = second.json()["id"]

    ev = client.post(
        "/api/verification/evaluate",
        json={"uid": "100000001", "before_id": before_id, "after_id": after_id},
        headers=_hdr(keys, "viewer"),
    )
    assert ev.status_code == 200, ev.text
    assert ev.json()["confirmed"] is True
    assert ev.json()["delta"] == 50


# --------------------------------------------------------------------------- #
# 2. A sample/offline source is refused, never stored
# --------------------------------------------------------------------------- #
def test_sample_source_is_refused(client, api_keys):
    keys = api_keys()
    galaxy_module.set_galaxy_service(_sample_service())
    r = client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "100000001", "region": "BR"},
        headers=_hdr(keys),
    )
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "lectura_no_elegible"


def test_sample_source_leaves_no_observation(client, api_keys):
    keys = api_keys()
    galaxy_module.set_galaxy_service(_sample_service())
    client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "100000001", "region": "BR"},
        headers=_hdr(keys),
    )
    hist = client.get(
        "/api/verification/observations",
        params={"uid": "100000001"},
        headers=_hdr(keys, "admin"),
    )
    assert hist.status_code == 200
    assert hist.json() == []


# --------------------------------------------------------------------------- #
# 3. Authorization and validation
# --------------------------------------------------------------------------- #
def test_requires_operator_role(client, api_keys):
    keys = api_keys()
    galaxy_module.set_galaxy_service(_http_service(10))
    r = client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "100000001", "region": "BR"},
        headers=_hdr(keys, "viewer"),
    )
    assert r.status_code == 403


def test_invalid_uid_is_rejected(client, api_keys):
    keys = api_keys()
    r = client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "abc", "region": "BR"},
        headers=_hdr(keys),
    )
    assert r.status_code == 400
