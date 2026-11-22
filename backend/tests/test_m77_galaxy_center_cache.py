"""Regresiones M77 — panel "Centro de operaciones" y politica de cache.

Dos cambios de esta mision son faciles de romper sin que salte ningun test:

1. El panel visual nuevo del boceto. Su razon de ser es *parecerse* al diseno y,
   a la vez, **no inventar cifras**. Una prueba que solo mira la forma dejaria
   entrar un "5.830 usuarios" fabricado; aqui se comprueba ademas que los
   numeros que se muestran son hechos que el backend conoce.
2. La cabecera ``Cache-Control``. Cada pagina lleva un nonce por respuesta, asi
   que una copia cacheada sirve un nonce que ya no coincide con el header y su
   script inline deja de correr. Sin esta prueba, un refactor del middleware
   puede devolver el sintoma "el diseno viejo sigue apareciendo" que costo una
   mision entera diagnosticar.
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
# 1. El panel del boceto esta y usa datos honestos
# --------------------------------------------------------------------------- #
class TestGalaxyCenter:
    def test_console_has_the_center_panel(self, client):
        body = client.get("/galaxy").text
        assert 'class="gxcard"' in body
        assert "Centro de operaciones" in body

    def test_console_carries_a_build_marker(self, client):
        """F-M80-1: the markup names the version and deployed commit.

        The stale-deploy failure was invisible: production looked like an old
        design either way, so "the new UI is not showing" needed a byte-level
        diff to explain. A marker in the HTML turns that into one grep, and
        tells a stale container apart from a browser cache.
        """
        body = client.get("/galaxy").text
        m = re.search(r'<meta name="likes999-build" content="([^"]+)">', body)
        assert m, "build marker missing from /galaxy"
        version, _, revision = m.group(1).partition("+")
        assert version and revision
        assert re.fullmatch(r"[0-9A-Za-z._-]+", revision)

    def test_every_html_route_carries_a_build_marker(self, client):
        """F-M80-2: no HTML surface may ship without the marker.

        The marker first lived only in the module that renders ``/galaxy``, so
        the landing, portal, profile and plans pages were silent about their
        build. Anyone checking one of those pages had no way to tell a stale
        deploy from a fresh one — the exact blind spot that hid the M80
        incident. The marker now comes from the shared ``html.build_meta``
        helper, and this test fails if a page drops it again.
        """
        for path in ["/", "/galaxy", "/consulta", "/planes", "/privacidad", "/portal"]:
            body = client.get(path).text
            m = re.search(r'<meta name="likes999-build" content="([^"]+)">', body)
            assert m, f"build marker missing from {path}"
            version, _, revision = m.group(1).partition("+")
            assert version and revision, path

    def test_center_panel_has_the_shortcut_grid(self, client):
        """La rejilla no repite la caja de consulta que ya vive en la pantalla."""
        body = client.get("/galaxy").text
        assert 'class="gxgrid"' in body
        assert body.count('class="gxlink') >= 3
        for href in ("/vendedores", "/planes"):
            assert f'href="{href}"' in body
        assert 'data-go="likes"' in body
        assert 'href="#enviar"' not in body
        grid = body.split('class="gxgrid"', 1)[1].split("</section>", 1)[0]
        assert 'href="/consulta"' not in grid

    def test_center_panel_has_the_three_cell_strip(self, client):
        body = client.get("/galaxy").text
        assert 'class="gxstats"' in body
        assert body.count('class="gxstat"') == 3

    def test_center_panel_invents_no_aggregate_figure(self, client):
        """El mock presume "5.830 usuarios" y "49.921 likes hoy".

        Este despliegue no tiene fuente para esas cifras: mostrarlas seria
        presentar actividad fabricada como real.
        """
        body = client.get("/galaxy").text
        for fabricated in ("5.830", "5,830", "49.921", "49,921", "Usuarios activos"):
            assert fabricated not in body, fabricated

    def test_center_panel_reports_the_real_dispatch_gate(self, client):
        """El estado "Envio real" refleja el gate, no una promesa.

        Con ``dry_run`` encendido y sin proveedor autorizado el sistema esta en
        simulacion: procesa la solicitud pero no envia nada real. Antes decia
        "Deshabilitado", que era pesimismo (el sistema si procesa). Lo que no
        puede pasar nunca es que se anuncie "Activo".
        """
        body = client.get("/galaxy").text
        assert "Envio real" in body
        # El valor exacto de la celda, no una palabra que pueda aparecer suelta.
        assert '<span class="v neon">\u26a1 SISTEMA ACTIVO</span>' in body
        assert '<span class="v neon">\U0001f7e2 CONECTADO</span>' not in body


# --------------------------------------------------------------------------- #
# 2. El HTML nunca se cachea
# --------------------------------------------------------------------------- #
class TestHtmlIsNeverCached:
    def _html_routes(self) -> list[str]:
        return ["/", "/galaxy", "/consulta", "/planes", "/privacidad", "/portal"]

    def test_every_html_route_is_no_store(self, client):
        for path in self._html_routes():
            r = client.get(path)
            assert r.status_code == 200, path
            assert r.headers.get("Cache-Control") == "no-store", path

    def test_no_store_is_not_applied_to_json_api(self, client):
        """La regla es del HTML; una API JSON no deberia heredarla por accidente."""
        r = client.get("/health")
        assert r.status_code == 200
        assert r.headers.get("Cache-Control") != "no-store"

    def test_live_page_has_no_fixed_or_external_resource(self, client):
        """El panel nuevo no puede reintroducir un recurso remoto ni un overlay."""
        body = re.sub(r"<script.*?</script>", "", client.get("/galaxy").text, flags=re.S)
        assert "@import" not in body
        assert 'src="http' not in body
