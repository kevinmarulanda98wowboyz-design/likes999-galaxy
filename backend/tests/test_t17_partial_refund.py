"""T-17 — reembolso parcial proporcional, idempotente y topado."""

from __future__ import annotations

import pytest

from app import accounts, refunds
from app.db import CreditLedger, LikeRequest, User
from app.domain import RequestStatus


@pytest.fixture()
def user(session):
    user, _ = accounts.register(
        session, email="parcial@example.com", password="contrasena123"
    )
    user.credits_balance = 100
    session.commit()
    return user


def _charged(session, user, *, cost=50, status=RequestStatus.NO_CONFIRMADO.value):
    request = LikeRequest(
        uid="123456789",
        region="BR",
        status=RequestStatus.SOLICITADO.value,
        provider="ff-guests",
        requested_amount=80,
        source="web_account",
        actor=f"user:{user.id}",
    )
    session.add(request)
    session.flush()
    user.credits_balance = int(user.credits_balance) - cost
    session.add(
        CreditLedger(
            user_id=user.id,
            reason="free_send",
            amount=-cost,
            balance_after=int(user.credits_balance),
            reference=f"op-{request.id}",
        )
    )
    request.status = status
    session.commit()
    return request


class TestProporcional:
    def test_tres_de_ochenta_devuelve_la_fraccion(self, session, user):
        request = _charged(session, user)
        result = refunds.refund_partial(
            session, request.id, entregados=3, solicitados=80
        )
        # ceil(50 * 77 / 80) = 49
        assert result == {"refunded": True, "reason": "reembolso_parcial", "amount": 49}
        session.refresh(user)
        assert int(user.credits_balance) == 99
        session.refresh(request)
        assert request.status == RequestStatus.REEMBOLSADO.value

    def test_cero_de_ochenta_devuelve_todo(self, session, user):
        request = _charged(session, user)
        result = refunds.refund_partial(
            session, request.id, entregados=0, solicitados=80
        )
        assert result["amount"] == 50
        session.refresh(user)
        assert int(user.credits_balance) == 100

    def test_entrega_completa_no_reembolsa(self, session, user):
        request = _charged(session, user)
        result = refunds.refund_partial(
            session, request.id, entregados=80, solicitados=80
        )
        assert result == {"refunded": False, "reason": "entrega_completa", "amount": 0}
        session.refresh(user)
        assert int(user.credits_balance) == 50

    def test_repetir_la_misma_secuencia_no_duplica(self, session, user):
        request = _charged(session, user)
        first = refunds.refund_partial(session, request.id, entregados=3, solicitados=80)
        second = refunds.refund_partial(session, request.id, entregados=3, solicitados=80)
        assert first["refunded"] is True
        assert second == {"refunded": False, "reason": "ya_reembolsado", "amount": 0}
        session.refresh(user)
        assert int(user.credits_balance) == 99

    def test_dos_secuencias_no_superan_el_cargo(self, session, user):
        request = _charged(session, user)
        first = refunds.refund_partial(
            session, request.id, entregados=3, solicitados=80, seq=1
        )
        second = refunds.refund_partial(
            session, request.id, entregados=3, solicitados=80, seq=2
        )
        assert first["amount"] == 49
        assert second["amount"] == 1  # topado al cargo total (50)
        session.refresh(user)
        assert int(user.credits_balance) == 100

    def test_incierto_pasa_por_no_confirmado_antes_de_reembolsar(self, session, user):
        request = _charged(session, user, status=RequestStatus.INCIERTO.value)
        result = refunds.refund_partial(
            session, request.id, entregados=1, solicitados=4
        )
        assert result["refunded"] is True
        assert result["amount"] == 38  # ceil(50 * 3 / 4)
        session.refresh(request)
        assert request.status == RequestStatus.REEMBOLSADO.value

    def test_sin_cargo_no_reembolsa(self, session, user):
        request = LikeRequest(
            uid="123456789",
            region="BR",
            status=RequestStatus.NO_CONFIRMADO.value,
            provider="simulated",
            requested_amount=10,
            source="api_client",
        )
        session.add(request)
        session.commit()
        result = refunds.refund_partial(
            session, request.id, entregados=0, solicitados=10
        )
        assert result["reason"] == "sin_cargo"

    def test_el_reembolso_completo_previo_gana(self, session, user):
        request = _charged(session, user)
        full = refunds.refund_request(session, request.id)
        assert full["refunded"] is True
        partial = refunds.refund_partial(
            session, request.id, entregados=0, solicitados=80
        )
        assert partial["reason"] == "ya_reembolsado"
        session.refresh(user)
        assert int(user.credits_balance) == 100
