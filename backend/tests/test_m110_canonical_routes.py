"""M110: una sola pagina por destino y alias historicos sin duplicar vistas.

La consola conserva solo sus pantallas propias (Inicio y Likes). Comunidad,
Perfiles, Planes y Directorio son paginas canonicas enlazadas. Los alias viejos
redirigen con 308; no vuelven a renderizar una copia.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def test_console_has_no_duplicate_screens(client):
    body = client.get("/galaxy").text
    for name in ("comunidad", "perfiles", "historial", "planes"):
        assert f'id="scr-{name}"' not in body, name
    for name in ("inicio", "likes"):
        assert f'id="scr-{name}"' in body, name


def test_console_navigation_targets_canonical_pages(client):
    body = client.get("/galaxy").text
    for href in ("/comunidad", "/perfiles", "/planes"):
        assert f'href="{href}"' in body, href
    assert 'href="/#perfiles"' not in body
    assert 'href="/cuenta/feed"' not in body
    # El directorio se enlaza desde Ajustes y el buscador, no desde la consola.
    assert 'href="/directorio"' in client.get("/cuenta/ajustes").text
    assert 'href="/directorio"' in client.get("/buscar").text


def test_root_and_index_redirect_to_the_v2_app(client):
    for path in ("/", "/index"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 307, path
        assert r.headers["location"] == "/v2", path


def test_galaxy_renders_the_console_instead_of_redirecting(client):
    r = client.get("/galaxy", follow_redirects=False)
    assert r.status_code == 200
    assert 'id="scr-inicio"' in r.text


def test_legacy_feed_redirects_to_community(client):
    r = client.get("/cuenta/feed", follow_redirects=False)
    assert r.status_code == 308
    assert r.headers["location"] == "/comunidad"


def test_legacy_feed_redirect_keeps_notice(client):
    r = client.get("/cuenta/feed?ok=publicado", follow_redirects=False)
    assert r.status_code == 308
    assert r.headers["location"] == "/comunidad?ok=publicado"


def test_profiles_is_a_canonical_page_not_a_redirect(client):
    r = client.get("/perfiles", follow_redirects=False)
    assert r.status_code == 200
    assert 'id="scr-perfiles"' in r.text
    assert "Media / Videos" in r.text
    assert 'href="/perfiles" aria-current="page"' in r.text


def test_directory_is_the_verified_accounts_page(client):
    r = client.get("/directorio")
    assert r.status_code == 200
    assert "Directorio social" in r.text
