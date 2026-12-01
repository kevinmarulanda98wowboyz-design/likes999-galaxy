"""M95 — la portada se llama Home, lleva el banner oficial y no se cae por un adorno.

Tres cosas que la auditoria de historial dejo abiertas:

1. **La vista principal no tenia nombre.** La raiz ``/`` se llamaba ``landing`` y
   su funcion ``landing_endpoint``; el producto la llama *Home* y ``/galaxy`` es
   la consola premium de UID, una superficie distinta. Se fija que la raiz se
   llame ``home`` y que ``/index`` sea un alias, no una segunda vista.
2. **El banner oficial no existia.** La portada solo tenia slots de patrocinio
   (``app.banners``) y unidades de red (``app.ads``). Faltaba la tarjeta de la
   casa, y no puede confundirse con un anuncio: **no** dice *Patrocinado*.
3. **El podio del Salon de la Fama tumbaba la Home.** Se calcula en cada carga
   de la raiz; si la lectura falla (esquema sin migrar, base bloqueada), la
   portada debe servirse igual con el podio en blanco. Un adorno nunca puede
   provocar un 500 en la pagina principal.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


# --------------------------------------------------------------------------- #
# 1. Home: nombre, alias y superficie
# --------------------------------------------------------------------------- #
class TestHomeIsTheRoot:
    def test_la_raiz_se_llama_home(self):
        names = {getattr(r, "name", "") for r in app.routes}
        assert "home" in names
        assert "landing_endpoint" not in names

    def test_la_raiz_y_index_llevan_a_la_app_v2(self, client):
        """La entrada del dominio es la app Stitch de ``/v2``."""
        for path in ("/", "/index"):
            raw = client.get(path, follow_redirects=False)
            assert raw.status_code == 307, path
            assert raw.headers["location"] == "/v2", path
        assert client.get("/v2").status_code == 200

    def test_galaxy_conserva_la_consola_historica(self, client):
        """``/galaxy`` sigue renderizando la consola, ya no redirige a ``/``.

        Si redirigiera a la raiz el usuario acabaria en ``/v2`` y la vista
        historica quedaria inalcanzable.
        """
        raw = client.get("/galaxy", follow_redirects=False)
        assert raw.status_code == 200
        assert 'id="scr-inicio"' in raw.text

    def test_la_marca_del_header_vuelve_al_inicio(self, client):
        assert '<a class="bmark" href="/">' in client.get("/galaxy").text


# --------------------------------------------------------------------------- #
# 2. Banner oficial: es de la casa, no un anuncio
# --------------------------------------------------------------------------- #
class TestOfficialBanner:
    def test_el_banner_se_pinta_en_la_portada(self, client):
        body = client.get("/galaxy").text
        assert 'class="official-banner' in body
        assert "Banner oficial de GRIID.online" in body

    def test_el_banner_no_se_pinta_en_el_muro(self, client):
        """En Comunidad competiria con el feed de los jugadores."""
        assert 'class="official-banner' not in client.get("/comunidad").text

    def test_el_banner_no_dice_patrocinado(self, client):
        """Es contenido propio: rotularlo como anuncio mentiria al reves."""
        banner = re.search(
            r'<aside class="official-banner.*?</aside>', client.get("/galaxy").text, re.S
        )
        assert banner is not None
        assert "Patrocinado" not in banner.group(0)
        assert "Espacio disponible" not in banner.group(0)

    def test_el_banner_no_anade_ninguna_peticion(self, client):
        """Todo el arte es SVG en linea: la CSP sigue en ``default-src 'none'``."""
        banner = re.search(
            r'<aside class="official-banner.*?</aside>', client.get("/galaxy").text, re.S
        )
        assert banner is not None
        markup = banner.group(0)
        assert "<svg" in markup
        for bad in ("<img", "<iframe", "<script", "http://", "https://"):
            assert bad not in markup, bad

    def test_el_banner_tiene_destino(self, client):
        assert 'href="/planes"' in client.get("/galaxy").text


# --------------------------------------------------------------------------- #
# 3. Un adorno nunca rompe la portada
# --------------------------------------------------------------------------- #
class TestThePodiumNeverBreaksTheHome:
    def test_la_portada_sobrevive_a_un_podio_roto(self, client, monkeypatch):
        from app import hall_of_fame

        def _boom(session):
            raise RuntimeError("base bloqueada")

        monkeypatch.setattr(hall_of_fame, "podium", _boom)
        r = client.get("/galaxy")
        assert r.status_code == 200
        assert "Salon de la Fama" in r.text

    def test_el_muro_no_calcula_el_podio(self, client, monkeypatch):
        from app import hall_of_fame

        def _boom(session):  # pragma: no cover - no debe llamarse
            raise AssertionError("el muro no calcula el podio")

        monkeypatch.setattr(hall_of_fame, "podium", _boom)
        assert client.get("/comunidad").status_code == 200
