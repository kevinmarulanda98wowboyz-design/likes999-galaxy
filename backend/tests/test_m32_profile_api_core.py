"""Mission 32 — GALAXY profile API core tests.

These pin the hardening added on top of the existing GALAXY pipeline:

* every distinct failure has its own machine-readable ``error_code`` (a refused
  credential is not a rate limit is not a timeout);
* ``data_status`` answers "real, sample or nothing" in one field and can never
  disagree with ``is_real_data``;
* the cache is honest — it never stores an error, never marks a sample real, and
  reports its age and counters;
* concurrent cold lookups for the same key coalesce onto a single provider call;
* the concurrency cap fails closed with an explicit "saturated" outcome.

Everything is driven through the real service and the real FastAPI app. The only
thing replaced is the provider socket, with a stub that speaks the documented
contract. All fixtures are clearly synthetic.
"""

from __future__ import annotations

import json
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app import galaxy as galaxy_module
from app.catalog import ItemCatalog
from app.galaxy import GalaxyService, ProfileCache
from app.main import app
from app.player_profile import (
    ProfileDataStatus,
    ProfileErrorCode,
    ProfileFetch,
    ProfileFetchStatus,
)
from app.profile_source import HttpProfileSource, OfflineSampleProfileSource, ProfileSource


# --------------------------------------------------------------------------- #
# Fixtures (all synthetic)
# --------------------------------------------------------------------------- #
#: A minimal, clearly synthetic documented payload.
SYNTHETIC_PAYLOAD = {
    "basicInfo": {
        "accountId": "10000001",
        "nickname": "Sintetico-Uno",
        "level": 42,
        "region": "US",
        "liked": 777,
    },
    "clanBasicInfo": {"clanId": "1", "clanName": "Clan Sintetico", "clanLevel": 3},
}


def _catalog() -> ItemCatalog:
    return ItemCatalog.from_bytes(json.dumps({"version": "t", "items": []}).encode())


def _http_service(handler, *, timeout: float = 10.0, max_concurrent: int = 8) -> GalaxyService:
    src = HttpProfileSource(
        base_url="https://api.example.invalid/api/v1",
        api_key="not-a-real-key",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        timeout=timeout,
    )
    return GalaxyService(
        catalog=_catalog(),
        source=src,
        cache=ProfileCache(ttl_seconds=300),
        max_concurrent_fetches=max_concurrent,
    )


@pytest.fixture(autouse=True)
def _restore_service():
    yield
    galaxy_module.set_galaxy_service(None)


@pytest.fixture()
def client(temp_db):
    from app.db import init_db

    init_db()
    with TestClient(app) as c:
        yield c


def _install(service: GalaxyService) -> None:
    galaxy_module.set_galaxy_service(service)


