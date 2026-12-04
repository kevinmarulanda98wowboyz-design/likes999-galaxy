"""M1 — nucleo economico del Motor GRIID de Promocion.

Cubre lo que no puede quedar sin prueba cuando hay dinero de por medio:

* la reserva mueve saldo y libro mayor una sola vez;
* la liquidacion es contable y nunca vuelve a cobrar;
* el reembolso devuelve lo reservado y **no** lo gastado, y rechaza un
  resultado incierto;
* la idempotencia impide doble cobro y doble liquidacion;
* el saldo cuadra exacto con ``CreditLedger``;
* una campana ajena no se puede tocar.
"""

from __future__ import annotations

import pytest

from app import promo_ledger as promo
from app.db import CreditLedger, PromoCampaign, PromoSettlement, User


def _user(session, email: str = "promo@example.com", balance: int = 200) -> User:
    user = User(email=email, password_hash="", credits_balance=balance)
    session.add(user)
    session.commit()
    session.add(
        CreditLedger(
            user_id=user.id,
            reason="welcome_bonus",
            amount=balance,
            balance_after=balance,
        )
    )
    session.commit()
    session.refresh(user)
    return user


def _campaign(session, user, *, budget: int = 100, key: str = "") -> PromoCampaign:
    return promo.create_campaign(
        session, user, kind="comunidad", title="Bono de misiones", budget_credits=budget,
        idempotency_key=key,
    )


def test_create_campaign_starts_in_draft_and_moves_no_money(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)

    assert campaign.status == promo.STATUS_DRAFT
    assert campaign.budget_credits == 100
    assert campaign.reserved_credits == 0
    assert user.credits_balance == 200


def test_create_campaign_is_idempotent_by_key(session):
    user = _user(session)
    first = _campaign(session, user, key="crear-1")
    second = _campaign(session, user, key="crear-1")

    assert first.id == second.id
    assert session.query(PromoCampaign).count() == 1


def test_unknown_kind_is_rejected(session):
    user = _user(session)
    with pytest.raises(promo.PromoError) as exc:
        promo.create_campaign(session, user, kind="sorteo", budget_credits=10)
    assert exc.value.code == "tipo_no_soportado"


def test_reserve_debits_balance_once_and_records_ledger(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)

    result = promo.reserve(session, user, campaign.id, amount=40, idempotency_key="r-1")

    assert result["campaign"]["reserved_credits"] == 40
    assert result["campaign"]["status"] == promo.STATUS_ACTIVE
    assert user.credits_balance == 160
    ledger = (
        session.query(CreditLedger)
        .filter(CreditLedger.user_id == user.id, CreditLedger.reason == "promo_reserve")
        .one()
    )
    assert ledger.amount == -40
    assert ledger.reference == f"promo:{campaign.id}"
    settlement = session.query(PromoSettlement).one()
    assert settlement.kind == "reserve"
    assert settlement.ledger_id == ledger.id


def test_reserve_replay_does_not_charge_twice(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)

    first = promo.reserve(session, user, campaign.id, amount=40, idempotency_key="r-1")
    second = promo.reserve(session, user, campaign.id, amount=40, idempotency_key="r-1")

    assert first["replayed"] is False
    assert second["replayed"] is True
    assert user.credits_balance == 160
    assert session.query(PromoSettlement).count() == 1
    assert session.query(PromoCampaign).one().reserved_credits == 40


def test_reserve_without_balance_is_rejected_and_changes_nothing(session):
    user = _user(session, balance=10)
    campaign = _campaign(session, user, budget=100)

    with pytest.raises(promo.PromoError) as exc:
        promo.reserve(session, user, campaign.id, amount=50)

    assert exc.value.code == "creditos_insuficientes"
    assert user.credits_balance == 10
    assert session.query(PromoCampaign).one().reserved_credits == 0


def test_reserve_over_budget_is_rejected(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=30)

    with pytest.raises(promo.PromoError) as exc:
        promo.reserve(session, user, campaign.id, amount=31)

    assert exc.value.code == "presupuesto_excedido"
    assert user.credits_balance == 200


def test_foreign_campaign_is_not_visible(session):
    owner = _user(session, email="owner@example.com")
    intruder = _user(session, email="intruder@example.com")
    campaign = _campaign(session, owner, budget=100)

    with pytest.raises(promo.PromoError) as exc:
        promo.reserve(session, intruder, campaign.id, amount=10)
    assert exc.value.code == "campana_no_encontrada"
    assert exc.value.status_code == 404
    assert intruder.credits_balance == 200


def test_settle_moves_reserved_to_spent_without_touching_balance(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)
    promo.reserve(session, user, campaign.id, amount=60, idempotency_key="r-1")

    result = promo.settle(session, user, campaign.id, amount=25, idempotency_key="s-1")

    assert result["campaign"]["reserved_credits"] == 35
    assert result["campaign"]["spent_credits"] == 25
    assert user.credits_balance == 140
    assert session.query(CreditLedger).filter(CreditLedger.reason == "promo_settle").one().amount == 0


