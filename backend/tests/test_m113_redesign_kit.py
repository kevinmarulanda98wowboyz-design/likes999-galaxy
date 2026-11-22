"""M113 — el kit de rediseño se aplica sin datos de maqueta.

Fija el lenguaje visual del kit (historias de cuentas oficiales, tarjetas de
clip 9:13, progreso de misiones y saldo con la moneda 3D) sobre las superficies
reales de GRIID 2.0. También fija lo que **no** se copia: las cifras y el arte
de demostración del ZIP no se sirven como si fueran datos de producción.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import social_feed
from app.accounts import register
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _login(client, session, email: str = "kit@example.com") -> None:
    register(session, email=email, password="clave-larga-1", display_name="Kit")
    session.commit()
    response = client.post(
        "/cuenta/entrar",
        data={"email": email, "password": "clave-larga-1"},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303)


def _css(body: str) -> str:
    return "".join(re.findall(r"<style[^>]*>(.*?)</style>", body, flags=re.S))


def test_explore_uses_the_kit_shell_and_real_empty_state(client):
    body = client.get("/explorar").text
    for marker in (
        'class="g2-hero"',
        'class="g2-hero-mark"',
        'class="g2-banner"',
        'class="g2-chips"',
        'class="g2-empty"',
        "Clips recientes",
    ):
        assert marker in body, marker
    assert "clip-demo-vertical-9x16" not in body
    assert "12.450" not in body


def test_explore_shows_real_official_accounts_and_clips(client, session):
    from app.db import User

    person, _bonus = register(
        session, email="oficial@example.com", password="clave-larga-1", display_name="Oficial"
    )
    session.commit()
    assert social_feed.set_verified(session, user_id=person.id, verified=True)
    social_feed.publish(
        session,
        user=session.get(User, person.id),
        body="Clip real de prueba",
        clip_url="/static/uploads/clip-real.mp4",
        clip_seconds=12,
    )
    body = client.get("/explorar").text
    assert 'class="g2-story-ring"' in body
    assert 'class="g2-clip"' in body
    assert "Clip real" in body
    assert "Oficial" in body


def test_missions_logged_in_have_real_progress_not_demo_numbers(client, session):
    _login(client, session)
    body = client.get("/misiones").text
    assert 'class="g2-summary"' in body
    assert 'class="g2-progress"' in body
    assert 'class="g2-mission-ic"' in body
    assert "Misiones completadas en el periodo" in body
    assert "2 de 5" not in body


def test_rewards_uses_real_balance_and_coin_asset(client, session):
    _login(client, session)
    body = client.get("/recompensas").text
    assert 'class="g2-balance"' in body
    assert 'class="g2-balance-num"' in body
    assert "/static/design/noir/v2/coins/coin-gold.svg" in body
    assert 'class="g2-reward-grid"' in body
    assert "Saldo real de tu cuenta" in body
    assert "12.450" not in body


def test_services_and_tournaments_use_kit_cards(client):
    services = client.get("/servicios").text
    assert 'class="g2-tile-grid"' in services
    assert 'class="g2-tile"' in services
    tournaments = client.get("/torneos").text
    assert 'class="g2-feature"' in tournaments
    assert "Estado: sin evento" in tournaments


def test_kit_css_is_served_and_keeps_the_five_destinations(client):
    body = client.get("/planes").text
    css = _css(body)
    for rule in (".g2-story-ring{", ".g2-clip{", ".g2-progress{", ".g2-reward{"):
        assert rule in css, rule
    dock = re.search(r'<nav class="tabdock"[^>]*>(.*?)</nav>', body, re.S)
    assert dock
    assert re.findall(r'href="([^"]+)"', dock.group(1)) == [
        "/",
        "/explorar",
        "/publicar",
        "/monedas",
        "/perfiles",
    ]
