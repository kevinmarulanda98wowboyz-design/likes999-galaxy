"""GRIID 2.0: navegación canónica y superficies honestas.

Las cinco pestañas apuntan a rutas reales y las páginas nuevas no inventan
métricas: sin sesión invitan a entrar; sin eventos reales lo dicen.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _dock(body: str) -> str:
    match = re.search(r'<nav class="tabdock"[^>]*>(.*?)</nav>', body, re.S)
    assert match, "falta la barra inferior"
    return match.group(1)


def test_dock_has_five_real_destinations(client):
    dock = _dock(client.get("/explorar").text)
    assert re.findall(r'href="([^"]+)"', dock) == [
        "/",
        "/explorar",
        "/publicar",
        "/monedas",
        "/perfiles",
    ]


def test_search_marks_explore(client):
    dock = _dock(client.get("/buscar").text)
    assert re.search(r'href="/explorar" aria-current="page"', dock)


def test_publish_and_coins_redirect_to_existing_flows(client):
    publish = client.get("/publicar", follow_redirects=False)
    assert publish.status_code == 303
    assert publish.headers["location"] == "/comunidad?compose=1"

    coins = client.get("/monedas", follow_redirects=False)
    assert coins.status_code == 303
    assert coins.headers["location"] == "/cuenta"


@pytest.mark.parametrize(
    "path,needle",
    [
        ("/explorar", "Explora. Publica. Crece."),
        ("/misiones", "Necesitas una cuenta"),
        ("/notificaciones", "Necesitas una cuenta"),
        ("/torneos", "Todavía no hay torneos registrados"),
        ("/recompensas", "Tu saldo"),
        ("/servicios", "Servicios y herramientas"),
    ],
)
def test_new_surfaces_render_without_fake_data(client, path, needle):
    response = client.get(path)
    assert response.status_code == 200
    assert needle in response.text


def test_claim_without_session_goes_to_login(client):
    response = client.post(
        "/misiones/cobrar",
        data={"mission_key": "d_likes"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/cuenta/entrar"


def test_new_surfaces_do_not_invent_demo_metrics(client):
    for path in ("/explorar", "/torneos", "/recompensas"):
        body = client.get(path).text
        assert "12.4K" not in body
        assert "demo" not in body.lower() or "demostración" in body.lower()
