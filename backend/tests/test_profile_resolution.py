"""Tests for profile/region resolution (Phase 2).

Covers the cases the product depends on:
* a profile whose cluster maps to exactly one region code -> resuelta
* a profile in a multi-code cluster -> ambigua (never a silent default)
* an unknown UID -> no_encontrado
* a malformed UID -> uid_invalido
* a resolver that is unavailable -> indeterminada
* network failures and HTTP errors on the remote resolver
* the remote resolver refusing to run while unconfigured

No test performs a real network call or sends anything.
"""

from __future__ import annotations

import pytest

from app.providers import (
    OfflineCatalogResolver,
    RemoteProfileResolver,
    active_resolver,
    get_resolver,
    list_resolvers,
    reset_registry_for_tests,
)
from app.providers.profile import ResolutionStatus
from app.providers.region_map import (
    RegionGroup,
    group_is_ambiguous,
    group_of,
    regions_in_group,
)


# --------------------------------------------------------------------------- #
# Region map
# --------------------------------------------------------------------------- #
def test_region_map_places_brazil_in_us_cluster():
    assert group_of("BR") is RegionGroup.US
    assert group_of("br") is RegionGroup.US  # case-insensitive


def test_region_map_india_is_its_own_cluster():
    assert group_of("IND") is RegionGroup.IND


def test_region_map_unknown_code_is_desconocido():
    assert group_of("XX") is RegionGroup.DESCONOCIDO
    assert group_of("") is RegionGroup.DESCONOCIDO


def test_us_cluster_is_ambiguous_but_india_is_not():
    # This is the crux of the phase: BR/NA/SAC/LATAM share a cluster, so a
    # probe alone cannot pick one. IND maps to a single code.
    assert group_is_ambiguous(RegionGroup.US) is True
    assert group_is_ambiguous(RegionGroup.IND) is False
    assert "BR" in regions_in_group(RegionGroup.US)
    assert regions_in_group(RegionGroup.IND) == ("IND",)


def test_sac_is_flagged_as_inferred_not_documented():
    """``SAC`` is in our allowlist but no source documents its cluster.

    The mapping must keep it labelled so we never present our own grouping as
    a documented fact.
    """
    from app.providers.region_map import INFERRED_REGIONS

    assert "SAC" in INFERRED_REGIONS
    assert "BR" not in INFERRED_REGIONS
    assert "US" not in INFERRED_REGIONS


# --------------------------------------------------------------------------- #
# Offline catalog resolver
# --------------------------------------------------------------------------- #
def test_resolved_profile_returns_single_region():
    resolver = OfflineCatalogResolver()
    result = resolver.resolve("200000002")
    assert result.status is ResolutionStatus.RESUELTA
    assert result.region == "IND"
    assert result.nickname == "IndiaPlayer"
    assert result.likes == 555
    assert result.likes_verified is True
    assert result.is_conclusive is True


def test_ambiguous_profile_does_not_guess_a_region():
    resolver = OfflineCatalogResolver()
    result = resolver.resolve("300000003")
    assert result.status is ResolutionStatus.AMBIGUA
    # The critical assertion: no region is invented.
    assert result.region is None
    assert "SG" in result.candidate_regions
    assert result.found is True
    assert result.is_conclusive is False


def test_brazil_profile_is_ambiguous_not_assumed_br():
    """A US-cluster profile must not be silently labelled 'BR'."""
    resolver = OfflineCatalogResolver()
    result = resolver.resolve("100000001")
    assert result.status is ResolutionStatus.AMBIGUA
    assert result.region is None
    assert set(result.candidate_regions) >= {"BR", "NA", "SAC", "LATAM"}


def test_unknown_uid_is_no_encontrado():
    resolver = OfflineCatalogResolver()
    result = resolver.resolve("999999999")
    assert result.status is ResolutionStatus.NO_ENCONTRADO
    assert result.region is None
    assert result.likes is None
    assert result.found is False


def test_unavailable_resolver_is_indeterminada():
    resolver = OfflineCatalogResolver(unavailable=True)
    result = resolver.resolve("100000001")
    assert result.status is ResolutionStatus.INDETERMINADA
    assert result.region is None


def test_resolver_does_not_leak_raw_credentials():
    """``to_dict`` is what clients receive; it must carry no secret fields."""
    result = OfflineCatalogResolver().resolve("200000002")
    payload = result.to_dict()
    assert set(payload) == {
        "uid",
        "status",
        "nickname",
        "region",
        "likes",
        "source",
        "candidate_regions",
        "detail",
        "likes_verified",
    }


# --------------------------------------------------------------------------- #
# Remote resolver: disabled by default
# --------------------------------------------------------------------------- #
def test_remote_resolver_unconfigured_is_indeterminada():
    resolver = RemoteProfileResolver()  # no base_url, no key
    assert resolver.configured is False
    result = resolver.resolve("100000001")
    assert result.status is ResolutionStatus.INDETERMINADA
    assert result.region is None


class _FakeResponse:
    def __init__(self, status_code: int, payload=None, *, raise_json=False):
        self.status_code = status_code
        self._payload = payload
        self._raise_json = raise_json

    def json(self):
        if self._raise_json:
            raise ValueError("not json")
        return self._payload