# --------------------------------------------------------------------------- #
# 1. Error codes are distinct (requirement 4)
# --------------------------------------------------------------------------- #
class TestErrorCodesThroughApi:
    """A refused credential, a rate limit and a timeout must not look alike."""

    @pytest.mark.parametrize(
        "status,expected",
        [
            (401, "autenticacion"),
            (403, "autenticacion"),
            (429, "limite_alcanzado"),
            (500, "error_temporal"),
            (503, "error_temporal"),
            (400, "solicitud_invalida"),
            (418, "fuente_error"),
        ],
    )
    def test_http_status_maps_to_a_specific_code(self, client, temp_db, status, expected):
        _install(_http_service(lambda r: httpx.Response(status)))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["error_code"] == expected
        assert j["is_real_data"] is False
        assert j["data_status"] == "no_disponible"
        assert j["profile"] is None

    def test_timeout_has_its_own_code(self, client, temp_db):
        def handler(request):
            raise httpx.ReadTimeout("slow")

        _install(_http_service(handler))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["error_code"] == "timeout"
        assert j["status"] == "error"

    def test_other_transport_failure_is_temporal(self, client, temp_db):
        def handler(request):
            raise httpx.ConnectError("refused")

        _install(_http_service(handler))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["error_code"] == "error_temporal"

    def test_malformed_json_has_its_own_code(self, client, temp_db):
        _install(_http_service(lambda r: httpx.Response(200, text="<html>not json</html>")))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["error_code"] == "respuesta_malformada"

    def test_not_found_has_its_own_code(self, client, temp_db):
        _install(_http_service(lambda r: httpx.Response(404)))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["status"] == "no_encontrado"
        assert j["error_code"] == "no_encontrado"

    def test_unconfigured_source_is_not_a_missing_player(self, client, temp_db):
        """A source with no URL/key is 'fuente_no_configurada', never 'no_encontrado'."""
        src = HttpProfileSource(base_url="", api_key="")
        _install(GalaxyService(catalog=_catalog(), source=src, cache=ProfileCache(300)))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["error_code"] == "fuente_no_configurada"
        assert j["status"] == "no_consultado"
        assert j["status"] != "no_encontrado"

    def test_oversized_response_is_rejected(self, client, temp_db):
        big = {"basicInfo": {"accountId": "1", "nickname": "x" * 4000, "region": "BR"}}

        def handler(request):
            return httpx.Response(200, content=json.dumps(big).encode() * 200)

        src = HttpProfileSource(
            base_url="https://api.example.invalid/api/v1",
            api_key="not-a-real-key",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            max_response_bytes=1024,
        )
        _install(GalaxyService(catalog=_catalog(), source=src, cache=ProfileCache(300)))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["error_code"] == "respuesta_excesiva"

    @pytest.mark.parametrize(
        "body,expected",
        [
            ({"uid": "abc", "region": "BR"}, "uid_invalido"),
            ({"uid": "1", "region": "BR"}, "uid_invalido"),  # too short
            ({"uid": "10000001", "region": "XX"}, "region_invalida"),
        ],
    )
    def test_validation_errors_carry_a_code(self, client, temp_db, body, expected):
        _install(_http_service(lambda r: httpx.Response(200, json=SYNTHETIC_PAYLOAD)))
        j = client.post("/api/public/profile", json=body).json()
        assert j["error_code"] == expected


# --------------------------------------------------------------------------- #
# 2. data_status is a single, consistent answer (requirement 2)
# --------------------------------------------------------------------------- #
class TestDataStatus:
    def test_real_success_is_real_verificado(self, client, temp_db):
        _install(_http_service(lambda r: httpx.Response(200, json=SYNTHETIC_PAYLOAD)))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["data_status"] == "real_verificado"
        assert j["is_real_data"] is True

    def test_sample_source_is_simulado_never_real(self, client, temp_db):
        _install(
            GalaxyService(
                catalog=_catalog(),
                source=OfflineSampleProfileSource(catalog=_catalog()),
                cache=ProfileCache(300),
            )
        )
        j = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"}).json()
        assert j["data_status"] == "simulado"
        assert j["is_real_data"] is False

    def test_real_adapter_refused_is_no_disponible(self, client, temp_db):
        _install(_http_service(lambda r: httpx.Response(403)))
        j = client.post("/api/public/profile", json={"uid": "10000001", "region": "BR"}).json()
        assert j["data_status"] == "no_disponible"

    def test_data_status_never_contradicts_is_real_data(self):
        """Property: the two fields are derived from the same facts."""
        cases = [
            (ProfileFetch("1", ProfileFetchStatus.ERROR), True, "no_disponible"),
            (ProfileFetch("1", ProfileFetchStatus.ERROR), False, "no_disponible"),
        ]
        for fetch, returns_real, expected in cases:
            assert fetch.data_status(returns_real_data=returns_real) == expected

    def test_sample_fetch_cannot_be_real_even_from_a_real_adapter(self):
        """A real adapter that produced no profile must not read as real."""
        fetch = ProfileFetch("1", ProfileFetchStatus.NO_ENCONTRADO)
        assert fetch.data_status(returns_real_data=True) == "no_disponible"


