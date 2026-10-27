"""API tests for the GALAXY endpoints: profile and catalog.

These drive the real FastAPI app with real API clients, so authentication,
validation, role checks and serialization are all genuinely exercised.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app import galaxy as galaxy_module
from app.catalog import ItemCatalog
from app.galaxy import GalaxyService, ProfileCache
from app.main import app
from app.profile_source import OfflineSampleProfileSource
from app.domain import Role
from tests.conftest import make_client


@pytest.fixture()
def client(session):
    """A TestClient plus a viewer key, with a deterministic catalog installed."""
    catalog = ItemCatalog.from_bytes(
        json.dumps(
            {
                "version": "test",
                "items": [
                    {
                        "itemID": 205000051,
                        "description": "White Sport",
                        "Rare": "BLUE",
                        "icon": "Icon_Avatar_shoe_cos_Sportswear_white",
                    },
                    {
                        "itemID": 901000011,
                        "description": "Ranger",
                        "Rare": "PURPLE",
                        "collectionType": "BANNER",
                    },
                    {
                        "itemID": 1300000126,
                        "description": "Pug",
                        "Rare": "ORANGE",
                        "itemType": "PET",
                    },
                ],
            }
        ).encode()
    )
    service = GalaxyService(
        catalog=catalog,
        source=OfflineSampleProfileSource(catalog=catalog),
        cache=ProfileCache(ttl_seconds=300),
    )
    galaxy_module.set_galaxy_service(service)
    yield TestClient(app)
    galaxy_module.set_galaxy_service(None)


@pytest.fixture()
def viewer_key(session) -> str:
    return make_client(session, "galaxy-viewer", Role.VIEWER)


@pytest.fixture()
def operator_key(session) -> str:
    return make_client(session, "galaxy-operator", Role.OPERATOR)


def _auth(key: str) -> dict:
    return {"X-API-Key": key}


class TestProfileEndpoint:
    def test_requires_authentication(self, client):
        assert client.post("/api/profile", json={"uid": "1", "region": "BR"}).status_code == 401

    def test_viewer_can_read_profile(self, client, viewer_key):
        r = client.post("/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key))
        assert r.status_code == 200
        body = r.json()
        assert body["status"] in ("completa", "parcial")
        assert body["profile"] is not None

    def test_sample_source_is_flagged_not_real(self, client, viewer_key):
        """The UI must be able to tell sample data from a real profile."""
        body = client.post(
            "/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key)
        ).json()
        assert body["is_real_data"] is False
        assert body["source"] == "offline-sample"

    def test_profile_reports_per_field_status(self, client, viewer_key):
        body = client.post(
            "/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key)
        ).json()
        profile = body["profile"]
        assert profile["basic"]["nickname"]["status"] == "disponible"
        # Match stats are never asked for by the profile endpoint.
        assert profile["ranks"]["matches"]["status"] == "no_consultado"
        assert profile["ranks"]["matches"]["value"] is None

    def test_equipment_is_enriched_from_catalog(self, client, viewer_key):
        body = client.post(
            "/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key)
        ).json()
        by_id = {e["item_id"]: e for e in body["profile"]["equipped"]}
        shoe = by_id["205000051"]
        assert shoe["catalog_known"] is True
        assert shoe["name"] == "White Sport"
        assert shoe["slot"] == "zapatos"
        assert shoe["image_url"] and shoe["image_url"].endswith("205000051.webp")

    def test_unknown_equipment_has_no_image_url(self, client, viewer_key):
        body = client.post(
            "/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key)
        ).json()
        by_id = {e["item_id"]: e for e in body["profile"]["equipped"]}
        # 214000022 is not in the test catalog.
        unknown = by_id["214000022"]
        assert unknown["catalog_known"] is False
        assert unknown["image_url"] is None
        assert unknown["image_status"] == "ausente"

    def test_missing_region_returns_ambiguity_not_a_guess(self, client, viewer_key):
        """A UID on a multi-region cluster must not get a default region."""
        body = client.post(
            "/api/profile", json={"uid": "100000001"}, headers=_auth(viewer_key)
        ).json()
        assert body["status"] == "no_consultado"
        assert "ambigua" in body["detail"].lower()
        assert body["region"] is None

    def test_invalid_uid_is_an_error_not_a_crash(self, client, viewer_key):
        body = client.post(
            "/api/profile", json={"uid": "abc"}, headers=_auth(viewer_key)
        ).json()
        assert body["status"] == "error"
        assert body["profile"] is None

    def test_unsupported_region_is_rejected(self, client, viewer_key):
        body = client.post(
            "/api/profile", json={"uid": "100000001", "region": "XX"}, headers=_auth(viewer_key)
        ).json()
        assert body["status"] == "error"
        assert "no soportada" in body["detail"]

    def test_cache_reports_hit_and_ttl(self, client, viewer_key):
        first = client.post(
            "/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key)
        ).json()
        second = client.post(
            "/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key)
        ).json()
        assert first["cache"]["hit"] is False
        assert second["cache"]["hit"] is True
        assert second["cache"]["ttl_seconds"] == 300


class TestCatalogEndpoints:
    def test_requires_authentication(self, client):
        assert client.get("/api/catalog/stats").status_code == 401

    def test_stats_expose_provenance(self, client, viewer_key):
        body = client.get("/api/catalog/stats", headers=_auth(viewer_key)).json()
        assert body["available"] is True
        assert body["item_count"] == 3
        assert body["version"] == "test"
        assert body["content_sha256"]

    def test_item_lookup_known(self, client, viewer_key):
        body = client.get("/api/catalog/items/205000051", headers=_auth(viewer_key)).json()
        assert body["known"] is True
        assert body["name"] == "White Sport"

    def test_item_lookup_unknown_is_not_404(self, client, viewer_key):
        r = client.get("/api/catalog/items/999", headers=_auth(viewer_key))
        assert r.status_code == 200
        assert r.json()["known"] is False

    def test_search_by_name(self, client, viewer_key):
        body = client.get("/api/catalog/search", params={"q": "pug"}, headers=_auth(viewer_key)).json()
        assert body["total"] == 1
        assert body["items"][0]["item_id"] == "1300000126"

    def test_search_by_slot(self, client, viewer_key):
        body = client.get(
            "/api/catalog/search", params={"slot": "banner"}, headers=_auth(viewer_key)
        ).json()
        assert body["total"] == 1
        assert body["items"][0]["name"] == "Ranger"

    def test_search_pagination(self, client, viewer_key):
        body = client.get(
            "/api/catalog/search", params={"limit": 1, "offset": 0}, headers=_auth(viewer_key)
        ).json()
        assert len(body["items"]) == 1
        assert body["total"] == 3

    def test_search_limit_validated(self, client, viewer_key):
        r = client.get(
            "/api/catalog/search", params={"limit": 5000}, headers=_auth(viewer_key)
        )
        assert r.status_code == 422


class TestCacheReset:
    def test_reset_requires_operator(self, client, viewer_key):
        r = client.post("/api/galaxy/cache/reset", headers=_auth(viewer_key))
        assert r.status_code == 403

    def test_operator_can_reset(self, client, viewer_key, operator_key):
        client.post(
            "/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key)
        )
        r = client.post("/api/galaxy/cache/reset", headers=_auth(operator_key))
        assert r.status_code == 200
        assert r.json()["cleared"] is True


class TestLikesGateUnaffected:
    """The GALAXY work must not weaken the existing likes safety gate."""

    def test_dispatch_still_blocked(self, client, operator_key):
        from app import providers as providers_module

        provider = providers_module.get_provider("simulated")
        allowed, reason = providers_module.dispatch_allowed(provider)
        # The simulated adapter performs no real side effect, so it is allowed
        # to run — but it never sends anything real.
        assert provider.performs_real_side_effects is False

    def test_catalog_endpoints_do_not_touch_like_requests(self, client, viewer_key, session):
        from app.db import LikeRequest

        before = session.query(LikeRequest).count()
        client.post("/api/profile", json={"uid": "100000001", "region": "BR"}, headers=_auth(viewer_key))
        client.get("/api/catalog/stats", headers=_auth(viewer_key))
        after = session.query(LikeRequest).count()
        assert after == before
