"""Nucleo economico del Motor GRIID de Promocion (M1).

Modelo de **escrow**, el mismo que ya usa la economia de creditos:

* ``reserve`` saca los creditos del saldo del usuario en el acto y los aparta en
  la campana. Reservar dos veces el mismo importe con la misma clave devuelve el
  movimiento original: no hay doble cobro posible.
* ``settle`` convierte reservado en gastado. El dinero ya salio al reservar, asi
  que **no vuelve a tocar el saldo**: liquidar dos veces no puede cobrar dos
  veces, y la traza queda en ``promo_settlements`` con su fila de ledger.
* ``refund`` devuelve al saldo lo reservado y no gastado. Un resultado incierto
  **nunca** se reembolsa: podria haberse entregado.

Invariante de la campana: ``reserved + spent + refunded <= budget``. Invariante
del usuario: el saldo solo cambia en ``reserve`` (baja) y ``refund`` (sube), y
cada cambio deja una fila en ``CreditLedger`` con su motivo.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import CreditLedger, PromoCampaign, PromoSettlement, User, begin_immediate

#: Tipos de campana que el motor reconoce. ``ff_likes`` es solo el envoltorio
#: economico: la entrega real sigue detras de la puerta de proveedores.
KINDS = frozenset({"descubrimiento", "creador", "comunidad", "ff_likes"})

#: Motivos de reembolso aceptados. ``uncertain`` no esta y se rechaza de forma
#: explicita: un resultado incierto no se devuelve automaticamente.
REFUND_REASONS = frozenset({"cancelled", "definite_failure", "overpayment"})

STATUS_DRAFT = "draft"
STATUS_ACTIVE = "active"
STATUS_PAUSED = "paused"
STATUS_CLOSED = "closed"
STATUS_CANCELLED = "cancelled"

_LEDGER_REASON = {
    "reserve": "promo_reserve",
    "settle": "promo_settle",
    "refund": "promo_refund",
}


class PromoError(Exception):
    """Error economico con codigo estable y estado HTTP sugerido."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _positive_int(value: object, *, field: str = "amount") -> int:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PromoError("importe_invalido", f"El campo {field} debe ser un numero entero.") from None
    if number <= 0:
        raise PromoError("importe_invalido", f"El campo {field} debe ser mayor que cero.")
    return number


def _key(user: User, value: object) -> str:
    """Clave con espacio de nombres por usuario: dos usuarios no colisionan."""
    return f"u{int(user.id)}:{str(value or '').strip()}"[:64]


def _campaign_ref(value: object) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PromoError("campana_no_encontrada", "La campana no existe.", 404) from None


def _ledger(
    session: Session, user: User, *, kind: str, amount: int, campaign_id: int
) -> CreditLedger:
    row = CreditLedger(
        user_id=user.id,
        reason=_LEDGER_REASON[kind],
        amount=int(amount),
        balance_after=int(user.credits_balance or 0),
        reference=f"promo:{int(campaign_id)}"[:64],
    )
    session.add(row)
    session.flush()
    return row


def summary(campaign: PromoCampaign) -> dict:
    """Vista publica de la campana: presupuesto, dinero y estado."""
    budget = int(campaign.budget_credits or 0)
    reserved = int(campaign.reserved_credits or 0)
    spent = int(campaign.spent_credits or 0)
    refunded = int(campaign.refunded_credits or 0)
    return {
        "id": int(campaign.id),
        "kind": campaign.kind,
        "status": campaign.status,
        "title": campaign.title,
        "budget_credits": budget,
        "reserved_credits": reserved,
        "spent_credits": spent,
        "refunded_credits": refunded,
        "available_credits": max(0, budget - reserved - spent - refunded),
    }


def _settlement_dict(row: PromoSettlement) -> dict:
    return {
        "id": int(row.id),
        "campaign_id": int(row.campaign_id),
        "kind": row.kind,
        "amount": int(row.amount),
        "reason": row.reason,
        "balance_after": int(row.balance_after),
        "ledger_id": row.ledger_id,
    }


def _owned(session: Session, user: User, campaign_id: object) -> PromoCampaign:
    """Campana del usuario o 404. Nunca revela que existe la de otro."""
    try:
        cid = int(campaign_id)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PromoError("campana_no_encontrada", "La campana no existe.", 404) from None
    campaign = session.get(PromoCampaign, cid)
    if campaign is None or int(campaign.owner_user_id) != int(user.id):
        raise PromoError("campana_no_encontrada", "La campana no existe.", 404)
    return campaign


def _prior(session: Session, key: str) -> PromoSettlement | None:
    if not key:
        return None
    return (
        session.execute(
            select(PromoSettlement).where(PromoSettlement.idempotency_key == key)
        )
        .scalars()
        .first()
    )


