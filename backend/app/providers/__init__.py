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

from .base import (
    CounterReading,
    DispatchResult,
    LikeProvider,
    ProviderError,
    StatusQueryResult,
)
from .conformance import (
    CONTRACT,
    CheckResult,
    ConformanceReport,
    ContractField,
    ProviderContract,
    build_http_transport,
    run_conformance,
)
from .native import (
    DispatchTransport,
    HttpJsonTransport,
    Likes999NativeProvider,
    NativeOperationState,
    NullTransport,
    TransportAccepted,
    TransportError,
)
from .profile import (
    FAILED_STATUSES,
    MeterProfileResolver,
    OfflineCatalogResolver,
    ProfileResolver,
    ProfileResult,
    ResolutionStatus,
)
from .discovery import (
    KINDS as DISCOVERY_KINDS,
    LEVELS as DISCOVERY_LEVELS,
    Evidence as DiscoveryEvidence,
    ProviderRecord as DiscoveryRecord,
    by_key as discovery_by_key,
    catalog as discovery_catalog,
    comparable as discovery_comparable,
)
from .response_schema import (
    VERDICTS as RESPONSE_VERDICTS,
    NormalizedResponse,
    detect_shape,
    explain_fields,
    normalize,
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


def build_configured_provider() -> LikeProvider | None:
    """Build the real dispatch adapter from the environment, if configured.

    This mirrors :func:`active_resolver`: the *values* (base URL, key, paths,
    authorization reference) come from the environment, never from the
    repository. Returns ``None`` when nothing real is configured, so the
    registry keeps only ``simulated``.

    Fail-closed by construction: the adapter is only returned when **all** of
    base URL, key, read path and dispatch path are present. Even then it is
    built with ``authorized`` set from the presence of an authorization
    reference, and the pipeline's own ``dispatch_allowed`` gate still has the
    final say. A missing authorization reference therefore yields an inert
    adapter, never a live one.
    """
    from ..config import settings

    if not (
        settings.provider_base_url
        and settings.provider_api_key
        and settings.provider_read_path
        and settings.provider_dispatch_path
    ):
        return None

    provider = TemplateLikeProvider(
        base_url=settings.provider_base_url,
        api_key=settings.provider_api_key,
        read_path=settings.provider_read_path,
        dispatch_path=settings.provider_dispatch_path,
        authorized=bool(settings.provider_authorization_reference),
        authorization_reference=settings.provider_authorization_reference,
        timeout=settings.provider_timeout_seconds,
    )
    if settings.provider_regions:
        provider.regions = tuple(settings.provider_regions)
    return provider


def build_native_provider() -> LikeProvider | None:
    """Build our own provider when the configuration asks for it.

    Returns ``None`` unless ``LIKES999_PROVIDER=native``. Even then the provider
    is built with an :class:`HttpJsonTransport` only when a base URL, a key and
    both paths are configured; otherwise it is built with :class:`NullTransport`
    and therefore *inert* (it refuses every real dispatch). The authorization
    reference, as everywhere else, is what decides whether the pipeline's own
    ``dispatch_allowed`` gate will let a real side effect through.
    """
    from ..config import settings

    if settings.active_provider != "native":
        return None

    transport: DispatchTransport
    if (
        settings.provider_base_url
        and settings.provider_api_key
        and settings.provider_read_path
        and settings.provider_dispatch_path
    ):
        transport = HttpJsonTransport(
            base_url=settings.provider_base_url,
            api_key=settings.provider_api_key,
            read_path=settings.provider_read_path,
            dispatch_path=settings.provider_dispatch_path,
            regions=tuple(settings.provider_regions),
            timeout=settings.provider_timeout_seconds,
        )
    else:
        transport = NullTransport()

    return Likes999NativeProvider(
        transport,
        authorized=bool(settings.provider_authorization_reference),
        authorization_reference=settings.provider_authorization_reference,
        regions=tuple(settings.provider_regions),
    )


def reset_registry_for_tests() -> None:
    _REGISTRY.clear()
    register(SimulatedProvider())
    configured = build_configured_provider()
    if configured is not None:
        register(configured)
    native = build_native_provider()
    if native is not None:
        register(native)
    reset_resolvers_for_tests()


# Default registry: simulated only, unless a real provider is configured from
# the environment. The configured adapter is *registered* (so it can be listed
# and selected) but stays inert until its authorization is documented and the
# dry-run flag is lifted -- see ``dispatch_allowed``.
register(SimulatedProvider())
_configured = build_configured_provider()
if _configured is not None:
    register(_configured)
_native = build_native_provider()
if _native is not None:
    register(_native)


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
    register_resolver(MeterProfileResolver())


# Default resolver registry: offline catalog is active unless configured
# otherwise. The remote resolver is present but unconfigured, so it reports
# INDETERMINADA rather than making any network call. The meter resolver only
# reads an existing ``~/.ff_meter.json``.
register_resolver(OfflineCatalogResolver())
register_resolver(RemoteProfileResolver())
register_resolver(MeterProfileResolver())

__all__ = [
    "CounterReading",
    "DispatchResult",
    "FAILED_STATUSES",
    "LikeProvider",
    "MeterProfileResolver",
    "OfflineCatalogResolver",
    "ProfileResolver",
    "ProfileResult",
    "ProviderError",
    "RemoteProfileResolver",
    "ResolutionStatus",
    "SimulatedProvider",
    "StatusQueryResult",
    "TemplateLikeProvider",
    "active_resolver",
    "build_configured_provider",
    "build_native_provider",
    "DispatchTransport",
    "HttpJsonTransport",
    "Likes999NativeProvider",
    "NativeOperationState",
    "NullTransport",
    "TransportAccepted",
    "TransportError",
    "CONTRACT",
    "CheckResult",
    "ConformanceReport",
    "ContractField",
    "ProviderContract",
    "build_http_transport",
    "run_conformance",
    "dispatch_allowed",
    "get_provider",
    "get_resolver",
    "list_providers",
    "list_resolvers",
    "register",
    "register_resolver",
    "reset_registry_for_tests",
    "reset_resolvers_for_tests",
    "DISCOVERY_KINDS",
    "DISCOVERY_LEVELS",
    "DiscoveryEvidence",
    "DiscoveryRecord",
    "discovery_by_key",
    "discovery_catalog",
    "discovery_comparable",
    "RESPONSE_VERDICTS",
    "NormalizedResponse",
    "detect_shape",
    "explain_fields",
    "normalize",
]
