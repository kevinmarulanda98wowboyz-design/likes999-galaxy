"""T-04 — reembolso por estado, idempotente y sin balances paralelos."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app import accounts, refunds
from app.db import CreditLedger, LikeRequest, User
from app.domain import RequestStatus


@pytest.fixture()
def user(session):
    user, _ = accounts.register(session, email="refund@example.com", password="contrasena123")
    user.credits_balance = 100
    session.commit()
    return user


def _charged_request(session, user, *, status, cost=50):
    request = LikeRequest(
        uid="123456789",
        region="BR",
        status=RequestStatus.SOLICITADO.value,
        provider="simulated",
        requested_amount=80,
        source="public_portal",
        actor=f"user:{user.id}",
    )
    session.add(request)
    session.flush()
    reference = f"op-{request.id}"
    user.credits_balance = int(user.credits_balance) - cost
    session.add(
        CreditLedger(
            user_id=user.id,
            reason="free_send",
            amount=-cost,
            balance_after=int(user.credits_balance),
            reference=reference,
        )
    )
    request.status = status
    session.commit()
    return request


def _reversals(session, reference):
    return (
        session.execute(
            select(CreditLedger).where(
                CreditLedger.reference == reference,
                CreditLedger.reason == "free_send_reversal",
            )
        )
        .scalars()
        .all()
    )


class TestRefundableStates:
    def test_fallido_reembolsa(self, session, user):
        request = _charged_request(session, user, status=RequestStatus.FALLIDO.value)
        result = refunds.refund_request(session, request.id, reason="fallo")
        session.refresh(user)
        assert result["refunded"] is True
        assert result["amount"] == 50
        assert user.credits_balance == 100
        assert session.get(LikeRequest, request.id).status == RequestStatus.REEMBOLSADO.value

    def test_no_confirmado_reembolsa(self, session, user):
        request = _charged_request(session, user, status=RequestStatus.NO_CONFIRMADO.value)
        result = refunds.refund_request(session, request.id)
        session.refresh(user)
        assert result["refunded"] is True
        assert user.credits_balance == 100

    def test_cancelado_reembolsa(self, session, user):
        request = _charged_request(session, user, status=RequestStatus.CANCELADO.value)
        assert refunds.refund_request(session, request.id)["refunded"] is True


class TestNeverRefund:
    def test_confirmado_no_reembolsa(self, session, user):
        request = _charged_request(session, user, status=RequestStatus.CONFIRMADO.value)
        result = refunds.refund_request(session, request.id)
        session.refresh(user)
        assert result["refunded"] is False
        assert result["reason"] == "no_reembolsable:confirmado"
        assert user.credits_balance == 50
        assert _reversals(session, f"op-{request.id}") == []

    def test_incierto_no_reembolsa(self, session, user):
        request = _charged_request(session, user, status=RequestStatus.INCIERTO.value)
        result = refunds.refund_request(session, request.id)
        session.refresh(user)
        assert result["refunded"] is False
        assert user.credits_balance == 50
        assert session.get(LikeRequest, request.id).status == RequestStatus.INCIERTO.value

    def test_sin_cargo_no_inventa_asiento(self, session, user):
        request = LikeRequest(
            uid="987654321",
            region="BR",
            status=RequestStatus.FALLIDO.value,
            provider="simulated",
            source="api_client",
        )
        session.add(request)
        session.commit()
        result = refunds.refund_request(session, request.id)
        session.refresh(user)
        assert result["refunded"] is False
        assert result["reason"] == "sin_cargo"
        assert user.credits_balance == 100


class TestIdempotency:
    def test_doble_llamada_no_duplica_el_abono(self, session, user):
        request = _charged_request(session, user, status=RequestStatus.FALLIDO.value)
        first = refunds.refund_request(session, request.id)
        second = refunds.refund_request(session, request.id)
        session.refresh(user)
        assert first["refunded"] is True
        assert second["refunded"] is False
        assert second["reason"] == "ya_reembolsado"
        assert user.credits_balance == 100
        assert len(_reversals(session, f"op-{request.id}")) == 1

    def test_el_job_es_idempotente(self, session, user):
        request = _charged_request(session, user, status=RequestStatus.NO_CONFIRMADO.value)
        first = refunds.refund_sweep(session)
        second = refunds.refund_sweep(session)
        session.refresh(user)
        assert first["reembolsadas"] == 1
        assert second["reembolsadas"] == 0
        assert user.credits_balance == 100
        assert len(_reversals(session, f"op-{request.id}")) == 1

    def test_el_saldo_cuadra_con_el_ledger(self, session, user):
        request = _charged_request(session, user, status=RequestStatus.FALLIDO.value)

        def ledger_total():
            return sum(
                row.amount
                for row in session.execute(
                    select(CreditLedger).where(CreditLedger.user_id == user.id)
                ).scalars()
            )

        before = ledger_total()
        refunds.refund_request(session, request.id)
        session.refresh(user)
        assert ledger_total() - before == 50
        assert user.credits_balance == 100


class TestSweepScope:
    def test_el_job_no_toca_a_otro_usuario(self, session, user):
        other, _ = accounts.register(session, email="otro@example.com", password="contrasena123")
        other.credits_balance = 10
        session.commit()
        _charged_request(session, user, status=RequestStatus.FALLIDO.value)
        refunds.refund_sweep(session)
        session.refresh(other)
        assert other.credits_balance == 10

    def test_el_job_ignora_incierto_y_confirmado(self, session, user):
        _charged_request(session, user, status=RequestStatus.INCIERTO.value)
        _charged_request(session, user, status=RequestStatus.CONFIRMADO.value)
        counts = refunds.refund_sweep(session)
        session.refresh(user)
        assert counts["revisadas"] == 0
        assert user.credits_balance == 0
