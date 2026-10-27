"""Provider registry.

Maps a config key to an adapter instance. The registry only ever contains
adapters that are safe to run in this repository. There is intentionally no
Garena adapter and no third-party "like seller" adapter: see the research
report for why those cannot be integrated responsibly.

It also holds the *profile resolver* registry. Resolvers are read-only and are
what makes "type only a UID" possible; they are separate from providers because
reading a profile and dispatching likes are different capabilities with very
different risk profiles.
"""

from __future__ import annotations

from .base import CounterReading, DispatchResult, LikeProvider, ProviderError
from .profile import (
    FAILED_STATUSES,
    OfflineCatalogResolver,
    ProfileResolver,
    ProfileResult,
    ResolutionStatus,
)
from .remote_profile import RemoteProfileResolver
from .simulated import SimulatedProvider

_REGISTRY: dict[str, LikeProvider] = {}
_RESOLVERS: dict[str, ProfileResolver] = {}


def register(provider: LikeProvider) -> None:
    _REGISTRY[provider.key] = provider


def get_provider(key: str) -> LikeProvider:
    if key not in _REGISTRY:
        raise ProviderError(
            "proveedor_desconocido",
            f"Proveedor no registrado: {key}. Disponibles: {', '.join(sorted(_REGISTRY))}.",
        )
    return _REGISTRY[key]


def list_providers() -> list[LikeProvider]:
    return list(_REGISTRY.values())


def reset_registry_for_tests() -> None:
    _REGISTRY.clear()
    register(SimulatedProvider())
    reset_resolvers_for_tests()


# Default registry: simulated only.
register(SimulatedProvider())


# --------------------------------------------------------------------------- #
# Profile resolvers (read-only)
# --------------------------------------------------------------------------- #
def register_resolver(resolver: ProfileResolver) -> None:
    _RESOLVERS[resolver.key] = resolver


def get_resolver(key: str) -> ProfileResolver:
    if key not in _RESOLVERS:
        raise ProviderError(
            "resolver_desconocido",
            f"Resolver no registrado: {key}. Disponibles: "
            f"{', '.join(sorted(_RESOLVERS))}.",
        )
    return _RESOLVERS[key]


def list_resolvers() -> list[ProfileResolver]:
    return list(_RESOLVERS.values())


def active_resolver() -> ProfileResolver:
    """The resolver selected by ``LIKES999_PROFILE_RESOLVER``.

    Falls back to the offline catalog if the configured key is unknown, so a
    typo can never silently enable a network path.
    """
    from ..config import settings

    if settings.profile_resolver == "remote-http":
        # Build from settings so the key/base URL come from the environment,
        # never from the repository. Unconfigured -> it reports INDETERMINADA.
        return RemoteProfileResolver(
            base_url=settings.profile_api_base_url,
            api_key=settings.profile_api_key,
        )
    return _RESOLVERS.get(settings.profile_resolver) or _RESOLVERS["offline-catalog"]


def reset_resolvers_for_tests() -> None:
    _RESOLVERS.clear()
    register_resolver(OfflineCatalogResolver())
    register_resolver(RemoteProfileResolver())


# Default resolver registry: offline catalog is active unless configured
# otherwise. The remote resolver is present but unconfigured, so it reports
# INDETERMINADA rather than making any network call.
register_resolver(OfflineCatalogResolver())
register_resolver(RemoteProfileResolver())

__all__ = [
    "CounterReading",
    "DispatchResult",
    "FAILED_STATUSES",
    "LikeProvider",
    "OfflineCatalogResolver",
    "ProfileResolver",
    "ProfileResult",
    "ProviderError",
    "RemoteProfileResolver",
    "ResolutionStatus",
    "SimulatedProvider",
    "active_resolver",
    "get_provider",
    "get_resolver",
    "list_providers",
    "list_resolvers",
    "register",
    "register_resolver",
    "reset_registry_for_tests",
    "reset_resolvers_for_tests",
]
