"""Core domain types for LIKES 999.

The most important invariant in this codebase lives here: a request may only
reach ``RequestStatus.CONFIRMADO`` when there is *verified* before/after
evidence that likes were actually added. Provider self-reports are never
treated as proof.
"""

from __future__ import annotations

from enum import Enum


class RequestStatus(str, Enum):
    """Lifecycle of a like request.

    Ordered from "nothing happened" to "proven result". The names are part of
    the public contract with the Android app, so they are stable.
    """

    #: Dry run. No provider was contacted and nothing was sent.
    SIMULADO = "simulado"
    #: Validated and accepted into the queue, not yet dispatched.
    SOLICITADO = "solicitado"
    #: Dispatched; the provider acknowledged receipt of the operation.
    ENVIADO = "enviado"
    #: Likes were independently verified to have been added (before < after).
    CONFIRMADO = "confirmado"
    #: The provider reported success but no independent evidence exists.
    NO_CONFIRMADO = "no_confirmado"
    #: The operation failed at the provider or transport layer.
    FALLIDO = "fallido"
    #: Rejected by our own validation, limits or deduplication rules.
    RECHAZADO = "rechazado"


#: Statuses that represent a proven, evidence-backed outcome.
PROVEN_STATUSES = frozenset({RequestStatus.CONFIRMADO})

#: Statuses that must never be presented to a user as a confirmed delivery.
UNPROVEN_STATUSES = frozenset(
    {
        RequestStatus.SIMULADO,
        RequestStatus.SOLICITADO,
        RequestStatus.ENVIADO,
        RequestStatus.NO_CONFIRMADO,
        RequestStatus.FALLIDO,
        RequestStatus.RECHAZADO,
    }
)


class ProviderOutcome(str, Enum):
    """What a provider adapter reported, before our verification step."""

    #: Provider accepted the operation. NOT proof that likes were added.
    ACEPTADO = "aceptado"
    #: Provider rejected the operation (quota, bad uid, maintenance...).
    RECHAZADO = "rechazado"
    #: Transport or provider-side error.
    ERROR = "error"
    #: Dry run: adapter deliberately performed no side effect.
    SIMULADO = "simulado"


class VerificationOutcome(str, Enum):
    """Result of the independent verification step."""

    #: before < after and the delta was measured on the same uid/region.
    CONFIRMADO = "confirmado"
    #: Provider reported success, but no measurable delta was observed.
    SIN_CAMBIO = "sin_cambio"
    #: We could not read the counter at all (no reader available / offline).
    NO_VERIFICABLE = "no_verificable"
    #: The counter moved, but the only reader is the provider that dispatched,
    #: which the gateway does not accept as independent verification. The delta
    #: is recorded; it is not attributed.
    NO_INDEPENDIENTE = "no_independiente"


class RequestSource(str, Enum):
    ANDROID_APP = "android_app"
    ADMIN_PANEL = "admin_panel"
    WHATSAPP_BOT = "whatsapp_bot"
    API_CLIENT = "api_client"


class Role(str, Enum):
    """Authorization roles for API clients.

    Roles are ordered by privilege: ``viewer`` < ``operator`` < ``admin``.
    Endpoints declare the minimum role they require.
    """

    #: Read-only: may look up requests and metrics, may not submit.
    VIEWER = "viewer"
    #: May submit like requests and read the results of its own traffic.
    OPERATOR = "operator"
    #: Full access, including listing/creating/revoking API clients.
    ADMIN = "admin"


#: Privilege ordering used for "at least this role" checks.
_ROLE_RANK: dict[str, int] = {
    Role.VIEWER.value: 10,
    Role.OPERATOR.value: 20,
    Role.ADMIN.value: 30,
}


def role_rank(role: str) -> int:
    """Numeric rank of a role; unknown roles rank below everything."""
    return _ROLE_RANK.get(role, 0)


def role_at_least(role: str, minimum: Role) -> bool:
    """True when ``role`` is at least as privileged as ``minimum``."""
    return role_rank(role) >= role_rank(minimum.value)