def _replay(
    session: Session,
    user: User,
    prior: PromoSettlement,
    *,
    campaign_id: int,
    kind: str,
) -> dict:
    campaign = session.get(PromoCampaign, prior.campaign_id)
    if campaign is None or int(campaign.owner_user_id) != int(user.id):
        raise PromoError("clave_idempotencia_ajena", "La clave pertenece a otra operacion.", 409)
    if int(prior.campaign_id) != int(campaign_id) or prior.kind != kind:
        raise PromoError(
            "clave_idempotencia_reutilizada",
            "La clave ya se uso en otra campana u operacion.",
            409,
        )
    return {"campaign": summary(campaign), "settlement": _settlement_dict(prior), "replayed": True}


def _same_payload(existing: PromoCampaign, *, kind: str, budget: int, title: str) -> None:
    if (
        existing.kind != kind
        or int(existing.budget_credits or 0) != budget
        or (existing.title or "") != title
    ):
        raise PromoError(
            "clave_idempotencia_reutilizada",
            "La clave ya se uso con otro contenido de campana.",
            409,
        )


def create_campaign(
    session: Session,
    user: User,
    *,
    kind: str = "comunidad",
    title: str = "",
    budget_credits: object = 0,
    idempotency_key: str = "",
) -> PromoCampaign:
    """Crea una campana en ``draft``. No mueve dinero."""
    clean_kind = str(kind or "").strip().lower()
    if clean_kind not in KINDS:
        raise PromoError("tipo_no_soportado", "Tipo de campana no soportado.")
    try:
        budget = int(budget_credits)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PromoError("importe_invalido", "El presupuesto debe ser un numero entero.") from None
    if budget < 0:
        raise PromoError("importe_invalido", "El presupuesto no puede ser negativo.")
    key = _key(user, idempotency_key)
    clean_title = str(title or "").strip()[:120]

    begin_immediate(session)
    try:
        if key:
            existing = (
                session.execute(
                    select(PromoCampaign).where(PromoCampaign.idempotency_key == key)
                )
                .scalars()
                .first()
            )
            if existing is not None:
                session.rollback()
                if int(existing.owner_user_id) != int(user.id):
                    raise PromoError(
                        "clave_idempotencia_ajena", "La clave pertenece a otra operacion.", 409
                    )
                _same_payload(existing, kind=clean_kind, budget=budget, title=clean_title)
                return existing
        campaign = PromoCampaign(
            owner_user_id=int(user.id),
            kind=clean_kind,
            status=STATUS_DRAFT,
            title=clean_title,
            budget_credits=budget,
            idempotency_key=key,
        )
        session.add(campaign)
        session.flush()
        session.commit()
        return campaign
    except IntegrityError:
        session.rollback()
        existing = (
            session.execute(
                select(PromoCampaign).where(PromoCampaign.idempotency_key == key)
            )
            .scalars()
            .first()
        )
        if existing is None:
            raise
        if int(existing.owner_user_id) != int(user.id):
            raise PromoError("clave_idempotencia_ajena", "La clave pertenece a otra operacion.", 409)
        _same_payload(existing, kind=clean_kind, budget=budget, title=clean_title)
        return existing
    except PromoError:
        raise
    except Exception:
        session.rollback()
        raise


def reserve(
    session: Session,
    user: User,
    campaign_id: object,
    *,
    amount: object,
    idempotency_key: str = "",
) -> dict:
    """Aparta ``amount`` creditos del saldo del usuario en la campana."""
    value = _positive_int(amount)
    key = _key(user, idempotency_key)
    cid = _campaign_ref(campaign_id)

    begin_immediate(session)
    try:
        prior = _prior(session, key)
        if prior is not None:
            session.rollback()
            return _replay(session, user, prior, campaign_id=cid, kind="reserve")

        campaign = _owned(session, user, cid)
        if campaign.status not in (STATUS_DRAFT, STATUS_ACTIVE, STATUS_PAUSED):
            raise PromoError("estado_invalido", "La campana no admite reservas en su estado.", 409)
        available = (
            int(campaign.budget_credits or 0)
            - int(campaign.reserved_credits or 0)
            - int(campaign.spent_credits or 0)
            - int(campaign.refunded_credits or 0)
        )
        if value > available:
            raise PromoError(
                "presupuesto_excedido",
                f"La campana solo admite {max(0, available)} creditos mas.",
                409,
            )
        if int(user.credits_balance or 0) < value:
            raise PromoError(
                "creditos_insuficientes",
                f"Necesitas {value} creditos y tu saldo es menor.",
                402,
            )

        user.credits_balance = int(user.credits_balance or 0) - value
        campaign.reserved_credits = int(campaign.reserved_credits or 0) + value
        campaign.status = STATUS_ACTIVE
        ledger = _ledger(session, user, kind="reserve", amount=-value, campaign_id=campaign.id)
        settlement = PromoSettlement(
            campaign_id=campaign.id,
            kind="reserve",
            amount=value,
            balance_after=int(user.credits_balance or 0),
            ledger_id=ledger.id,
            idempotency_key=key,
        )
        session.add(settlement)
        session.flush()
        result = {
            "campaign": summary(campaign),
            "settlement": _settlement_dict(settlement),
            "replayed": False,
        }
        session.commit()
        return result
    except IntegrityError:
        session.rollback()
        prior = _prior(session, key)
        if prior is None:
            raise
        return _replay(session, user, prior, campaign_id=cid, kind="reserve")
    except PromoError:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise


