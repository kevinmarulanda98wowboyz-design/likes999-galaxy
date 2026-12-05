"""Data model for LIKES999's own supply layer.

The supply layer is intentionally separate from user credits:

* **User credits** are the commercial wallet in ``app.credits``.
* **Supply points** are non-monetary capacity units owned by an internal
  provider. They are consumed when an operation is assigned and are never
  shown as a user balance.

No field here represents a real delivery. ``real_capacity`` is a declaration;
the authorization gate in ``app.providers`` still decides whether an adapter may
perform a side effect.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum


class ProviderState(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    PAUSED = "paused"
    MAINTENANCE = "maintenance"
    EXHAUSTED = "exhausted"
    RESTRICTED = "restricted"


class ProviderType(str, Enum):
    SIMULATED = "simulated"
    INTERNAL = "internal"
    AUTHORIZED_EXTERNAL = "authorized_external"


class ServiceState(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    RETIRED = "retired"


class AssignmentState(str, Enum):
    ASSIGNED = "assigned"
    PROCESSING = "processing"
    AWAITING_VERIFICATION = "awaiting_verification"
    CONFIRMED = "confirmed"
    SIMULATED = "simulated"
    FAILED = "failed"
    UNCERTAIN = "uncertain"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


#: Assignment states that still hold capacity and points.
ACTIVE_ASSIGNMENT_STATES = frozenset(
    {
        AssignmentState.ASSIGNED.value,
        AssignmentState.PROCESSING.value,
        AssignmentState.AWAITING_VERIFICATION.value,
        AssignmentState.UNCERTAIN.value,
    }
)

#: States that have already settled.
SETTLED_ASSIGNMENT_STATES = frozenset(
    {
        AssignmentState.CONFIRMED.value,
        AssignmentState.SIMULATED.value,
        AssignmentState.FAILED.value,
        AssignmentState.CANCELLED.value,
        AssignmentState.REFUNDED.value,
    }
)


@dataclass
class InternalProvider:
    id: str
    name: str
    provider_type: str = ProviderType.SIMULATED.value
    state: str = ProviderState.ACTIVE.value
    adapter_key: str = "simulated"
    regions: tuple[str, ...] = ("BR", "SAC", "US", "NA")
    capacity_available: int = 0
    capacity_max: int = 0
    #: ``orders`` cuenta pedidos; ``likes`` cuenta la cantidad pedida.
    capacity_unit: str = "orders"
    max_concurrent: int = 1
    estimated_seconds: int = 5
    cooldown_seconds: int = 0
    priority: int = 100
    internal_cost_points: int = 1
    real_capacity: bool = False
    authorized: bool = False
    authorization_reference: str = ""
    health: str = "ok"
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""
    #: T-08: ``guest_pool`` u otra familia de adaptador. Vacio = no declarado.
    kind: str = ""
    #: ``tolerated`` no es un contrato: habilita el pool, nunca el cobro.
    authorization: str = ""

    @property
    def is_active(self) -> bool:
        return self.state == ProviderState.ACTIVE.value

    @property
    def supports_real_capacity(self) -> bool:
        return bool(self.real_capacity)

    def to_dict(self, *, include_authorization: bool = False) -> dict:
        data = asdict(self)
        data["regions"] = list(self.regions)
        if not include_authorization:
            data["authorization_reference"] = ""
            data["authorization_present"] = bool(self.authorization_reference)
        return data


@dataclass
class Service:
    id: str
    name: str
    description: str = ""
    category: str = "likes"
    platform: str = "freefire"
    operation_type: str = "like"
    region: str = "*"
    min_amount: int = 1
    max_amount: int = 6000
    commercial_price: int = 0
    currency: str = "credits"
    commercial_unit: str = "credits"
    internal_cost_points: int = 1
    estimated_seconds: int = 5
    cooldown_seconds: int = 0
    state: str = ServiceState.ACTIVE.value
    requirements: tuple[str, ...] = ("uid",)
    provider_ids: tuple[str, ...] = ()
    created_at: str = ""
    updated_at: str = ""

    @property
    def is_active(self) -> bool:
        return self.state == ServiceState.ACTIVE.value

    def to_dict(self) -> dict:
        data = asdict(self)
        data["requirements"] = list(self.requirements)
        data["provider_ids"] = list(self.provider_ids)
        return data


@dataclass
class Assignment:
    id: str
    order_id: str
    service_id: str
    provider_id: str
    state: str = AssignmentState.ASSIGNED.value
    points_cost: int = 0
    #: Cantidad pedida. Es lo que se devuelve al fallar si la unidad es ``likes``.
    amount: int = 1
    reason: str = ""
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PointBalance:
    provider_id: str
    balance: int = 0
    reserved: int = 0
    updated_at: str = ""

    @property
    def total(self) -> int:
        return int(self.balance) + int(self.reserved)

    def to_dict(self) -> dict:
        return {
            "provider_id": self.provider_id,
            "balance": self.balance,
            "reserved": self.reserved,
            "total": self.total,
            "updated_at": self.updated_at,
        }


@dataclass
class PointEntry:
    id: int
    provider_id: str
    order_id: str
    reason: str
    amount: int
    balance_after: int
    reserved_after: int
    idempotency_key: str = ""
    created_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AssignmentDecision:
    assigned: bool
    reason: str = ""
    assignment: Assignment | None = None
    provider: InternalProvider | None = None
    service: Service | None = None
    score: float = 0.0
    candidates: tuple[dict, ...] = ()

    def to_dict(self) -> dict:
        return {
            "assigned": self.assigned,
            "reason": self.reason,
            "assignment": self.assignment.to_dict() if self.assignment else None,
            "provider": self.provider.to_dict() if self.provider else None,
            "service": self.service.to_dict() if self.service else None,
            "score": self.score,
            "candidates": list(self.candidates),
        }


__all__ = [
    "ACTIVE_ASSIGNMENT_STATES",
    "SETTLED_ASSIGNMENT_STATES",
    "Assignment",
    "AssignmentDecision",
    "AssignmentState",
    "InternalProvider",
    "PointBalance",
    "PointEntry",
    "ProviderState",
    "ProviderType",
    "Service",
    "ServiceState",
]
