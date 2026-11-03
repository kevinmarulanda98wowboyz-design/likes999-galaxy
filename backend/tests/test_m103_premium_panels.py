"""Paneles AAA: Planes e Historial (M103).

Fija lo que esta mision anadio a las dos superficies comerciales:

1. La rejilla de membresias lleva una insignia flotante por tarjeta destacada
   ("Mas popular" en Pro, "Elite" en el plan mas caro) y sigue sin un solo
   ``<script>``.
2. El historial estrena un filtro rapido que funciona **sin JavaScript**
   (radios nativos) y paneles con estetica de terminal.
3. Los estados de cada fila llevan color propio y un punto que late, pero el
   color no inventa nada: sale del tono que ya tradujo ``app.history``.

La hoja sigue siendo una sola y sin recursos remotos (CSP deny-by-default).
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.plans import PLANS


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def logged_in(client):
    """Una cuenta con sesion, para ver el historial con sus paneles."""
    client.post(
        "/cuenta/registro",
        data={
            "email": "paneles@example.com",
            "password": "x12345678",
            "password2": "x12345678",
            "terms": "si",
        },
        follow_redirects=False,
    )
    return client


def _body(html: str) -> str:
    """El documento sin la hoja de estilos, para mirar solo el marcado."""
    return html.split("</style>", 1)[1]


# --------------------------------------------------------------------------- #
# 1. Planes: insignia flotante y cero scripts
# --------------------------------------------------------------------------- #
class TestPlansBadges:
    def test_el_plan_recomendado_lleva_la_insignia_mas_popular(self, client):
        body = _body(client.get("/planes").text)
        assert '<span class="vipflag">Más popular</span>' in body

    def test_el_plan_mas_caro_lleva_la_insignia_elite(self, client):
        body = _body(client.get("/planes").text)
        assert '<span class="vipflag">Élite</span>' in body

    def test_cada_insignia_cuelga_de_su_tarjeta(self, client):
        """Dos insignias, una por tarjeta destacada; el resto, ninguna."""
        body = _body(client.get("/planes").text)
        assert body.count('class="vipflag"') == 2

    def test_la_tarjeta_mas_cara_es_la_de_elite(self, client):
        body = _body(client.get("/planes").text)
        top = max(PLANS, key=lambda p: p.price_usd)
        hot = re.search(r'<article class="viprow ringspin hot">(.*?)</article>', body, re.S)
        assert hot, "no se encontro la tarjeta destacada"
        assert '<span class="vipflag">Élite</span>' in hot.group(1)

    def test_planes_sigue_sin_scripts(self, client):
        """El contrato de M75 no se rompe: la pagina es solo HTML y CSS."""
        assert "<script" not in client.get("/planes").text


# --------------------------------------------------------------------------- #
# 2. Historial: filtro sin JavaScript
# --------------------------------------------------------------------------- #
class TestHistoryFilter:
    def test_el_filtro_son_radios_nativos(self, logged_in):
        """Nada de botones falsos: controles reales, alcanzables con el teclado."""
        body = _body(logged_in.get("/historial").text)
        radios = re.findall(r'<input class="sr" type="radio" name="hflt" id="([^"]+)"', body)
        assert radios[0] == "hflt-all"
        assert "hflt-crd" in radios

    def test_la_pestana_activa_es_todo_por_defecto(self, logged_in):
        body = _body(logged_in.get("/historial").text)
        assert re.search(r'id="hflt-all" checked', body)

    def test_sin_sesion_no_hay_filtro_ni_paneles(self, client):
        body = _body(client.get("/historial").text)
        assert 'class="hfilter"' not in body
        assert 'class="hpanel"' not in body

    def test_el_historial_no_necesita_javascript(self, logged_in):
        """El filtro se resuelve con ``:checked`` en la hoja, no con un script."""
        assert "<script" not in logged_in.get("/historial").text

    def test_el_indice_de_columnas_cuenta_las_pestanas(self, logged_in):
        body = _body(logged_in.get("/historial").text)
        cols = re.search(r'<div class="hfilter" data-cols="(\d)"', body)
        assert cols, "la barra no declara cuantas pestanas tiene"
        labels = re.findall(r'<label class="hftab"', body)
        assert int(cols.group(1)) == len(labels)


# --------------------------------------------------------------------------- #
# 3. Historial: paneles de terminal e insignias de estado
# --------------------------------------------------------------------------- #
class TestHistoryPanels:
    def test_las_dos_secciones_son_paneles_de_terminal(self, logged_in):
        body = _body(logged_in.get("/historial").text)
        kinds = re.findall(r'<section class="hpanel" data-kind="([^"]+)">', body)
        assert kinds == ["req", "crd"]

    def test_cada_panel_tiene_barra_de_terminal(self, logged_in):
        body = _body(logged_in.get("/historial").text)
        assert body.count('class="hterm-bar"') == 2

    def test_los_titulos_siguen_presentes(self, logged_in):
        """El rediseno no puede perder los titulos que fija M97."""
        body = logged_in.get("/historial").text
        assert "Solicitudes registradas" in body
        assert "Movimientos de creditos" in body

    def test_la_fila_lleva_un_punto_de_estado(self, logged_in):
        """Cada fila con dato trae el punto; las vacias no pintan fila."""
        body = _body(logged_in.get("/historial").text)
        filas = re.findall(r'<li class="plit">', body)
        puntos = re.findall(r'<span class="hdot" aria-hidden="true"></span>', body)
        assert len(puntos) == len(filas)

    def test_los_tonos_de_estado_tienen_color_propio(self):
        """Los cuatro tonos del dominio se visten; ninguno queda sin color."""
        from app import chrome

        css = chrome.PREMIUM_STYLE
        for tone in ("ok", "warn", "info", "bad", "dim"):
            assert f".plit .pla.{tone}{{" in css, tone


# --------------------------------------------------------------------------- #
# 4. Coherencia: una sola hoja, sin recursos remotos, movimiento controlado
# --------------------------------------------------------------------------- #
class TestCoherence:
    @pytest.mark.parametrize("path", ["/planes", "/historial"])
    def test_una_sola_hoja_por_pagina(self, client, path):
        assert client.get(path).text.count("<style") == 1

    @pytest.mark.parametrize("path", ["/planes", "/historial"])
    def test_sin_recursos_remotos(self, client, path):
        body = client.get(path).text
        assert "@import" not in body
        assert "cdn." not in body

    def test_la_capa_usa_los_tokens_de_movimiento(self):
        """Ni una curva improvisada: todo pasa por ``--ease`` y ``--dur``."""
        from app.premium_panels import PANELS_CSS

        assert "var(--ease" in PANELS_CSS
        assert "var(--dur" in PANELS_CSS

    def test_el_movimiento_se_apaga_con_prefers_reduced_motion(self):
        from app.premium_panels import PANELS_CSS

        block = PANELS_CSS.split("@media(prefers-reduced-motion:reduce){", 1)
        assert len(block) == 2, "falta el bloque de movimiento reducido"
        assert "animation:none" in block[1]

    def test_la_capa_esta_en_la_hoja_unica(self):
        from app import chrome

        assert ".viprow .vipflag" in chrome.PREMIUM_STYLE
        assert ".hpanel" in chrome.PREMIUM_STYLE