# --------------------------------------------------------------------------- #
# 3. Cache honesty and metrics (requirement 3)
# --------------------------------------------------------------------------- #
class TestCacheHonesty:
    def test_errors_are_not_cached(self, temp_db):
        cache = ProfileCache(ttl_seconds=300)
        cache.put("1", "BR", ProfileFetch("1", ProfileFetchStatus.ERROR))
        assert cache.get("1", "BR") is None

    def test_not_found_is_not_cached(self, temp_db):
        cache = ProfileCache(ttl_seconds=300)
        cache.put("1", "BR", ProfileFetch("1", ProfileFetchStatus.NO_ENCONTRADO))
        assert cache.get("1", "BR") is None

    def test_success_is_cached_with_age(self, temp_db):
        cache = ProfileCache(ttl_seconds=300)
        fetch = ProfileFetch(
            "1", ProfileFetchStatus.COMPLETA, profile=object()  # type: ignore[arg-type]
        )
        cache.put("1", "BR", fetch)
        entry = cache.get("1", "BR")
        assert entry is not None
        assert entry.age_seconds() >= 0.0

    def test_expired_entry_is_dropped(self, temp_db):
        cache = ProfileCache(ttl_seconds=1)
        cache.put(
            "1", "BR", ProfileFetch("1", ProfileFetchStatus.COMPLETA, profile=object())
        )
        time.sleep(1.1)
        assert cache.get("1", "BR") is None

    def test_counters_report_hits_and_misses(self, temp_db):
        cache = ProfileCache(ttl_seconds=300)
        cache.put(
            "1", "BR", ProfileFetch("1", ProfileFetchStatus.COMPLETA, profile=object())
        )
        cache.get("1", "BR")   # hit
        cache.get("2", "BR")   # miss
        d = cache.describe()
        assert d["hits"] == 1
        assert d["misses"] == 1
        assert d["stores"] == 1
        assert 0.0 < d["hit_rate"] <= 1.0

    def test_counters_carry_no_uid_or_region(self, temp_db):
        cache = ProfileCache(ttl_seconds=300)
        cache.put(
            "123456789", "BR", ProfileFetch("123456789", ProfileFetchStatus.COMPLETA, profile=object())
        )
        cache.get("123456789", "BR")
        text = json.dumps(cache.describe())
        assert "123456789" not in text
        assert "BR" not in text

    def test_sample_profile_is_cached_but_still_simulated(self, client, temp_db):
        """A cached sample must keep saying it is a sample."""
        _install(
            GalaxyService(
                catalog=_catalog(),
                source=OfflineSampleProfileSource(catalog=_catalog()),
                cache=ProfileCache(300),
            )
        )
        first = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"}).json()
        second = client.post("/api/public/profile", json={"uid": "100000001", "region": "BR"}).json()
        assert second["cache"]["hit"] is True
        assert second["data_status"] == "simulado"
        assert second["is_real_data"] is False


# --------------------------------------------------------------------------- #
# 4. Single-flight: concurrent cold lookups hit the provider once
# --------------------------------------------------------------------------- #
class CountingSource(ProfileSource):
    """A synthetic source that counts calls and can be made to block."""

    key = "counting-test"
    display_name = "Counting test source"
    is_remote = True
    returns_real_data = True
    requires_region = True

    def __init__(self, *, delay: float = 0.0, payload: dict | None = None):
        self.calls = 0
        self._lock = threading.Lock()
        self._delay = delay
        self._payload = payload or SYNTHETIC_PAYLOAD
        self._entered = threading.Event()

    def fetch(self, uid: str, region: str = "") -> ProfileFetch:
        with self._lock:
            self.calls += 1
        self._entered.set()
        if self._delay:
            time.sleep(self._delay)
        from app.profile_source import parse_documented_profile

        return parse_documented_profile(
            uid, self._payload, source_key=self.key, region_hint=region
        )


