"""M109 — invariantes de layout: paneles ocultos estrictos y sin choque de barras.

Fija dos cosas que, si se rompen, se ven como "deformacion en movil":

1. **Todo overlay o panel inactivo se oculta con ``display:none``, no con
   ``opacity``/``visibility``.** Un panel escondido solo por opacidad sigue
   ocupando su caja y, en una pantalla estrecha, empuja o tapa al de al lado.
   ``display:none`` lo saca del flujo del todo. Se comprueba sobre el CSS que el
   servidor entrega de verdad (la consola carga las dos hojas), no sobre el
   archivo fuente.
2. **Todas las superficies montan una sola barra inferior.** La consola y la
   web publica comparten el mismo componente ``.tabdock`` y la misma lista de
   destinos. El ancho lo adapta el armazon de cada pagina; no hay una segunda
   barra que ocultar por CSS.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def _css_of(body: str) -> str:
    """Todo el CSS servido en una respuesta (las etiquetas ``<style>``)."""
    return "".join(re.findall(r"<style[^>]*>(.*?)</style>", body, flags=re.S))


def _rule(css: str, selector: str) -> str:
    """Cuerpo de la regla ``selector{...}``, o ``""`` si no aparece.

    ``selector`` incluye su llave de apertura (``".ov{"``) y se escapa, asi que
    no confunde a ``.ov.on{`` ni a ``.overlay{``.
    """
    m = re.search(re.escape(selector) + r"\s*([^}]*)\}", css)
    return m.group(1) if m else ""


# =========================================================================== #
# 1. Los overlays y paneles inactivos se ocultan con display:none estricto
# =========================================================================== #
#: Cada selector es un contenedor que debe arrancar fuera del flujo. ``.screen``
#: y ``.mspanel`` son pantallas/pestanas; el resto, velos o modales.
HIDDEN_BY_DEFAULT = (".ov{", ".modal{", ".hof-ov{", ".screen{", ".mspanel{", ".load{")


class TestInactivePanelsAreHiddenStrictly:
    @pytest.mark.parametrize("selector", HIDDEN_BY_DEFAULT)
    def test_the_default_rule_hides_with_display_none(self, client, selector):
        css = _css_of(client.get("/galaxy").text)
        body = _rule(css, selector)
        assert body, f"no se encontro la regla {selector}"
        assert "display:none" in body.replace(" ", ""), selector

    @pytest.mark.parametrize("selector", HIDDEN_BY_DEFAULT)
    def test_it_does_not_hide_with_opacity_or_visibility_only(self, client, selector):
        """``opacity:0``/``visibility:hidden`` dejan la caja ocupando sitio.

        Es justo el patron que produce solapamientos en movil: el panel no se
        ve, pero sigue empujando el layout. El proyecto usa ``display:none``.
        """
        css = _css_of(client.get("/galaxy").text)
        body = _rule(css, selector).replace(" ", "")
        assert "opacity:0" not in body, selector
        assert "visibility:hidden" not in body, selector

    def test_the_active_screen_is_the_only_one_displayed(self, client):
        css = _css_of(client.get("/galaxy").text)
        # La regla con ambito de la consola es la que decide que se ve.
        assert "display:block" in _rule(
            css, 'body[data-shell="app"] .screen.active{'
        ).replace(" ", "")
        # Solo una pantalla arranca activa; el resto quedan en display:none.
        body = client.get("/galaxy").text
        assert body.count('class="screen active"') == 1

    def test_the_active_mission_panel_is_displayed(self, client):
        css = _css_of(client.get("/galaxy").text)
        assert "display:block" in _rule(
            css, 'body[data-shell="app"] .mspanel.active{'
        ).replace(" ", "")


# =========================================================================== #
# 2. Sin choque de barras de navegacion
# =========================================================================== #
class TestNoNavigationClash:
    def _dock(self, body: str) -> str:
        match = re.search(
            r'<nav class="tabdock"[^>]*aria-label="Navegacion inferior"[^>]*>(.*?)</nav>',
            body,
            re.S,
        )
        assert match, "falta la barra inferior unica"
        return match.group(1)

    def test_every_surface_mounts_exactly_one_shared_bar(self, client):
        for path in (
            "/galaxy",
            "/consulta",
            "/comunidad",
            "/explorar",
            "/perfiles",
            "/planes",
            "/cuenta",
            "/cuenta/ajustes",
            "/u/1",
        ):
            body = client.get(path).text
            assert body.count('aria-label="Navegacion inferior"') == 1, path
            assert 'class="tabdock"' in body, path
            assert 'class="tabbar"' not in body, path

    def test_the_console_does_not_hide_the_shared_bar(self, client):
        css = _css_of(client.get("/galaxy").text)
        assert "display:none" not in _rule(
            css, 'body[data-shell="app"] .tabdock{'
        ).replace(" ", "")

    def test_active_tab_matches_the_route(self, client):
        expected = {
            "/explorar": "/explorar",
            "/perfiles": "/perfiles",
            "/cuenta": "/monedas",
            "/u/1": "/perfiles",
        }
        for path, href in expected.items():
            dock = self._dock(client.get(path).text)
            assert f'href="{href}" aria-current="page"' in dock, path

    def test_routes_without_a_primary_destination_do_not_fake_active(self, client):
        for path in ("/galaxy", "/comunidad", "/planes", "/consulta", "/cuenta/ajustes"):
            dock = self._dock(client.get(path).text)
            assert 'aria-current="page"' not in dock, path

    def test_the_root_hands_over_to_the_v2_app(self, client):
        raw = client.get("/", follow_redirects=False)
        assert raw.status_code == 307
        assert raw.headers["location"] == "/v2"
        assert 'id="scr-inicio"' in client.get("/galaxy").text


# =========================================================================== #
# 3. La banda grafica no comparte selector con el banner de alertas
# =========================================================================== #
class TestBannerArtIsScoped:
    """La banda decorativa y el aviso ``#msg`` son componentes distintos.

    Compartir ``.banner`` hacia que el aviso heredara ``margin:-16px`` y
    ``overflow:hidden`` de la banda: en movil el texto se recortaba contra el
    borde de ``.wrap-app``. La banda tiene que llevar su propia clase.
    """

    def test_the_decorative_band_has_its_own_class(self, client):
        assert 'class="banner-art"' in client.get("/portal").text

    def test_the_alert_banner_does_not_get_the_band_negative_margins(self, client):
        css = _css_of(client.get("/galaxy").text)
        assert "margin:-16px" not in _rule(css, ".banner{").replace(" ", "")

    def test_the_console_status_banner_keeps_the_alert_class(self, client):
        body = client.get("/galaxy").text
        assert 'id="msg" class="banner"' in body
        assert 'id="msg" class="banner-art"' not in body

    def test_the_served_css_does_not_use_the_missing_text_token(self, client):
        assert "var(--text)" not in _css_of(client.get("/galaxy").text)
