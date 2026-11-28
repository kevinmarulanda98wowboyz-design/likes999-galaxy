"""LIKES999 internal supply layer.

Public entry points:

* :func:`get_supply_store` — lazy SQLite registry/points/assignment store.
* :class:`SupplyStore` — explicit store for tests or alternate state homes.
* :mod:`app.supply.engine` — pure, explainable assignment policy.

The layer is **not** a real delivery mechanism. It selects a declared internal
provider and reserves internal points; the provider adapter still passes the
authorization gate in ``app.providers`` before any side effect.
"""

from .engine import Candidate, evaluate, rank
from .models import (
    Assignment,
    AssignmentDecision,
    AssignmentState,
    InternalProvider,
    PointBalance,
    PointEntry,
    ProviderState,
    ProviderType,
    Service,
    ServiceState,
)
from .store import SupplyStore, get_supply_store, reset_supply_store_for_tests

__all__ = [
    "Assignment",
    "AssignmentDecision",
    "AssignmentState",
    "Candidate",
    "InternalProvider",
    "PointBalance",
    "PointEntry",
    "ProviderState",
    "ProviderType",
    "Service",
    "ServiceState",
    "SupplyStore",
    "evaluate",
    "get_supply_store",
    "rank",
    "reset_supply_store_for_tests",
]