def test_settle_cannot_exceed_the_reservation(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)
    promo.reserve(session, user, campaign.id, amount=10, idempotency_key="r-1")

    with pytest.raises(promo.PromoError) as exc:
        promo.settle(session, user, campaign.id, amount=11)
    assert exc.value.code == "importe_excede_reserva"


def test_settle_replay_does_not_double_spend(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)
    promo.reserve(session, user, campaign.id, amount=50, idempotency_key="r-1")

    promo.settle(session, user, campaign.id, amount=20, idempotency_key="s-1")
    replay = promo.settle(session, user, campaign.id, amount=20, idempotency_key="s-1")

    assert replay["replayed"] is True
    state = session.query(PromoCampaign).one()
    assert state.spent_credits == 20
    assert state.reserved_credits == 30
    assert user.credits_balance == 150


def test_refund_returns_reserved_money_and_marks_cancelled(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)
    promo.reserve(session, user, campaign.id, amount=40, idempotency_key="r-1")

    result = promo.refund(session, user, campaign.id, reason="cancelled", idempotency_key="f-1")

    assert result["campaign"]["refunded_credits"] == 40
    assert result["campaign"]["reserved_credits"] == 0
    assert result["campaign"]["status"] == promo.STATUS_CANCELLED
    assert user.credits_balance == 200


def test_refund_of_uncertain_result_is_refused(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)
    promo.reserve(session, user, campaign.id, amount=40, idempotency_key="r-1")

    with pytest.raises(promo.PromoError) as exc:
        promo.refund(session, user, campaign.id, reason="uncertain")

    assert exc.value.code == "resultado_incierto_no_reembolsable"
    assert user.credits_balance == 160
    assert session.query(PromoCampaign).one().reserved_credits == 40


def test_refund_cannot_exceed_the_reservation(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)
    promo.reserve(session, user, campaign.id, amount=10, idempotency_key="r-1")

    with pytest.raises(promo.PromoError) as exc:
        promo.refund(session, user, campaign.id, amount=11, reason="overpayment")
    assert exc.value.code == "importe_excede_reserva"


def test_refund_of_settled_money_is_impossible(session):
    """Lo liquidado ya se gasto: no queda reserva que devolver."""
    user = _user(session)
    campaign = _campaign(session, user, budget=100)
    promo.reserve(session, user, campaign.id, amount=50, idempotency_key="r-1")
    promo.settle(session, user, campaign.id, amount=50, idempotency_key="s-1")

    with pytest.raises(promo.PromoError) as exc:
        promo.refund(session, user, campaign.id, reason="definite_failure")
    assert exc.value.code == "nada_que_reembolsar"
    assert user.credits_balance == 150


def test_full_lifecycle_keeps_exact_accounting(session):
    user = _user(session)
    campaign = _campaign(session, user, budget=100)
    promo.reserve(session, user, campaign.id, amount=100, idempotency_key="r-1")
    promo.settle(session, user, campaign.id, amount=60, idempotency_key="s-1")
    promo.refund(session, user, campaign.id, reason="overpayment", idempotency_key="f-1")

    state = session.query(PromoCampaign).one()
    assert (state.reserved_credits, state.spent_credits, state.refunded_credits) == (0, 60, 40)
    assert state.reserved_credits + state.spent_credits + state.refunded_credits == state.budget_credits
    assert user.credits_balance == 140
    assert promo.reconcile(session, user)["consistent"] is True


def test_balance_and_ledger_stay_in_sync(session):
    user = _user(session, balance=300)
    campaign = _campaign(session, user, budget=200)
    promo.reserve(session, user, campaign.id, amount=120, idempotency_key="r-1")
    promo.settle(session, user, campaign.id, amount=70, idempotency_key="s-1")
    promo.refund(session, user, campaign.id, reason="overpayment", idempotency_key="f-1")

    report = promo.reconcile(session, user)
    assert report["balance"] == 230
    assert report["ledger_total"] == 230
    assert report["consistent"] is True


def test_reconcile_detects_a_tampered_balance(session):
    user = _user(session, balance=100)
    user.credits_balance = 130
    session.commit()

    assert promo.reconcile(session, user)["consistent"] is False


def test_campaign_idempotency_key_of_another_user_is_refused(session):
    owner = _user(session, email="owner2@example.com")
    other = _user(session, email="other2@example.com")
    _campaign(session, owner, key="compartida")

    with pytest.raises(promo.PromoError) as exc:
        _campaign(session, other, key="compartida")
    assert exc.value.code == "clave_idempotencia_ajena"