def settle(
    session: Session,
    user: User,
    campaign_id: object,
    *,
    amount: object,
    idempotency_key: str = "",
    note: str = "",
) -> dict:
    """Convierte reservado en gastado. No mueve saldo: ya salio al reservar."""
    value = _positive_int(amount)
    key = _key(user, idempotency_key)
    cid = _campaign_ref(campaign_id)

    begin_immediate(session)
    try:
        prior = _prior(session, key)
        if prior is not None:
            session.rollback()
            return _replay(session, user, prior, campaign_id=cid, kind="settle")

        campaign = _owned(session, user, cid)
        if campaign.status not in (STATUS_ACTIVE, STATUS_PAUSED):
            raise PromoError("estado_invalido", "La campana no admite liquidaciones.", 409)
        if value > int(campaign.reserved_credits or 0):
            raise PromoError(
                "importe_excede_reserva",
                f"Solo hay {int(campaign.reserved_credits or 0)} creditos reservados.",
                409,
            )

        campaign.reserved_credits = int(campaign.reserved_credits or 0) - value
        campaign.spent_credits = int(campaign.spent_credits or 0) + value
        if int(campaign.reserved_credits or 0) == 0:
            campaign.status = STATUS_CLOSED
        # Fila de ledger con efecto cero: deja constancia del movimiento contable
        # sin volver a descontar un saldo que ya se desconto al reservar.
        ledger = _ledger(session, user, kind="settle", amount=0, campaign_id=campaign.id)
        settlement = PromoSettlement(
            campaign_id=campaign.id,
            kind="settle",
            amount=value,
            reason=str(note or "").strip()[:32],
            balance_after=int(user.credits_balance or 0),
            ledger_id=ledger.id,
            idempotency_key=key,
        )
        session.add(settlement)
        session.flush()
        result = {
            "campaign": summary(campaign),
            "settlement": _settlement_dict(settlement),
            "replayed": False,
        }
        session.commit()
        return result
    except IntegrityError:
        session.rollback()
        prior = _prior(session, key)
        if prior is None:
            raise
        return _replay(session, user, prior, campaign_id=cid, kind="settle")
    except PromoError:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise


def refund(
    session: Session,
    user: User,
    campaign_id: object,
    *,
    amount: object | None = None,
    reason: str = "cancelled",
    idempotency_key: str = "",
) -> dict:
    """Devuelve al saldo lo reservado y no gastado.

    ``amount`` vacio reembolsa toda la reserva pendiente. Un motivo
    ``uncertain`` se rechaza: un resultado incierto puede haberse entregado y no
    se devuelve automaticamente.
    """
    clean_reason = str(reason or "").strip().lower()
    if clean_reason == "uncertain" or clean_reason == "incierto":
        raise PromoError(
            "resultado_incierto_no_reembolsable",
            "Un resultado incierto no se reembolsa automaticamente.",
            409,
        )
    if clean_reason not in REFUND_REASONS:
        raise PromoError(
            "motivo_reembolso_invalido",
            "Motivo de reembolso no soportado.",
        )
    key = _key(user, idempotency_key)
    cid = _campaign_ref(campaign_id)

    begin_immediate(session)
    try:
        prior = _prior(session, key)
        if prior is not None:
            session.rollback()
            return _replay(session, user, prior, campaign_id=cid, kind="refund")

        campaign = _owned(session, user, cid)
        reserved = int(campaign.reserved_credits or 0)
        value = reserved if amount is None else _positive_int(amount)
        if reserved <= 0:
            raise PromoError("nada_que_reembolsar", "La campana no tiene reservas pendientes.", 409)
        if value > reserved:
            raise PromoError(
                "importe_excede_reserva",
                f"Solo hay {reserved} creditos reservados.",
                409,
            )
        if clean_reason == "cancelled" and value != reserved:
            raise PromoError(
                "cancelacion_requiere_reembolso_total",
                f"Para cancelar hay que liberar los {reserved} creditos reservados.",
                409,
            )

        user.credits_balance = int(user.credits_balance or 0) + value
        campaign.reserved_credits = reserved - value
        campaign.refunded_credits = int(campaign.refunded_credits or 0) + value
        if int(campaign.reserved_credits or 0) == 0:
            campaign.status = (
                STATUS_CANCELLED if clean_reason == "cancelled" else STATUS_CLOSED
            )
        ledger = _ledger(session, user, kind="refund", amount=value, campaign_id=campaign.id)
        settlement = PromoSettlement(
            campaign_id=campaign.id,
            kind="refund",
            amount=value,
            reason=clean_reason,
            balance_after=int(user.credits_balance or 0),
            ledger_id=ledger.id,
            idempotency_key=key,
        )
        session.add(settlement)
        session.flush()
        result = {
            "campaign": summary(campaign),
            "settlement": _settlement_dict(settlement),
            "replayed": False,
        }
        session.commit()
        return result
    except IntegrityError:
        session.rollback()
        prior = _prior(session, key)
        if prior is None:
            raise
        return _replay(session, user, prior, campaign_id=cid, kind="refund")
    except PromoError:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise


