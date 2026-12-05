"""T-04 — reembolso por estado, idempotente y sobre el ledger canonico.

Reglas (``docs/T04_ESTADOS_Y_REEMBOLSO.md``):

* ``confirmado`` **no** se reembolsa: hubo entrega medida.
* ``no_confirmado`` y ``fallido`` **si**: no hay evidencia de entrega.
* ``incierto`` **no** se reembolsa solo: el proveedor pudo entregar. Revisión.
* ``rechazado`` / ``cancelado`` se reembolsan si llegaron a cobrarse.

El reembolso es idempotente por ``operation_id`` (``op-<id>``): la comprobacion
y el asiento ocurren dentro de ``BEGIN IMMEDIATE``, de modo que dos ejecuciones
del job no pueden duplicar el abono. No se crean tablas ni balances nuevos.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select

from .db import CreditLedger, LikeRequest, User, begin_immediate
from .domain import RequestStatus
from .operation_state import transition_request

#: Estados que se reembolsan cuando hay un cargo asociado.
REFUNDABLE_STATUSES = frozenset(
    {
        RequestStatus.NO_CONFIRMADO.value,
        RequestStatus.FALLIDO.value,
        RequestStatus.RECHAZADO.value,
        RequestStatus.CANCELADO.value,
    }
)

#: Estados que nunca se reembolsan automaticamente.
NEVER_REFUND_STATUSES = frozenset(
    {
        RequestStatus.CONFIRMADO.value,
        RequestStatus.INCIERTO.value,
        RequestStatus.REEMBOLSADO.value,
    }
)

REVERSAL_REASON = "free_send_reversal"
CHARGE_REASON = "free_send"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def operation_id_for(request_id: int) -> str:
    return f"op-{int(request_id)}"


def _charge(session, reference: str) -> CreditLedger | None:
    return (
        session.execute(
            select(CreditLedger).where(
                CreditLedger.reference == reference,
                CreditLedger.reason == CHARGE_REASON,
            )
        )
        .scalars()
        .first()
    )


def _already_reversed(session, reference: str) -> bool:
    return (
        session.execute(
            select(CreditLedger.id).where(
                CreditLedger.reference == reference,
                CreditLedger.reason == REVERSAL_REASON,
            )
        ).first()
        is not None
    )


def refund_request(
    session,
    request_id: int,
    *,
    reason: str = "",
    now: dt.datetime | None = None,
) -> dict:
    """Reembolsa una solicitud si corresponde. Seguro de repetir."""
    reference = operation_id_for(request_id)
    begin_immediate(session)
    try:
        request = session.get(LikeRequest, int(request_id))
        if request is None:
            session.rollback()
            return {"refunded": False, "reason": "sin_solicitud", "amount": 0}
        if _already_reversed(session, reference):
            session.rollback()
            return {"refunded": False, "reason": "ya_reembolsado", "amount": 0}
        status = str(request.status or "")
        if status in NEVER_REFUND_STATUSES:
            session.rollback()
            return {"refunded": False, "reason": f"no_reembolsable:{status}", "amount": 0}
        if status not in REFUNDABLE_STATUSES:
            session.rollback()
            return {"refunded": False, "reason": f"estado_sin_reembolso:{status}", "amount": 0}
        charge = _charge(session, reference)
        if charge is None:
            session.rollback()
            return {"refunded": False, "reason": "sin_cargo", "amount": 0}
        user = session.get(User, int(charge.user_id))
        if user is None:
            session.rollback()
            return {"refunded": False, "reason": "sin_usuario", "amount": 0}

        amount = abs(int(charge.amount))
        moment = now or _utcnow()
        user.credits_balance = int(user.credits_balance or 0) + amount
        today = moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%d")
        if str(user.send_day or "") == today and int(user.sends_today or 0) > 0:
            user.sends_today = int(user.sends_today) - 1
        session.add(
            CreditLedger(
                user_id=user.id,
                reason=REVERSAL_REASON,
                amount=amount,
                balance_after=int(user.credits_balance or 0),
                reference=reference,
            )
        )
        transition_request(
            session,
            request,
            RequestStatus.REEMBOLSADO,
            reason or "Reembolso automatico: sin evidencia de entrega.",
            enforce=True,
        )
        session.commit()
        return {"refunded": True, "reason": "reembolsado", "amount": amount}
    except Exception:
        session.rollback()
        raise


def refund_sweep(session, *, now: dt.datetime | None = None, limit: int = 200) -> dict:
    """Job horario: recorre los estados reembolsables y compensa cada cargo.

    Solo toca filas que tienen un cargo ``free_send``: una solicitud de API sin
    cobro no genera asiento. Devuelve el recuento para el log del job.
    """
    ids = (
        session.execute(
            select(LikeRequest.id)
            .where(LikeRequest.status.in_(tuple(REFUNDABLE_STATUSES)))
            .order_by(LikeRequest.id)
            .limit(max(1, int(limit)))
        )
        .scalars()
        .all()
    )
    session.rollback()  # la seccion de escritura abre su propia transaccion
    counts = {"revisadas": len(ids), "reembolsadas": 0, "omitidas": 0, "creditos": 0}
    for request_id in ids:
        result = refund_request(
            session,
            request_id,
            reason="Reembolso automatico (job horario): sin evidencia de entrega.",
            now=now,
        )
        if result["refunded"]:
            counts["reembolsadas"] += 1
            counts["creditos"] += int(result["amount"])
        else:
            counts["omitidas"] += 1
    return counts


__all__ = [
    "NEVER_REFUND_STATUSES",
    "REFUNDABLE_STATUSES",
    "REVERSAL_REASON",
    "operation_id_for",
    "refund_request",
    "refund_sweep",
]
