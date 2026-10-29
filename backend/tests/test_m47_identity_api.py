"""Mission 47: the from-profile endpoint must refuse a foreign identity.

This is the integration counterpart of the D1/D14 regression tests: it runs the
real app and the real profile pipeline (with a mock HTTP transport) and checks
that a source answering about a *different* account is refused with 422 and
leaves no observation behind. A counter about another player must never become
evidence about this one.
"""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import galaxy as galaxy_module
from app.catalog import ItemCatalog
from app.db import init_db
from app.galaxy import GalaxyService, ProfileCache
from app.main import app
from app.profile_source import HttpProfileSource


def _catalog() -> ItemCatalog:
    return ItemCatalog.from_bytes(json.dumps({"version": "t", "items": []}).encode())


def _service(reported_account_id: str, likes: int = 5000) -> GalaxyService:
    def handler(request):
        return httpx.Response(
            200,
            json={
                "basicInfo": {
                    "accountId": reported_account_id,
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


def test_foreign_account_profile_is_refused_and_not_stored(client, api_keys):
    keys = api_keys()
    galaxy_module.set_galaxy_service(_service(reported_account_id="999999999"))
    r = client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "100000001", "region": "BR"},
        headers=_hdr(keys),
    )
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "lectura_no_elegible"

    hist = client.get(
        "/api/verification/observations",
        params={"uid": "100000001"},
        headers=_hdr(keys, "admin"),
    )
    assert hist.status_code == 200
    assert hist.json() == []


def test_matching_account_profile_is_stored(client, api_keys):
    keys = api_keys()
    galaxy_module.set_galaxy_service(_service(reported_account_id="100000001", likes=4242))
    r = client.post(
        "/api/verification/observations/from-profile",
        json={"uid": "100000001", "region": "BR"},
        headers=_hdr(keys),
    )
    assert r.status_code == 201, r.text
    assert r.json()["likes"] == 4242
    assert r.json()["source"] == "profile_read"
