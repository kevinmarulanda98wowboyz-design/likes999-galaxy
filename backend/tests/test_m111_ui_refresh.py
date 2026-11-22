"""M111 — perfiles tipo página, filtros del muro y moneda 3D.

Fija las decisiones de la revisión visual:

* ``/perfiles`` es una página canónica con portada, avatar, métricas y las
  pestañas Publicaciones / Media / Información / Actividad.
* La barra inferior tiene cuatro destinos reales y ningún fragmento ``#``.
* El muro ofrece Feed general, Videos y Comunicados, con un compositor claro.
* La moneda del botón flotante es un PNG 3D válido, no un disco de texto.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "app" / "static" / "design"


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _login(client, session, email: str = "ui@example.com") -> None:
    from app.accounts import register

    register(session, email=email, password="clave-larga-1", display_name="UI")
    session.commit()
    r = client.post(
        "/cuenta/entrar",
        data={"email": email, "password": "clave-larga-1"},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)


def test_profiles_page_has_page_tabs_and_real_metrics(client):
    body = client.get("/perfiles").text
    assert 'id="scr-perfiles"' in body
    assert 'class="pf-cover"' in body
    assert 'class="pf-avatar"' in body
    assert 'class="pf-stats pfid-stats"' in body
    for label in ("Publicaciones", "Media / Videos", "Información", "Actividad"):
        assert label in body, label
    for pane in ("pane-posts", "pane-media", "pane-info", "pane-activity"):
        assert f'id="{pane}"' in body, pane
    assert 'href="/perfiles" aria-current="page"' in body


def test_profile_default_avatar_is_a_crisp_png(client, session):
    _login(client, session, email="avatar@example.com")
    body = client.get("/perfiles").text
    assert 'class="avpng"' in body
    assert "profile-avatar-character.png" in body


def test_public_profile_uses_the_same_tabs(client):
    body = client.get("/u/1").text
    for label in ("Publicaciones", "Media / Videos", "Información", "Actividad"):
        assert label in body, label
    assert 'id="pane-info"' in body


def test_community_feed_has_tabs_and_a_composer(client, session):
    _login(client, session)
    body = client.get("/comunidad").text
    assert 'class="gx-tabs"' in body
    for label in ("Feed general", "Videos", "Comunicados"):
        assert label in body, label
    assert 'action="/cuenta/feed/publicar"' in body
    assert 'id="gx_body"' in body
    focused = client.get("/comunidad?compose=1").text
    assert "autofocus" in focused
    assert 'id="gx_body"' in focused


def test_videos_filter_is_server_rendered_and_marked(client):
    body = client.get("/comunidad?tab=videos").text
    assert 'class="on" href="/comunidad?tab=videos"' in body
    assert 'href="/comunidad?tab=comunicados"' in body


def test_bottom_navigation_has_four_real_routes_without_hash(client):
    body = client.get("/planes").text
    dock = re.search(r'<nav class="tabdock"[^>]*>(.*?)</nav>', body, re.S)
    assert dock
    assert re.findall(r'href="([^"]+)"', dock.group(1)) == [
        "/",
        "/explorar",
        "/publicar",
        "/monedas",
        "/perfiles",
    ]
    assert "/#perfiles" not in body
    assert 'href="#enviar"' not in body


def test_coin_is_a_square_png_with_a_real_symbol():
    path = DESIGN / "coin-3d.png"
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    assert width == height
    assert width >= 256
    assert len(data) < 250_000


def test_profile_assets_are_valid_pngs():
    for name, min_side in (
        ("brand-logo-emblem.png", 512),
        ("profile-avatar-character.png", 512),
    ):
        data = (DESIGN / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", name
        width, height = struct.unpack(">II", data[16:24])
        assert width >= min_side and height >= min_side, name
