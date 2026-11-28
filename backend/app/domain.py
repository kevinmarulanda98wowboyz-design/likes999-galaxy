"""Core domain types for GRIID.online.

The most important invariant in this codebase lives here: a request may only
reach ``RequestStatus.CONFIRMADO`` when there is *verified* before/after
evidence that likes were actually added. Provider self-reports are never
treated as proof.
"""

from __future__ import annotations

from enum import Enum

#: Tope de likes por solicitud. Lo respetan tanto la validacion del esquema
#: HTTP como la del dominio (``normalize_amount``), y la interfaz usa el mismo
#: numero en el ``max`` del formulario. Se fija en la cuota diaria del plan mas
#: alto (Elite, 6.000) para que ese plan pueda pedirse en una sola solicitud.
MAX_LIKES_PER_REQUEST = 6000


class RequestStatus(str, Enum):
    """Lifecycle of a like request.

    Ordered from "nothing happened" to "proven result". The names are part of
    the public contract with the Android app, so they are stable.
    """

    #: Dry run. No provider was contacted and nothing was sent.
    SIMULADO = "simulado"
    #: Validated and accepted into the queue, not yet dispatched.
    SOLICITADO = "solicitado"
    #: The worker took the operation and is preparing the dispatch.
    PROCESANDO = "procesando"
    #: The worker is performing the provider call. If the process dies here the
    #: outcome is unknown and the operation is never auto-retried.
    DESPACHANDO = "despachando"
    #: Dispatched; the provider acknowledged receipt of the operation.
    ENVIADO = "enviado"
    #: The provider accepted it and we are measuring the counter afterwards.
    ESPERANDO_VERIFICACION = "esperando_verificacion"
    #: Likes were independently verified to have been added (before < after).
    CONFIRMADO = "confirmado"
    #: The provider reported success but no independent evidence exists.
    NO_CONFIRMADO = "no_confirmado"
    #: The operation failed at the provider or transport layer.
    FALLIDO = "fallido"
    #: The outcome is genuinely unknown: a transport failure (timeout, dropped
    #: connection) or a 5xx *after* the dispatch may or may not have reached the
    #: provider. It is neither a confirmed failure nor a success, and it must
    #: never be auto-retried (a retry could duplicate the operation).
    INCIERTO = "incierto"
    #: Rejected by our own validation, limits or deduplication rules.
    RECHAZADO = "rechazado"
    #: Cancelled before any dispatch. It never becomes a delivery.
    CANCELADO = "cancelado"
    #: A failed charge was compensated with an explicit ledger reversal.
    REEMBOLSADO = "reembolsado"


#: Statuses that represent a proven, evidence-backed outcome.
PROVEN_STATUSES = frozenset({RequestStatus.CONFIRMADO})

#: Statuses that must never be presented to a user as a confirmed delivery.
UNPROVEN_STATUSES = frozenset(
    {
        RequestStatus.SIMULADO,
        RequestStatus.SOLICITADO,
        RequestStatus.PROCESANDO,
        RequestStatus.DESPACHANDO,
        RequestStatus.ENVIADO,
        RequestStatus.ESPERANDO_VERIFICACION,
        RequestStatus.NO_CONFIRMADO,
        RequestStatus.FALLIDO,
        RequestStatus.INCIERTO,
        RequestStatus.RECHAZADO,
        RequestStatus.CANCELADO,
        RequestStatus.REEMBOLSADO,
    }
)


class PublicStatus(str, Enum):
    """Status vocabulary shown to participants in the public portal.

    This is a *presentation* vocabulary layered over the internal lifecycle. It
    exists because the internal names (``solicitado``, ``simulado``) are not
    meaningful to a participant, and because the portal must be able to say
    "we have no authorized provider" explicitly rather than implying progress.

    The mapping is one-way and total: every internal status maps to exactly one
    public status, and no public status implies a confirmed delivery that the
    internal state does not back.
    """

    #: Accepted and recorded; nothing has been dispatched.
    RECIBIDA = "recibida"
    #: Accepted and waiting for an authorized provider.
    EN_COLA = "en_cola"
    #: No authorized provider is configured/operational, so nothing can be sent.
    NO_DISPONIBLE = "no_disponible"
    #: A provider acknowledged the operation. Still not proof.
    ENVIADA_PROVEEDOR = "enviada_por_proveedor"
    #: The outcome is unknown: it may or may not have been delivered. Never a
    #: success and never a confirmed failure.
    INCIERTA = "incierta"
    #: Independently verified: likes were actually added.
    CONFIRMADA = "confirmada"
    #: Rejected by our own rules (validation, limits, dedup).
    RECHAZADA = "rechazada"
    #: The operation failed.
    ERROR = "error"
    #: Cancelled before dispatch.
    CANCELADA = "cancelada"
    #: A charge was compensated; no delivery happened.
    REEMBOLSADA = "reembolsada"


#: Internal status -> public status. Total by construction.
_PUBLIC_BY_INTERNAL: dict[str, PublicStatus] = {
    RequestStatus.SIMULADO.value: PublicStatus.NO_DISPONIBLE,
    RequestStatus.SOLICITADO.value: PublicStatus.EN_COLA,
    RequestStatus.PROCESANDO.value: PublicStatus.EN_COLA,
    RequestStatus.DESPACHANDO.value: PublicStatus.EN_COLA,
    RequestStatus.ENVIADO.value: PublicStatus.ENVIADA_PROVEEDOR,
    RequestStatus.ESPERANDO_VERIFICACION.value: PublicStatus.ENVIADA_PROVEEDOR,
    RequestStatus.CONFIRMADO.value: PublicStatus.CONFIRMADA,
    RequestStatus.NO_CONFIRMADO.value: PublicStatus.ENVIADA_PROVEEDOR,
    RequestStatus.FALLIDO.value: PublicStatus.ERROR,
    RequestStatus.INCIERTO.value: PublicStatus.INCIERTA,
    RequestStatus.RECHAZADO.value: PublicStatus.RECHAZADA,
    RequestStatus.CANCELADO.value: PublicStatus.CANCELADA,
    RequestStatus.REEMBOLSADO.value: PublicStatus.REEMBOLSADA,
}


def public_status_for(internal_status: str) -> PublicStatus:
    """Map an internal status to the public vocabulary.

    An unknown internal status is reported as ``ERROR`` rather than guessed: the
    portal must never present an unrecognised state as success.
    """
    return _PUBLIC_BY_INTERNAL.get(internal_status, PublicStatus.ERROR)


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
    PUBLIC_PORTAL = "public_portal"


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
