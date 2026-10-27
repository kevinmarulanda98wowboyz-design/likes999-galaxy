"""Provider registry.

Maps a config key to an adapter instance. The registry only ever contains
adapters that are safe to run in this repository. There is intentionally no
Garena adapter and no third-party "like seller" adapter: see the research
report for why those cannot be integrated responsibly.
"""

from __future__ import annotations

from .base import CounterReading, DispatchResult, LikeProvider, ProviderError
from .simulated import SimulatedProvider

_REGISTRY: dict[str, LikeProvider] = {}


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


# Default registry: simulated only.
register(SimulatedProvider())

__all__ = [
    "CounterReading",
    "DispatchResult",
    "LikeProvider",
    "ProviderError",
    "SimulatedProvider",
    "get_provider",
    "list_providers",
    "register",
    "reset_registry_for_tests",
]
