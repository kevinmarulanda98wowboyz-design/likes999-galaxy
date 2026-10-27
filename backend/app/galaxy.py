"""GALAXY services: catalog + profile lookups with a small TTL cache.

This module owns the process-wide catalog and profile-source instances so the
API layer stays thin. It also holds the profile cache, for two reasons:

* **Cost and rate limits.** The documented profile services are metered, so
  repeating a lookup for the same (uid, region) inside the TTL window would
  burn quota for no new information.
* **Honesty.** The cache reports its age and remaining TTL, so a client can
  show "dato en cache de hace 2 min" instead of implying it just fetched it.

The cache is in-process and bounded. It is deliberately not a database: losing
it on restart costs one upstream call, and it never holds anything we would
want to keep — a profile is public data with a short useful life.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from .catalog import ICON_CDN_TEMPLATE, ItemCatalog
from .config import settings
from .player_profile import ProfileFetch
from .profile_source import (
    HttpProfileSource,
    OfflineSampleProfileSource,
    ProfileService,
    ProfileSource,
)

#: Maximum cached profiles. Small on purpose: a bounded cache cannot grow into
#: an unbounded memory leak from a hostile client hammering unique UIDs.
_MAX_CACHE_ENTRIES = 512


@dataclass
class CachedProfile:
    fetch: ProfileFetch
    stored_at: float

    def age_seconds(self, now: float | None = None) -> float:
        return max(0.0, (now or time.monotonic()) - self.stored_at)


class ProfileCache:
    """Bounded, TTL'd, thread-safe cache for profile fetches.

    Only *successful* fetches are cached. An error or a "not found" is not
    stored, so a transient upstream failure cannot pin a bad answer for the
    whole TTL window.
    """

    def __init__(self, ttl_seconds: int, *, max_entries: int = _MAX_CACHE_ENTRIES):
        self._ttl = max(0, int(ttl_seconds))
        self._max = max(1, int(max_entries))
        self._entries: dict[tuple[str, str], CachedProfile] = {}
        self._lock = threading.Lock()

    @property
    def ttl_seconds(self) -> int:
        return self._ttl

    def get(self, uid: str, region: str) -> CachedProfile | None:
        if self._ttl == 0:
            return None
        key = (uid, region)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if entry.age_seconds() >= self._ttl:
                # Expired: drop it so the next lookup refetches.
                del self._entries[key]
                return None
            return entry

    def put(self, uid: str, region: str, fetch: ProfileFetch) -> None:
        if self._ttl == 0 or not fetch.found:
            return
        key = (uid, region)
        with self._lock:
            if key not in self._entries and len(self._entries) >= self._max:
                # Evict the oldest entry; insertion order is not age order, so
                # find the minimum explicitly.
                oldest = min(self._entries, key=lambda k: self._entries[k].stored_at)
                del self._entries[oldest]
            self._entries[key] = CachedProfile(fetch=fetch, stored_at=time.monotonic())

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def describe(self) -> dict:
        with self._lock:
            size = len(self._entries)
        return {"ttl_seconds": self._ttl, "entries": size, "max_entries": self._max}


class GalaxyService:
    """Facade over the catalog and the active profile source."""

    def __init__(
        self,
        *,
        catalog: ItemCatalog | None = None,
        source: ProfileSource | None = None,
        cache: ProfileCache | None = None,
    ) -> None:
        self._catalog = catalog if catalog is not None else _load_catalog()
        self._source = source if source is not None else build_source(self._catalog)
        self._cache = cache if cache is not None else ProfileCache(
            settings.profile_cache_ttl_seconds
        )
        self._service = ProfileService(self._source, self._catalog)

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def catalog(self) -> ItemCatalog:
        return self._catalog

    @property
    def source(self) -> ProfileSource:
        return self._source

    @property
    def cache(self) -> ProfileCache:
        return self._cache

    def describe(self) -> dict:
        return {
            "source": self._source.describe(),
            "catalog": self._catalog.stats().to_dict(),
            "cache": self._cache.describe(),
            "icon_cdn_template": ICON_CDN_TEMPLATE,
        }

    # ------------------------------------------------------------------ #
    # Profile
    # ------------------------------------------------------------------ #
    def fetch_profile(self, uid: str, region: str = "", *, use_cache: bool = True) -> tuple[ProfileFetch, dict]:
        """Return ``(fetch, cache_info)``.

        ``cache_info`` reports ``hit``, ``age_seconds`` and ``ttl_seconds`` so
        the caller can state plainly where the data came from and how old it is.
        """
        cache_key_region = (region or "").upper()
        if use_cache:
            cached = self._cache.get(uid, cache_key_region)
            if cached is not None:
                return cached.fetch, {
                    "hit": True,
                    "age_seconds": round(cached.age_seconds(), 1),
                    "ttl_seconds": self._cache.ttl_seconds,
                    "remaining_seconds": round(
                        max(0.0, self._cache.ttl_seconds - cached.age_seconds()), 1
                    ),
                }

        fetch = self._service.fetch(uid, cache_key_region)
        self._cache.put(uid, cache_key_region, fetch)
        return fetch, {
            "hit": False,
            "age_seconds": 0.0,
            "ttl_seconds": self._cache.ttl_seconds,
            "remaining_seconds": float(self._cache.ttl_seconds),
        }

    def reset_cache(self) -> None:
        self._cache.clear()

    # ------------------------------------------------------------------ #
    # Catalog
    # ------------------------------------------------------------------ #
    def catalog_stats(self) -> dict:
        return self._catalog.stats().to_dict()


def _load_catalog() -> ItemCatalog:
    """Load the catalog from the configured path, tolerating its absence."""
    return ItemCatalog.from_file(settings.catalog_path)


def build_source(catalog: ItemCatalog) -> ProfileSource:
    """Build the configured profile source.

    ``remote-http`` is built from environment settings only, so no credential
    ever lives in the repository, and an unconfigured remote source reports
    ``no_consultado`` rather than making a network call.
    """
    if settings.profile_source == "remote-http":
        return HttpProfileSource(
            base_url=settings.profile_api_base_url,
            api_key=settings.profile_api_key,
            catalog=catalog,
            timeout=settings.profile_api_timeout_seconds,
        )
    return OfflineSampleProfileSource(catalog=catalog)


# --------------------------------------------------------------------------- #
# Process-wide singleton
# --------------------------------------------------------------------------- #
_service: GalaxyService | None = None
_service_lock = threading.Lock()


def get_galaxy_service() -> GalaxyService:
    """Lazily build the process-wide service. Tests call :func:`set_galaxy_service`."""
    global _service
    if _service is None:
        with _service_lock:
            if _service is None:
                _service = GalaxyService()
    return _service


def set_galaxy_service(service: GalaxyService | None) -> None:
    """Override the singleton (tests, or a reload after changing settings)."""
    global _service
    with _service_lock:
        _service = service
