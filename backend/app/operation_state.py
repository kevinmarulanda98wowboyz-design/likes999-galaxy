"""Canonical operation lifecycle and guarded transitions.

The persisted vocabulary is the existing ``RequestStatus`` enum (Spanish
values) because it is part of the public API contract.  This module adds the
English names requested by the operations mission as a *view* over that
vocabulary and centralises the transition rules.  No second status column is
created: ``LikeRequest.status`` remains the source of truth.

Two transition styles coexist deliberately:

* The synchronous web/API path keeps its compact historical trail
  (``solicitado -> enviado -> confirmado``).  Existing clients and tests depend
  on it.
* The durable worker uses the explicit phases
  (``solicitado -> procesando -> despachando -> esperando_verificacion -> ...``)
  so a crash can be classified without guessing.
"""

from __future__ import annotations

import datetime as dt
from enum import Enum

from .db import AuditEvent, LikeRequest
from .domain import RequestStatus


class OperationState(str, Enum):
    """English names used by the mission and by the worker documentation."""

    RECEIVED = "received"
    VALIDATED = "validated"
    QUEUED = "queued"
    PROCESSING = "processing"
    DISPATCHING = "dispatching"
    AWAITING_VERIFICATION = "awaiting_verification"
    CONFIRMED = "confirmed"
    SIMULATED = "simulated"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


INTERNAL_BY_OPERATION: dict[OperationState, RequestStatus] = {
    OperationState.RECEIVED: RequestStatus.SOLICITADO,
    OperationState.VALIDATED: RequestStatus.SOLICITADO,
    OperationState.QUEUED: RequestStatus.SOLICITADO,
    OperationState.PROCESSING: RequestStatus.PROCESANDO,
    OperationState.DISPATCHING: RequestStatus.DESPACHANDO,
    OperationState.AWAITING_VERIFICATION: RequestStatus.ESPERANDO_VERIFICACION,
    OperationState.CONFIRMED: RequestStatus.CONFIRMADO,
    OperationState.SIMULATED: RequestStatus.SIMULADO,
    OperationState.FAILED: RequestStatus.FALLIDO,
    OperationState.CANCELLED: RequestStatus.CANCELADO,
    OperationState.REFUNDED: RequestStatus.REEMBOLSADO,
}

OPERATION_BY_INTERNAL: dict[str, OperationState] = {
    status.value: state for state, status in INTERNAL_BY_OPERATION.items()
}
# ``solicitado`` is the persisted representation of received/validated/queued.
OPERATION_BY_INTERNAL[RequestStatus.SOLICITADO.value] = OperationState.QUEUED