class _FakeClient:
    """Records requests and replays a canned response. No network."""

    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error
        self.calls: list[dict] = []

    def get(self, url, *, headers=None, params=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "params": params})
        if self._error is not None:
            raise self._error
        return self._response


def _configured(client):
    return RemoteProfileResolver(
        base_url="https://profile.example.invalid",
        api_key="test-key-not-real",
        client=client,
    )


def test_remote_resolver_only_issues_reads_with_uid():
    client = _FakeClient(_FakeResponse(200, {"basicInfo": {"nickname": "X", "region": "IND"}}))
    resolver = _configured(client)
    resolver.resolve("200000002")
    assert len(client.calls) == 1
    call = client.calls[0]
    assert call["url"].endswith("/info")
    assert call["params"] == {"uid": "200000002"}
    # The API key travels in a header, never in the query string.
    assert call["headers"]["x-api-key"] == "test-key-not-real"
    assert "test-key-not-real" not in str(call["params"])


def test_remote_resolver_maps_single_code_cluster():
    client = _FakeClient(
        _FakeResponse(200, {"basicInfo": {"nickname": "Ana", "region": "IND", "liked": 42}})
    )
    result = _configured(client).resolve("200000002")
    assert result.status is ResolutionStatus.RESUELTA
    assert result.region == "IND"
    assert result.likes == 42
    assert result.likes_verified is True


def test_remote_resolver_reports_ambiguity_for_us_cluster():
    client = _FakeClient(
        _FakeResponse(200, {"basicInfo": {"nickname": "Ana", "region": "BR", "liked": 42}})
    )
    result = _configured(client).resolve("100000001")
    assert result.status is ResolutionStatus.AMBIGUA
    assert result.region is None
    assert set(result.candidate_regions) >= {"BR", "NA", "SAC", "LATAM"}


def test_remote_resolver_404_is_no_encontrado():
    client = _FakeClient(_FakeResponse(404, {}))
    result = _configured(client).resolve("123456789")
    assert result.status is ResolutionStatus.NO_ENCONTRADO


def test_remote_resolver_500_is_indeterminada():
    client = _FakeClient(_FakeResponse(500, {}))
    result = _configured(client).resolve("123456789")
    assert result.status is ResolutionStatus.INDETERMINADA


def test_remote_resolver_network_error_is_indeterminada():
    client = _FakeClient(error=ConnectionError("boom"))
    result = _configured(client).resolve("123456789")
    assert result.status is ResolutionStatus.INDETERMINADA
    assert result.region is None


def test_remote_resolver_non_json_is_indeterminada():
    client = _FakeClient(_FakeResponse(200, None, raise_json=True))
    result = _configured(client).resolve("123456789")
    assert result.status is ResolutionStatus.INDETERMINADA


def test_remote_resolver_unknown_cluster_hint_is_not_guessed():
    client = _FakeClient(_FakeResponse(200, {"basicInfo": {"nickname": "Z", "region": "ZZ"}}))
    result = _configured(client).resolve("123456789")
    assert result.status in (ResolutionStatus.AMBIGUA, ResolutionStatus.INDETERMINADA)
    assert result.region is None


def test_remote_resolver_unknown_cluster_is_indeterminada_not_ambigua():
    """An unrecognised hint has *no* candidates, so it is not ambiguity.

    Calling it ``ambigua`` would imply we know several possible regions when in
    fact we know none.
    """
    client = _FakeClient(_FakeResponse(200, {"basicInfo": {"nickname": "Z", "region": "ZZ"}}))
    result = _configured(client).resolve("123456789")
    assert result.status is ResolutionStatus.INDETERMINADA
    assert result.candidate_regions == ()


def test_ambiguity_always_has_candidates():
    """Invariant: ``ambigua`` is only ever returned with a non-empty candidate
    list, on every resolver. Otherwise the status lies about what we know."""
    offline = OfflineCatalogResolver().resolve("100000001")
    remote = _configured(
        _FakeClient(_FakeResponse(200, {"basicInfo": {"region": "BR"}}))
    ).resolve("123456789")
    for result in (offline, remote):
        assert result.status is ResolutionStatus.AMBIGUA
        assert result.candidate_regions, "ambigua sin candidatas es un estado mentiroso"


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #
def test_registry_exposes_both_resolvers():
    reset_registry_for_tests()
    keys = {r.key for r in list_resolvers()}
    assert {"offline-catalog", "remote-http"} <= keys
    assert get_resolver("offline-catalog").key == "offline-catalog"


def test_active_resolver_defaults_to_offline_catalog():
    reset_registry_for_tests()
    assert active_resolver().key == "offline-catalog"


def test_active_resolver_unknown_key_falls_back_safely():
    from app.config import settings

    reset_registry_for_tests()
    original = settings.profile_resolver
    object.__setattr__(settings, "profile_resolver", "does-not-exist")
    try:
        # A typo must never select the network path.
        assert active_resolver().key == "offline-catalog"
    finally:
        object.__setattr__(settings, "profile_resolver", original)


def test_get_resolver_unknown_key_raises():
    from app.providers import ProviderError

    reset_registry_for_tests()
    with pytest.raises(ProviderError):
        get_resolver("nope")
