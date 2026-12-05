"""T-06 — contador de entrega verificable.

Cinco casos: sin lecturas, una lectura, dos lecturas independientes con aumento,
una lectura del propio proveedor y un descenso. Solo el tercero confirma; el
resto devuelve ``None`` (nunca ``0``).
"""

from __future__ import annotations

import datetime as dt

import pytest

from app import delivery_counter, verification
from app.db import LikeRequest


@pytest.fixture()
def request_id(session) -> int:
    row = LikeRequest(uid="100000001", region="BR", status="enviado", provider="simulated")
    session.add(row)
    session.commit()
    return row.id


def _at(minutes_ago: float) -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)


def test_sin_lecturas_no_hay_medicion(session, request_id):
    assert delivery_counter.measure(session, request_id=request_id) == (
        verification.VerificationVerdict.NO_VERIFICABLE,
        None,
    )
    assert delivery_counter.delivered_likes(session, request_id=request_id) is None


def test_una_sola_lectura_no_mide(session, request_id):
    delivery_counter.record_reading(
        session,
        uid="100000001",
        region="BR",
        likes=1000,
        source="profile_read",
        request_id=request_id,
        observed_at=_at(10),
    )
    assert delivery_counter.delivered_likes(session, request_id=request_id) is None


def test_dos_lecturas_independientes_confirman_el_aumento(session, request_id):
    delivery_counter.record_reading(
        session, uid="100000001", region="BR", likes=1000, source="profile_read",
        request_id=request_id, observed_at=_at(10),
    )
    delivery_counter.record_reading(
        session, uid="100000001", region="BR", likes=1080, source="profile_read",
        request_id=request_id, observed_at=_at(1),
    )
    verdict, delta = delivery_counter.measure(session, request_id=request_id)
    assert verdict is verification.VerificationVerdict.CONFIRMADO
    assert delta == 80
    assert delivery_counter.delivered_likes(session, request_id=request_id) == 80
    assert delivery_counter.is_confirmed(session, request_id=request_id) is True


def test_la_lectura_del_proveedor_no_confirma(session, request_id):
    delivery_counter.record_reading(
        session, uid="100000001", region="BR", likes=1000, source="profile_read",
        request_id=request_id, observed_at=_at(10),
    )
    delivery_counter.record_reading(
        session, uid="100000001", region="BR", likes=1080, source="provider_dispatch",
        request_id=request_id, observed_at=_at(1),
    )
    assert delivery_counter.delivered_likes(session, request_id=request_id) is None
    assert delivery_counter.is_confirmed(session, request_id=request_id) is False


def test_un_descenso_no_confirma(session, request_id):
    delivery_counter.record_reading(
        session, uid="100000001", region="BR", likes=1000, source="profile_read",
        request_id=request_id, observed_at=_at(10),
    )
    delivery_counter.record_reading(
        session, uid="100000001", region="BR", likes=950, source="profile_read",
        request_id=request_id, observed_at=_at(1),
    )
    verdict, delta = delivery_counter.measure(session, request_id=request_id)
    assert verdict is verification.VerificationVerdict.DESCENSO
    assert delta == -50
    assert delivery_counter.delivered_likes(session, request_id=request_id) is None


def test_un_delta_cero_no_es_una_entrega(session, request_id):
    delivery_counter.record_reading(
        session, uid="100000001", region="BR", likes=1000, source="profile_read",
        request_id=request_id, observed_at=_at(10),
    )
    delivery_counter.record_reading(
        session, uid="100000001", region="BR", likes=1000, source="profile_read",
        request_id=request_id, observed_at=_at(1),
    )
    verdict, delta = delivery_counter.measure(session, request_id=request_id)
    assert verdict is verification.VerificationVerdict.SIN_CAMBIO
    assert delta == 0
    assert delivery_counter.delivered_likes(session, request_id=request_id) is None
