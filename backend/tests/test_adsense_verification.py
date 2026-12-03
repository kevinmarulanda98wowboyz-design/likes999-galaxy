"""Verificacion de propiedad de AdSense en la superficie publica.

Google comprueba la propiedad del sitio leyendo el HTML publico de
``https://griid.online``, que redirige a ``/v2``. La prueba fija tres cosas:

* el loader oficial (y solo el loader) esta en el ``<head>`` del shell,
* el ``publisher id`` es exactamente el de la cuenta,
* la CSP de ``/v2`` permite ese host sin abrir frames publicitarios.

No hay unidades de anuncio: ``adsbygoogle.push`` o ``data-ad-slot`` en el HTML
serian una regresion de alcance, no una mejora.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.v2_surface import ADSENSE_SCRIPT_ORIGIN, DIST

PUBLISHER_ID = "ca-pub-4628365603985976"
LOADER_SRC = (
    "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"
    f"?client={PUBLISHER_ID}"
)
INDEX_SOURCE = Path(__file__).resolve().parents[2] / "frontend" / "index.html"

needs_build = pytest.mark.skipif(
    not (DIST / "index.html").exists(), reason="frontend/dist no compilado"
)


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _head(html: str) -> str:
    start = html.find("<head>")
    end = html.find("</head>")
    assert start != -1 and end != -1, "el documento no tiene <head>"
    return html[start:end]


class TestTheSourceShellCarriesTheLoader:
    def test_the_publisher_id_is_the_configured_account(self):
        head = _head(INDEX_SOURCE.read_text(encoding="utf-8"))
        assert LOADER_SRC in head

    def test_the_loader_is_async_and_anonymous(self):
        head = _head(INDEX_SOURCE.read_text(encoding="utf-8"))
        start = head.find(LOADER_SRC)
        tag_start = head.rfind("<script", 0, start)
        tag = head[tag_start : head.find(">", start)]
        assert "async" in tag
        assert 'crossorigin="anonymous"' in tag

    def test_the_loader_appears_exactly_once(self):
        html = INDEX_SOURCE.read_text(encoding="utf-8")
        assert html.count(LOADER_SRC) == 1

    def test_no_ad_unit_or_auto_ads_markup_is_added(self):
        html = INDEX_SOURCE.read_text(encoding="utf-8")
        for marker in ("adsbygoogle.push", "data-ad-slot", "data-ad-client", "data-full-width-responsive"):
            assert marker not in html, marker


@needs_build
class TestThePublishedShellCarriesTheLoader:
    def test_v2_serves_the_loader_in_the_head(self, client):
        r = client.get("/v2")
        assert r.status_code == 200
        assert LOADER_SRC in _head(r.text)

    def test_the_root_redirect_ends_in_a_document_with_the_loader(self, client):
        r = client.get("/", follow_redirects=True)
        assert r.status_code == 200
        assert LOADER_SRC in _head(r.text)

    def test_client_routes_serve_the_same_loader(self, client):
        for path in ("/v2/explorar", "/v2/historias", "/v2/economia"):
            r = client.get(path)
            assert r.status_code == 200, path
            assert LOADER_SRC in _head(r.text), path

    def test_the_csp_allows_only_the_loader_host(self, client):
        csp = client.get("/v2").headers["content-security-policy"]
        assert ADSENSE_SCRIPT_ORIGIN in csp
        assert "script-src 'self' " + ADSENSE_SCRIPT_ORIGIN in csp
        assert "default-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp

    def test_the_csp_keeps_ad_frames_closed(self, client):
        csp = client.get("/v2").headers["content-security-policy"]
        for hostile in ("googleads.g.doubleclick.net", "tpc.googlesyndication.com", "*"):
            assert hostile not in csp, hostile

    def test_the_shell_is_still_never_cached(self, client):
        assert client.get("/v2").headers["cache-control"] == "no-store"