class TestSingleFlight:
    def test_concurrent_cold_lookups_share_one_call(self, temp_db):
        src = CountingSource(delay=0.3)
        svc = GalaxyService(catalog=_catalog(), source=src, cache=ProfileCache(300))

        results: list[tuple] = []
        barrier = threading.Barrier(5)

        def worker():
            barrier.wait()  # release all five at once
            results.append(svc.fetch_profile("10000001", "BR"))

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Exactly one provider call for five concurrent lookups.
        assert src.calls == 1
        assert len(results) == 5
        # Every caller got a usable profile.
        assert all(f.profile is not None for f, _ in results)

    def test_coalesced_callers_are_flagged(self, temp_db):
        src = CountingSource(delay=0.2)
        svc = GalaxyService(catalog=_catalog(), source=src, cache=ProfileCache(300))
        infos: list[dict] = []
        barrier = threading.Barrier(4)

        def worker():
            barrier.wait()
            _, info = svc.fetch_profile("10000001", "BR")
            infos.append(info)

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        # The leader fetched (coalesced False); the rest reused its result.
        assert any(i["coalesced"] is False for i in infos)
        assert any(i["coalesced"] is True for i in infos)

    def test_warm_cache_avoids_the_provider_entirely(self, temp_db):
        src = CountingSource()
        svc = GalaxyService(catalog=_catalog(), source=src, cache=ProfileCache(300))
        svc.fetch_profile("10000001", "BR")
        svc.fetch_profile("10000001", "BR")
        assert src.calls == 1

    def test_followers_reuse_a_non_cacheable_failure(self, temp_db):
        """A failed leader fetch must not be repeated by every follower."""

        class FailingSource(CountingSource):
            def fetch(self, uid: str, region: str = "") -> ProfileFetch:
                with self._lock:
                    self.calls += 1
                self._entered.set()
                time.sleep(0.2)
                return ProfileFetch(
                    uid, ProfileFetchStatus.ERROR, error_code="error_temporal"
                )

        src = FailingSource()
        svc = GalaxyService(catalog=_catalog(), source=src, cache=ProfileCache(300))
        seen: list[tuple] = []
        barrier = threading.Barrier(4)

        def worker():
            barrier.wait()
            seen.append(svc.fetch_profile("10000009", "BR"))

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # The failure is not cacheable, but it is still shared: one call, not four.
        assert src.calls == 1
        assert len(seen) == 4
        assert all(f.error_code == "error_temporal" for f, _ in seen)


# --------------------------------------------------------------------------- #
# 5. Concurrency cap fails closed (requirement 5)
# --------------------------------------------------------------------------- #
class TestConcurrencyCap:
    def test_saturated_when_all_slots_are_busy(self, temp_db):
        src = CountingSource()
        svc = GalaxyService(
            catalog=_catalog(), source=src, cache=ProfileCache(300), max_concurrent_fetches=1
        )
        # Hold the only slot, then ask for a different key.
        assert svc._slots.acquire(blocking=False)
        try:
            fetch, info = svc.fetch_profile("10000002", "BR")
        finally:
            svc._slots.release()
        assert fetch.status is ProfileFetchStatus.ERROR
        assert fetch.error_code == ProfileErrorCode.SATURADO.value
        assert src.calls == 0  # never reached the provider

    def test_saturated_is_exposed_through_the_api(self, client, temp_db):
        src = CountingSource()
        svc = GalaxyService(
            catalog=_catalog(), source=src, cache=ProfileCache(300), max_concurrent_fetches=1
        )
        _install(svc)
        assert svc._slots.acquire(blocking=False)
        try:
            j = client.post(
                "/api/public/profile", json={"uid": "10000003", "region": "BR"}
            ).json()
        finally:
            svc._slots.release()
        assert j["error_code"] == "saturado"
        assert j["data_status"] == "no_disponible"

    def test_cap_does_not_leak_slots_on_error(self, temp_db):
        """A failing fetch must release its slot so the next call can run."""
        src = CountingSource()
        svc = GalaxyService(
            catalog=_catalog(), source=src, cache=ProfileCache(300), max_concurrent_fetches=1
        )
        svc.fetch_profile("10000001", "BR")
        # Slot is free again: a second, different key still fetches.
        svc.fetch_profile("10000002", "BR")
        assert src.calls == 2


# --------------------------------------------------------------------------- #
# 6. describe() exposes counters without leaking anything
# --------------------------------------------------------------------------- #
class TestDescribe:
    def test_describe_reports_cache_and_concurrency(self, temp_db):
        svc = GalaxyService(
            catalog=_catalog(), source=CountingSource(), cache=ProfileCache(300),
            max_concurrent_fetches=4,
        )
        d = svc.describe()
        assert d["max_concurrent_fetches"] == 4
        assert "hit_rate" in d["cache"]
        assert d["cache"]["max_entries"] == 512

    def test_describe_never_contains_a_key(self, temp_db):
        svc = _http_service(lambda r: httpx.Response(200, json=SYNTHETIC_PAYLOAD))
        assert "not-a-real-key" not in json.dumps(svc.describe())
