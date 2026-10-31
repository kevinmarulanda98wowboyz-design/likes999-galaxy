"""M85 — cierre: slot de pie, boton honesto y banda antes/despues.

Tres cierres pequenos, cada uno sobre una promesa que la interfaz podia romper
en silencio:

1. **Slot ``footer``.** Faltaba el tercer espacio publicitario pedido
   (``top`` / ``mid`` / ``footer``). Se anade con el mismo contrato que los
   otros: en el flujo normal, sin red externa y etiquetado *Espacio
   disponible* mientras no haya un anunciante real.

2. **Boton "Consultar sin anuncio".** El rotulo prometia una consulta directa
   pero el manejador abria el video premiado: la misma accion que el boton de
   al lado. Ahora cada boton hace lo que dice.

3. **Banda antes/despues.** Solo se dibuja con los dos contadores medidos. Sin
   medicion dice por que no hay numero, en vez de un "+0" que afirmaria un
   cambio que nadie observo.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import banners
from app.config import settings
from app.main import app


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path):
    """Cooldown/queue en carpeta desechable, para que la suite sea idempotente."""
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def _post(client, uid, region="BR"):
    return client.post(
        "/galaxy/solicitud",
        data={"uid": uid, "region": region, "consent": "true"},
    )


def _strip_scripts(html: str) -> str:
    return re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL)


# =========================================================================== #
# 1. Slot de pie — el tercer espacio, con el mismo contrato
# =========================================================================== #
class TestFooterSlot:
    def test_the_three_requested_slots_exist(self):
        for key in ("top", "mid", "footer"):
            assert key in banners.SLOTS, key

    def test_the_footer_slot_is_labelled_as_available(self):
        html = banners.slot_html("footer")
        assert '<aside class="slot' in html
        assert "Espacio disponible" in html

    def test_the_footer_slot_claims_no_external_network(self):
        html = banners.slot_html("footer")
        for bad in ("http://", "https://", "<img", "<iframe", "@import"):
            assert bad not in html, bad

    def test_the_footer_slot_does_not_float_over_content(self):
        """Un slot del pie no puede fijarse sobre la pagina."""
        html = banners.slot_html("footer")
        assert "position:fixed" not in html
        assert "z-index" not in html

    def test_the_footer_slot_is_rendered_on_the_console(self, client):
        body = _strip_scripts(client.get("/galaxy").text)
        assert "Espacio para partners en el pie" in body

    def test_an_unknown_slot_still_renders_nothing(self):
        assert banners.slot_html("no_existe") == ""


# =========================================================================== #
# 2. El boton hace lo que dice
# =========================================================================== #
class TestDirectLookupButtonIsHonest:
    def test_the_console_defines_a_direct_lookup(self, client):
        body = client.get("/galaxy").text
        assert "function consultarDirecto(" in body

    def test_the_no_ad_button_does_not_open_the_ad(self, client):
        """El boton dice "sin anuncio": no puede llamar al video premiado."""
        body = client.get("/galaxy").text
        wiring = re.search(
            r'var bl=\$\("btn-likes"\),bm=\$\("btn-more"\);(.*?)Array\.prototype\.forEach\.call\(',
            body,
            flags=re.DOTALL,
        )
        assert wiring, "no se encontro el cableado de los botones"
        block = wiring.group(1)
        assert "bm.addEventListener" in block
        # El manejador del boton "sin anuncio" llama a la consulta directa.
        assert "consultarDirecto()" in block
        assert "ejecutarConsultaConAnuncio()" in block  # sigue existiendo para el otro

    def test_the_direct_lookup_does_not_open_the_ad_overlay(self, client):
        body = client.get("/galaxy").text
        fn = re.search(r"function consultarDirecto\(\)\{(.*?)\n \}", body, flags=re.DOTALL)
        assert fn, "no se encontro consultarDirecto"
        assert "openOv(\"ov-ad\")" not in fn.group(1)

    def test_both_buttons_still_exist_and_are_labelled(self, client):
        body = _strip_scripts(client.get("/galaxy").text)
        assert "Ver perfil con anuncio" in body
        assert "Consultar sin anuncio" in body


# =========================================================================== #
# 3. Banda antes/despues — solo con dos contadores medidos
# =========================================================================== #
class TestBeforeAfterBand:
    def test_without_a_measurement_the_band_says_so(self, client):
        """Sin contador medido no se dibuja un delta: se explica la ausencia."""
        r = _post(client, "850000001")
        assert r.status_code == 200, r.text
        assert "no disponible" in r.text
        assert "+0" not in r.text

    def test_the_band_appears_only_with_two_measured_counters(self, client):
        r = _post(client, "850000002")
        # En este modo no hay lectura antes/despues, asi que no hay banda de delta.
        assert 'class="rdelta na"' in r.text

    def test_a_measured_delta_renders_the_band(self, temp_db):
        from app import galaxy_web

        html = galaxy_web.submission_page(
            uid="850000003",
            region="BR",
            status="simulada",
            likes_before=100,
            likes_after=155,
            likes_added=55,
            created_at="2026-01-01T00:00:00",
            confirmed=False,
            requests_today=1,
            requests_limit=5,
        )
        assert 'class="rdelta"' in html
        assert ">100<" in html and ">155<" in html
        assert "+55" in html

    def test_a_negative_delta_is_shown_as_a_decrease(self, temp_db):
        from app import galaxy_web

        html = galaxy_web.submission_page(
            uid="850000004",
            region="BR",
            status="simulada",
            likes_before=200,
            likes_after=180,
            likes_added=None,
            created_at="2026-01-01T00:00:00",
            confirmed=False,
        )
        assert "rdbadge down" in html
        assert ">-20<" in html

    def test_a_zero_delta_is_not_dressed_up_as_a_gain(self, temp_db):
        from app import galaxy_web

        html = galaxy_web.submission_page(
            uid="850000005",
            region="BR",
            status="simulada",
            likes_before=100,
            likes_after=100,
            likes_added=None,
            created_at="2026-01-01T00:00:00",
            confirmed=False,
        )
        assert "rdbadge flat" in html
        assert ">0<" in html
        assert "+0" not in html

    def test_the_band_still_never_claims_a_confirmed_delivery(self, temp_db):
        from app import galaxy_web

        html = galaxy_web.submission_page(
            uid="850000006",
            region="BR",
            status="simulada",
            likes_before=100,
            likes_after=155,
            likes_added=55,
            created_at="2026-01-01T00:00:00",
            confirmed=False,
        )
        assert "SUCCESSFUL SEND!" not in html
        assert "Entrega confirmada" not in html


# =========================================================================== #
# 4. Invariantes del proyecto intactas
# =========================================================================== #
class TestIsolationUnchanged:
    def test_dry_run_remains_true(self):
        assert settings.dry_run is True

    def test_provider_remains_simulated(self):
        assert settings.active_provider == "simulated"

    def test_banners_module_still_imports_no_http_client(self):
        import inspect

        source = inspect.getsource(banners)
        for bad in ("import requests", "import httpx", "urllib.request"):
            assert bad not in source, bad
