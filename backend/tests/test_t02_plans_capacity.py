"""T-02 — los planes publican capacidad real y una base de medida honesta.

Las capacidades (1500/3500/6000) y los precios (4/8/15 USD) son los vigentes:
esta tarea **no** los cambia. Lo que cambia es como se presentan: el tope es
"hasta N/dia segun disponibilidad" y se cuenta sobre entregas verificadas.
"""

from __future__ import annotations

import datetime as dt

from app import plans, plans_page, public_portal
from app.db import LikeRequest


def test_capacidades_y_precios_vigentes_no_cambian():
    assert [(p.code, p.daily_cap, p.price_usd) for p in plans.PLANS] == [
        ("starter", 1500, 4),
        ("pro", 3500, 8),
        ("elite", 6000, 15),
    ]


def test_todos_los_planes_declaran_base_medida():
    assert all(p.delivery_basis == "measured" for p in plans.PLANS)


def test_to_dict_expone_capacidad_y_base():
    payload = plans.get_plan("pro").to_dict()
    assert payload["daily_cap"] == 3500
    assert payload["delivery_basis"] == "measured"
    assert payload["queue_priority"] == 1
    assert payload["analytics"] is False
    assert plans.get_plan("elite").to_dict()["analytics"] is True


def test_la_pagina_no_promete_una_cantidad_fija():
    body = plans_page.plans_page(nonce="n0nce", delivered_24h=0)
    assert "hasta 1.500 likes/día según disponibilidad" in body
    assert "hasta 3.500 likes/día según disponibilidad" in body
    assert "hasta 6.000 likes/día según disponibilidad" in body
    assert "1500 likes por dia" not in body
    assert "likes entregados y verificados en las ultimas 24 h" in body
    assert "Cola VIP" in body


def test_la_pagina_muestra_el_contador_medido():
    body = plans_page.plans_page(nonce="n0nce", delivered_24h=1284)
    assert "<strong>1.284</strong>" in body


def _request(session, *, status: str, likes: int | None, hours_ago: float) -> LikeRequest:
    moment = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_ago)
    row = LikeRequest(
        uid="100000001",
        region="BR",
        status=status,
        provider="simulated",
        requested_amount=likes or 0,
        likes_added=likes,
        updated_at=moment,
    )
    session.add(row)
    session.commit()
    return row


def test_el_contador_solo_cuenta_lo_confirmado(session):
    _request(session, status="confirmado", likes=120, hours_ago=1)
    _request(session, status="no_confirmado", likes=999, hours_ago=1)
    _request(session, status="simulado", likes=999, hours_ago=1)
    _request(session, status="confirmado", likes=50, hours_ago=25)
    assert public_portal.count_delivered_last_24h(session) == 120


def test_el_contador_es_cero_sin_entregas(session):
    _request(session, status="fallido", likes=None, hours_ago=1)
    assert public_portal.count_delivered_last_24h(session) == 0
