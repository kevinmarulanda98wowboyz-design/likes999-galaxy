"""M83 — la consola movil de una sola pagina.

Estos tests fijan las decisiones que hacen que la maqueta nueva no traicione el
proyecto. No comprueban "que se ve bonito": comprueban que las tres pantallas
existen, que cambiar de pestana no recarga, que el anuncio premiado mide tiempo
real, y sobre todo que ninguna pantalla promete una entrega de likes que el
backend no puede hacer.

Lo que se protege aqui:

* **Una sola consola.** ``/galaxy`` y ``/consulta`` sirven el mismo documento, y
  el modulo duplicado ``galaxy_page.py`` ya no existe.
* **El despacho sigue apagado.** No hay ningun control que envie likes, y la
  pantalla lo dice.
* **El anuncio no es un adorno.** La barra de progreso avanza con el reloj (5
  pasos de un segundo) y solo al terminar se lanza la consulta.
* **El pago es una simulacion rotulada.** El modal no llama a ninguna pasarela.
* **Los espacios publicitarios no son superposiciones.** Siguen en el flujo
  normal, como exigia M72.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def client(temp_db, set_setting):
    from fastapi.testclient import TestClient

    from app.db import init_db
    from app.main import app

    set_setting("test_mode", True)
    init_db()
    with TestClient(app, client=("127.0.0.1", 12345)) as c:
        yield c


def _html_no_script(body: str) -> str:
    return re.sub(r"<script\b[^>]*>.*?</script>", "", body, flags=re.S)


# --------------------------------------------------------------------------- #
# 1. Una sola consola
# --------------------------------------------------------------------------- #
class TestSingleConsole:
    def test_galaxy_serves_the_mobile_shell(self, client):
        body = client.get("/galaxy").text
        assert 'class="tabbar"' in body
        assert 'class="drawer"' in body
        assert 'id="scr-inicio"' in body

    def test_consulta_serves_the_same_shell(self, client):
        a = client.get("/galaxy").text
        b = client.get("/consulta").text
        for marker in ('class="tabbar"', 'id="scr-inicio"', 'id="uidform"'):
            assert marker in a and marker in b

    def test_the_duplicate_module_is_gone(self):
        assert not (ROOT / "backend" / "app" / "galaxy_page.py").exists()


# --------------------------------------------------------------------------- #
# 2. Las tres pantallas y la navegacion sin recarga
# --------------------------------------------------------------------------- #
class TestScreens:
    def test_the_three_named_screens_exist(self, client):
        body = client.get("/galaxy").text
        for name in ("inicio", "perfiles", "planes"):
            assert f'id="scr-{name}"' in body, name

    def test_exactly_one_screen_starts_active(self, client):
        body = client.get("/galaxy").text
        assert body.count('class="screen active"') == 1
        m = re.search(r'<section class="screen active" id="(scr-[a-z]+)"', body)
        assert m and m.group(1) == "scr-inicio", m

    def test_tabs_switch_sections_without_a_navigation(self, client):
        """Cambiar de pestana no puede recargar: es la base de la sensacion app."""
        body = client.get("/galaxy").text
        # Un boton por pestana, no un enlace que navegue. M92 sumo el feed, pero
        # el feed *es* el inicio: la barra baja a los cinco accesos de uso diario.
        tabs = re.findall(r'<button type="button" data-go="([a-z]+)"', body)
        assert set(tabs) == {
            "inicio",
            "perfiles",
            "likes",
            "historial",
            "planes",
        }
        # El script alterna .active; no hay location.href ni window.location.
        script = body.split('<script nonce="', 1)[1]
        assert "classList.toggle(\"active\"" in script
        assert "location.href" not in script
        assert "window.location" not in script

    def test_bottom_bar_is_pinned_but_slots_are_not(self, client):
        """La barra inferior es fija; los espacios publicitarios, no."""
        body = _html_no_script(client.get("/galaxy").text)
        # La barra se ancla abajo.
        css = body.split(".tabbar{", 1)[1].split("}", 1)[0]
        assert "position:fixed" in css
        assert "bottom:0" in css
        # El bloque .slot sigue sin escaparse del flujo (invariante de M72).
        slot = body.split(".slot{", 1)[1].split("}", 1)[0]
        assert "position:fixed" not in slot
        assert "position:sticky" not in slot


# --------------------------------------------------------------------------- #
# 3. El anuncio premiado
# --------------------------------------------------------------------------- #
class TestRewardedAd:
    def test_the_modal_exists_and_is_labelled(self, client):
        body = client.get("/galaxy").text
        assert 'id="ov-ad"' in body
        assert "Anuncio premiado" in body
        # Etiquetado: nunca se confunde con parte del producto.
        assert "Anuncio de ejemplo" in body

    def test_progress_is_driven_by_a_real_clock(self, client):
        body = client.get("/galaxy").text
        script = body.split('<script nonce="', 1)[1]
        assert "setInterval" in script
        assert "adLeft=5" in script
        # La barra avanza de verdad: se calcula el porcentaje, no se salta al 100.
        assert "ad-bar" in script
        assert "style.width=pct" in script or "style.width" in script

    def test_the_query_runs_only_after_the_ad_finishes(self, client):
        body = client.get("/galaxy").text
        script = body.split('<script nonce="', 1)[1]
        # fetchProfile se llama dentro del bloque de fin de anuncio, tras
        # detener el temporizador, no al abrir el modal.
        assert "if(adLeft<=0)" in script
        block = script.split("if(adLeft<=0)")[1][:400]
        assert "fetchProfile(" in block

    def test_cancelling_runs_nothing(self, client):
        body = client.get("/galaxy").text
        script = body.split('<script nonce="', 1)[1]
        cancel = script.split('$("ad-cancel")', 1)[1][:300]
        assert "stopAd()" in cancel
        assert "fetchProfile(" not in cancel

    def test_the_ad_does_not_promise_likes(self, client):
        """El anuncio desbloquea la consulta; no promete ninguna entrega."""
        body = client.get("/galaxy").text
        assert "despacho de likes sigue deshabilitado" in body


# --------------------------------------------------------------------------- #
# 4. La pasarela es una simulacion
# --------------------------------------------------------------------------- #
class TestCheckoutIsSimulated:
    def test_the_modal_is_labelled_as_a_simulation(self, client):
        body = client.get("/galaxy").text
        assert 'id="ov-pay"' in body
        assert "Pasarela simulada" in body
        assert "no llama a ninguna pasarela" in body

    def test_the_plans_come_from_the_single_source(self, client):
        from app.plans import PLANS

        body = client.get("/galaxy").text
        for plan in PLANS:
            assert f'data-plan="{plan.code}"' in body
            assert f'${plan.price_usd}' in body

    def test_the_button_never_calls_a_real_gateway(self, client):
        body = client.get("/galaxy").text
        script = body.split('<script nonce="', 1)[1]
        # Ningun envio de formulario ni fetch a una URL de cobro.
        assert "paypal" not in script.lower()
        assert "checkout" not in script.lower()

    def test_checkout_stays_disabled(self):
        from app.plans import checkout_enabled

        assert checkout_enabled() is False


# --------------------------------------------------------------------------- #
# 5. El despacho real sigue apagado
# --------------------------------------------------------------------------- #
class TestDispatchStaysOff:
    def test_no_like_dispatch_control_on_the_page(self, client):
        page = client.get("/galaxy").text.lower()
        assert ">enviar<" not in page
        assert "enviar likes" not in page

    def test_the_page_states_the_real_gate(self, client):
        body = client.get("/galaxy").text
        assert "Envio real" in body
        assert "Deshabilitado" in body
        assert "proveedor autorizado" in body.lower()

    def test_dry_run_and_simulated_provider_are_still_on(self):
        from app.config import settings

        assert settings.dry_run is True
        assert settings.active_provider == "simulated"


# --------------------------------------------------------------------------- #
# 6. Honestidad de los estados
# --------------------------------------------------------------------------- #
class TestHonestStates:
    @pytest.mark.parametrize(
        "text",
        [
            "Consultado:",
            "Fuente:",
            "Datos insuficientes",
            "Reintentar",
            "setMsgRetry",
            "Region no coincidente",
            "region_mismatch",
            "Credito",
            "oculta su rango",
            "typeof brShow",
            "Sin confirmacion",
        ],
    )
    def test_the_page_keeps_the_honest_marks(self, client, text):
        assert text in client.get("/galaxy").text, text

    def test_the_demo_source_is_declared_on_the_page(self, client):
        body = client.get("/galaxy").text
        assert 'data-real="0"' in body
        low = body.lower()
        assert "demostracion" in low and "de ejemplo" in low

    def test_a_hidden_rank_is_shown_as_hidden_not_blank(self, client):
        """Un rango oculto es un dato, no una celda vacia.

        La fuente devuelve ``oculto`` para un rango que el jugador esconde. La
        celda debe escribir "oculto" en vez de quedarse en blanco, y sin el
        realce dorado que sugiere un valor publico.
        """
        script = client.get("/galaxy").text.split('<script nonce="', 1)[1]
        body = script.split("function card(", 1)[1].split("\n }", 1)[0]
        assert 'if(value==="oculto")' in body
        assert "t.appendChild(v);" in body
        assert "return t;" in body
        # El valor se pinta siempre: no hay un retorno que deje la celda vacia.
        assert 'if(value==="oculto") return t;' not in body


# --------------------------------------------------------------------------- #
# 5. Feed verificado, cinta de registro y menu avanzado (M96)
# --------------------------------------------------------------------------- #
class TestVerifiedFeedAndMenu:
    def test_the_home_screen_holds_the_community_feed(self, client):
        body = client.get("/galaxy").text
        assert 'id="feed-home"' in body
        # El feed ya no es una seccion aparte: vive dentro de Inicio.
        assert 'id="scr-feed"' not in body

    def test_verified_authors_get_a_blue_seal(self, client):
        from app.db import SessionLocal
        from app.seed import ensure_official_account, ensure_welcome_post

        with SessionLocal() as s:
            official = ensure_official_account(s)
            ensure_welcome_post(s, official)
        body = client.get("/galaxy").text
        assert "gx-seal" in body

    def test_the_registration_ribbon_is_shown_without_a_session(self, client):
        body = client.get("/galaxy").text
        assert 'class="regbar"' in body
        assert "Registrate" in body

    def test_the_hamburger_offers_the_advanced_account_menu(self, client):
        body = client.get("/galaxy").text
        for label in (
            "Sesiones y dispositivos",
            "Avatar y portada",
            "Preferencias del perfil",
            "Centro de privacidad y actividad",
        ):
            assert label in body, label