def payout(
    session: Session,
    owner: User,
    campaign_id: object,
    *,
    participant: User,
    amount: object,
    idempotency_key: str = "",
    note: str = "",
) -> dict:
    """Paga al participante desde el escrow de la campana (M2).

    Es ``settle`` **mas** el abono al participante en la misma transaccion: si
    algo falla no queda ni reserva consumida ni saldo acreditado. El dinero ya
    salio del saldo del dueno al reservar, asi que aqui solo cambia de bolsillo
    (reservado -> gastado) y se anota la entrada del participante en el
    ``CreditLedger`` canonico. Nunca se crea un saldo paralelo.
    """
    value = _positive_int(amount)
    key = _key(owner, idempotency_key)
    cid = _campaign_ref(campaign_id)
    if int(participant.id) == int(owner.id):
        raise PromoError(
            "pago_a_si_mismo", "Una campana no puede pagarse a si misma.", 409
        )

    begin_immediate(session)
    try:
        prior = _prior(session, key)
        if prior is not None:
            session.rollback()
            return _replay(session, owner, prior, campaign_id=cid, kind="settle")

        campaign = _owned(session, owner, cid)
        if campaign.status not in (STATUS_ACTIVE, STATUS_PAUSED):
            raise PromoError("estado_invalido", "La campana no admite pagos.", 409)
        if value > int(campaign.reserved_credits or 0):
            raise PromoError(
                "presupuesto_agotado",
                f"Solo hay {int(campaign.reserved_credits or 0)} creditos reservados.",
                409,
            )

        campaign.reserved_credits = int(campaign.reserved_credits or 0) - value
        campaign.spent_credits = int(campaign.spent_credits or 0) + value
        if int(campaign.reserved_credits or 0) == 0:
            campaign.status = STATUS_CLOSED
        owner_ledger = _ledger(
            session, owner, kind="settle", amount=0, campaign_id=campaign.id
        )
        participant.credits_balance = int(participant.credits_balance or 0) + value
        reward = CreditLedger(
            user_id=participant.id,
            reason="promo_reward",
            amount=value,
            balance_after=int(participant.credits_balance or 0),
            reference=f"promo:{int(campaign.id)}"[:64],
        )
        session.add(reward)
        session.flush()
        settlement = PromoSettlement(
            campaign_id=campaign.id,
            kind="settle",
            amount=value,
            reason=str(note or "").strip()[:32],
            balance_after=int(owner.credits_balance or 0),
            ledger_id=owner_ledger.id,
            idempotency_key=key,
        )
        session.add(settlement)
        session.flush()
        result = {
            "campaign": summary(campaign),
            "settlement": _settlement_dict(settlement),
            "participant_balance": int(participant.credits_balance or 0),
            "reward_ledger_id": int(reward.id),
            "replayed": False,
        }
        session.commit()
        return result
    except IntegrityError:
        session.rollback()
        prior = _prior(session, key)
        if prior is None:
            raise
        return _replay(session, owner, prior, campaign_id=cid, kind="settle")
    except PromoError:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise


def reconcile(session: Session, user: User) -> dict:
    """Compara el saldo con la suma del libro mayor. Debe cuadrar exacto."""
    total = session.execute(
        select(func.coalesce(func.sum(CreditLedger.amount), 0)).where(
            CreditLedger.user_id == int(user.id)
        )
    ).scalar_one()
    balance = int(user.credits_balance or 0)
    return {
        "balance": balance,
        "ledger_total": int(total),
        "consistent": balance == int(total),
    }


__all__ = [
    "KINDS",
    "REFUND_REASONS",
    "STATUS_ACTIVE",
    "STATUS_CANCELLED",
    "STATUS_CLOSED",
    "STATUS_DRAFT",
    "STATUS_PAUSED",
    "PromoError",
    "create_campaign",
    "payout",
    "reconcile",
    "refund",
    "reserve",
    "settle",
    "summary",
]
