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
from .template import TemplateLikeProvider

_REGISTRY: dict[str, LikeProvider] = {}
_RESOLVERS: dict[str, ProfileResolver] = {}


def register(provider: LikeProvider) -> None:
    """Add an adapter to the registry, refusing unsafe ones outright.

    Two refusals happen here, at registration time, so an unsafe adapter cannot
    even be *listed*:

    * an adapter that requires the player's password (forbidden by the project);
    * an adapter that claims ``authorized`` without an
      ``authorization_reference`` to point at.
    """
    if getattr(provider, "requires_player_password", False):
        raise ProviderError(
            "proveedor_prohibido",
            f"El proveedor '{provider.key}' requiere la contrasena del jugador, "
            "que este proyecto prohibe de forma explicita.",
        )
    if provider.authorized and not provider.authorization_reference:
        raise ProviderError(
            "autorizacion_sin_referencia",
            f"El proveedor '{provider.key}' se declara autorizado pero no indica "
            "ninguna referencia de autorizacion verificable.",
        )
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


def dispatch_allowed(provider: LikeProvider) -> tuple[bool, str]:
    """Whether a *real* dispatch may proceed for ``provider``.

    Returns ``(True, "")`` when it is safe to perform a real side effect, or
    ``(False, reason)`` when the service must refuse. The rule is deliberately
    fail-closed: a real side effect requires the adapter to be explicitly
    authorized *and* to name the authorization. Anything else is refused.
    """
    if not provider.performs_real_side_effects:
        # Nothing real happens (simulated adapter); the dry-run flag governs.
        return (True, "")
    if not provider.authorized:
        return (
            False,
            f"El proveedor '{provider.key}' no esta autorizado para enviar likes "
            "reales; el envio permanece desactivado.",
        )
    if not provider.authorization_reference:
        return (
            False,
            f"El proveedor '{provider.key}' no acredita una referencia de "
            "autorizacion verificable.",
        )
    return (True, "")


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
            timeout=settings.profile_api_timeout_seconds,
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
    "TemplateLikeProvider",
    "active_resolver",
    "dispatch_allowed",
    "get_provider",
    "get_resolver",
    "list_providers",
    "list_resolvers",
    "register",
    "register_resolver",
    "reset_registry_for_tests",
    "reset_resolvers_for_tests",
]