#: Allowed persisted transitions.  The list is intentionally explicit: a typo
#: or a new status cannot silently become reachable.
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    RequestStatus.SOLICITADO.value: frozenset(
        {
            RequestStatus.PROCESANDO.value,
            RequestStatus.DESPACHANDO.value,
            RequestStatus.ENVIADO.value,
            RequestStatus.SIMULADO.value,
            RequestStatus.FALLIDO.value,
            RequestStatus.INCIERTO.value,
            RequestStatus.RECHAZADO.value,
            RequestStatus.CANCELADO.value,
        }
    ),
    RequestStatus.PROCESANDO.value: frozenset(
        {
            # Recovery before the dispatch call: no external effect happened.
            RequestStatus.SOLICITADO.value,
            RequestStatus.DESPACHANDO.value,
            RequestStatus.SIMULADO.value,
            RequestStatus.FALLIDO.value,
            RequestStatus.INCIERTO.value,
            RequestStatus.CANCELADO.value,
        }
    ),
    RequestStatus.DESPACHANDO.value: frozenset(
        {
            # Only the simulated worker uses this edge, and only because its
            # provider has no external side effect to duplicate.
            RequestStatus.SOLICITADO.value,
            RequestStatus.ENVIADO.value,
            RequestStatus.SIMULADO.value,
            RequestStatus.FALLIDO.value,
            RequestStatus.INCIERTO.value,
        }
    ),
    RequestStatus.ENVIADO.value: frozenset(
        {
            RequestStatus.ESPERANDO_VERIFICACION.value,
            RequestStatus.CONFIRMADO.value,
            RequestStatus.NO_CONFIRMADO.value,
            RequestStatus.FALLIDO.value,
            RequestStatus.INCIERTO.value,
        }
    ),
    RequestStatus.ESPERANDO_VERIFICACION.value: frozenset(
        {
            RequestStatus.CONFIRMADO.value,
            RequestStatus.NO_CONFIRMADO.value,
            RequestStatus.FALLIDO.value,
            RequestStatus.INCIERTO.value,
        }
    ),
    RequestStatus.NO_CONFIRMADO.value: frozenset(
        {
            RequestStatus.CONFIRMADO.value,
            RequestStatus.INCIERTO.value,
            # T-04: sin evidencia de entrega, el cargo se revierte. La
            # transicion es terminal: un reembolso no se deshace.
            RequestStatus.REEMBOLSADO.value,
        }
    ),
    RequestStatus.INCIERTO.value: frozenset(
        {RequestStatus.CONFIRMADO.value, RequestStatus.NO_CONFIRMADO.value}
    ),
    # Explicit, audited retry of a clean failure.  An uncertain outcome is
    # never allowed to leave ``incierto`` automatically.
    RequestStatus.FALLIDO.value: frozenset(
        {RequestStatus.SOLICITADO.value, RequestStatus.REEMBOLSADO.value}
    ),
    RequestStatus.CANCELADO.value: frozenset({RequestStatus.REEMBOLSADO.value}),
    RequestStatus.CONFIRMADO.value: frozenset(),
    RequestStatus.SIMULADO.value: frozenset(),
    RequestStatus.RECHAZADO.value: frozenset(
        # T-04: solo si el rechazo ocurrio despues de cobrar (raro pero real).
        {RequestStatus.REEMBOLSADO.value}
    ),
    RequestStatus.REEMBOLSADO.value: frozenset(),
}


class InvalidTransition(ValueError):
    """Raised when code tries to move an operation through an illegal edge."""


def state_for(internal_status: str) -> OperationState | None:
    """English view of a persisted status, or ``None`` if unknown."""
    return OPERATION_BY_INTERNAL.get(str(internal_status or ""))


def transition_request(
    session,
    request: LikeRequest,
    target: RequestStatus | str,
    detail: str = "",
    *,
    enforce: bool = True,
) -> str:
    """Move ``request`` to ``target`` and append an audit row.

    ``enforce=False`` is used only by the legacy compact path, whose exact
    transition trail is part of the existing contract.  New worker code uses
    the default and therefore fails loudly on an illegal edge.
    """
    target_value = target.value if isinstance(target, RequestStatus) else str(target)
    previous = request.status or ""
    if enforce and previous and previous != target_value:
        allowed = ALLOWED_TRANSITIONS.get(previous, frozenset())
        if target_value not in allowed:
            raise InvalidTransition(
                f"transicion no permitida: {previous!r} -> {target_value!r}"
            )
    request.status = target_value
    request.updated_at = dt.datetime.now(dt.timezone.utc)
    session.add(
        AuditEvent(
            request_id=request.id,
            from_status=previous,
            to_status=target_value,
            detail=detail,
        )
    )
    return previous


def reset_for_retry(session, request: LikeRequest, detail: str = "") -> None:
    """Re-open a *clean* failure for an explicit worker retry.

    Only ``fallido`` may be reset.  ``incierto`` is never reset because the
    external side effect may already have happened.
    """
    if request.status != RequestStatus.FALLIDO.value:
        raise InvalidTransition(
            f"solo se reintenta un fallo limpio; estado actual: {request.status!r}"
        )
    transition_request(
        session,
        request,
        RequestStatus.SOLICITADO,
        detail or "Reintento explicito de un fallo limpio.",
        enforce=True,
    )


__all__ = [
    "ALLOWED_TRANSITIONS",
    "INTERNAL_BY_OPERATION",
    "InvalidTransition",
    "OPERATION_BY_INTERNAL",
    "OperationState",
    "reset_for_retry",
    "state_for",
    "transition_request",
]
