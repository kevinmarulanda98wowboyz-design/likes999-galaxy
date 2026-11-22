"""M86 — la demo no llega a produccion, y la interfaz no la disfraza.

Dos defectos concretos que el despliegue en vivo dejaba abiertos:

1. **La fuente de ejemplo era el defecto del codigo** (``offline-sample``) y el
   Blueprint no la fijaba. En produccion, por tanto, la web respondia datos
   fabricados para tres UIDs de prueba. Aqui se fija que ``render.yaml`` pide la
   fuente real, de modo que el despliegue nunca sirve una demo por omision.
2. **Una fuente real sin credenciales se anunciaba como "En linea".** Al pedir
   ``remote-http`` sin ``LIKES999_PROFILE_API_BASE_URL``/``KEY``, la fuente es
   real por diseno pero no puede responder nada: solo ``fuente_no_configurada``.
   El indicador debe distinguir *real y conectada* de *real pero sin conectar*;
   decir "En linea" ahi seria anunciar un servicio que no existe.

Tambien se fija que los accesos rapidos del inicio tengan destino. Los que
cambian de pantalla usan ``data-go``; los que abren una seccion real usan su
ruta canonica. No quedan fragmentos ``#`` que dupliquen vistas.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.main import app
from app.profile_source import OfflineSampleProfileSource, ProfileSource

ROOT = Path(__file__).resolve().parents[2]
BLUEPRINT = ROOT / "render.yaml"


def _env_map() -> dict[str, dict]:
    doc = yaml.safe_load(BLUEPRINT.read_text(encoding="utf-8"))
    return {e["key"]: e for e in doc["services"][0]["envVars"]}


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def console_script(client) -> str:
    """The inline console script, which is where the SPA router lives."""
    return client.get("/galaxy").text.split('<script nonce="', 1)[1]


# --------------------------------------------------------------------------- #
# 1. El Blueprint no sirve la demo
# --------------------------------------------------------------------------- #
class TestBlueprintDoesNotShipTheDemo:
    def test_la_fuente_de_perfil_esta_declarada(self):
        """Sin declararla, el defecto del codigo (la demo) es lo que se despliega."""
        assert "LIKES999_PROFILE_SOURCE" in _env_map()

    def test_la_fuente_no_es_la_de_ejemplo(self):
        value = _env_map()["LIKES999_PROFILE_SOURCE"]["value"]
        assert value == "remote-http", value
        assert "sample" not in value

    def test_el_resolvedor_tampoco_es_el_catalogo_de_prueba(self):
        assert _env_map()["LIKES999_PROFILE_RESOLVER"]["value"] == "remote-http"

    def test_ninguna_credencial_de_proveedor_se_guarda_en_el_repo(self):
        """Las credenciales se declaran en el Dashboard, no como valor en el repo.

        Declarar la *clave* en el Blueprint con ``sync: false`` es correcto (es el
        mismo patron que ``LIKES999_PAYPAL_BASE_URL``): el operador la rellena en
        el Dashboard y el repositorio nunca guarda el valor. Lo que no puede
        pasar es que viaje un valor, ni que se cuele una credencial sin declarar
        que se pide. Se comprueba la invariante real, no la ausencia de la clave.
        """
        env = _env_map()
        for key in (
            "LIKES999_PROFILE_API_KEY",
            "LIKES999_PROFILE_API_BASE_URL",
        ):
            if key in env:
                assert env[key].get("sync") is False, key
                assert "value" not in env[key], key

    def test_no_hay_valor_de_credencial_de_proveedor_en_el_blueprint(self):
        """La invariante fuerte: ningun valor de credencial, declarada o no."""
        raw = BLUEPRINT.read_text(encoding="utf-8")
        assert not re.search(
            r"key:\s*LIKES999_PROFILE_API_(?:KEY|BASE_URL)\s*\n\s*value:", raw
        )


# --------------------------------------------------------------------------- #
# 2. La fuente real sin credenciales no se anuncia como viva
# --------------------------------------------------------------------------- #
class TestUnconfiguredRealSourceIsHonest:
    def test_la_fuente_real_sin_credenciales_no_esta_configurada(self):
        from app.profile_source import HttpProfileSource

        assert HttpProfileSource(base_url="", api_key="").configured is False
        assert HttpProfileSource(base_url="https://x.invalid", api_key="k").configured is True

    def test_la_fuente_de_ejemplo_esta_configurada(self):
        """La demo responde siempre: su problema es que miente, no que calle."""
        assert OfflineSampleProfileSource().configured is True

    def test_la_base_declara_configured_por_defecto(self):
        """Una fuente que no dice lo contrario se considera lista."""

        class _Always(ProfileSource):
            def fetch(self, uid, region=""):  # pragma: no cover - never called
                raise NotImplementedError

        assert _Always().configured is True

    def test_el_contexto_de_la_consola_expone_si_la_fuente_esta_lista(
        self, client
    ):
        from app import galaxy as galaxy_module
        from app.galaxy import GalaxyService
        from app.profile_source import HttpProfileSource

        service = GalaxyService(source=HttpProfileSource(base_url="", api_key=""))
        galaxy_module.set_galaxy_service(service)
        try:
            body = client.get("/galaxy").text
        finally:
            galaxy_module.set_galaxy_service(None)

        assert 'data-real="1"' in body, "una fuente real no es una demo"
        assert 'data-source-ready="0"' in body
        assert "Sin conectar" in body
        assert "En linea" not in body

    def test_la_demo_sigue_diciendo_que_es_una_demo(self, client):
        body = client.get("/galaxy").text
        assert 'data-real="0"' in body
        assert 'data-source-ready="1"' in body
        # Con dry_run encendido la consola declara el sistema activo (procesa
        # sin enviar nada real) en vez de "Sin proveedor". Sigue siendo honesta:
        # no afirma ni una fuente real ni un envio real.
        assert "SISTEMA ACTIVO" in body
        assert "Sin proveedor" not in body


# --------------------------------------------------------------------------- #
# 3. Los accesos rapidos del inicio tienen destino
# --------------------------------------------------------------------------- #
class TestQuickAccessHasATarget:
    def test_los_accesos_internos_usan_data_go(self, console_script):
        assert 'querySelectorAll("[data-go]")' in console_script
        assert '"likes"' in console_script
        assert "hashchange" not in console_script
        assert "location.hash" not in console_script

    def test_los_accesos_rapidos_siguen_siendo_sin_recarga(self, console_script):
        assert "location.href" not in console_script
        assert "window.location" not in console_script


# --------------------------------------------------------------------------- #
# 4. Una sola hoja por pagina, y los limites salen de plans.py
# --------------------------------------------------------------------------- #
PUBLIC_PAGES = ["/", "/galaxy", "/consulta", "/planes", "/portal"]


class TestOneStylesheetPerPage:
    """``PREMIUM_STYLE`` y ``CONSOLE_CSS`` comparten 46 clases.

    Mientras ninguna pagina cargue las dos, la colision es latente y no activa.
    Estas pruebas fijan esa condicion: si un cambio futuro mete ambas hojas en
    el mismo documento, la ultima en cargarse reescribiria a la otra en
    silencio y el fallo solo apareceria en el navegador.
    """

    @pytest.mark.parametrize("path", PUBLIC_PAGES)
    def test_cada_pagina_carga_una_sola_hoja(self, client, path):
        body = client.get(path).text
        assert body.count("<style") == 1, f"{path} carga mas de una hoja de estilo"

    def test_la_consola_lleva_su_propia_hoja(self, client):
        """La consola usa ``CONSOLE_CSS``; ``PREMIUM_STYLE`` es de las otras vistas."""
        body = client.get("/galaxy").text
        assert ".appbar" in body, "la consola no lleva su propia hoja"


class TestDailyLimitsComeFromPlans:
    def test_la_ui_no_inventa_un_limite_diario(self, client):
        """No existe un "3 al dia": los topes son 1500/3500/6000, de plans.py."""
        from app.plans import PLANS

        body = client.get("/planes").text
        for plan in PLANS:
            shown = f"{plan.likes_per_day:,}".replace(",", ".")
            assert shown in body, plan.code
        assert "3 al dia" not in body
        assert "3 por dia" not in body

    def test_los_planes_declarados_son_los_tres_comerciales(self):
        from app.plans import PLANS

        assert [p.code for p in PLANS] == ["starter", "pro", "elite"]
        assert [p.likes_per_day for p in PLANS] == [1500, 3500, 6000]


# --------------------------------------------------------------------------- #
# 4. La navegacion no deja botones muertos ni pierde el "atras"
# --------------------------------------------------------------------------- #
class TestConsoleNavigationIsWired:
    """La barra baja y los accesos internos mueven la misma consola.

    Antes el listener se enlazaba solo a ``#tabbar button``, asi que cualquier
    otro control con ``data-go`` (p. ej. "Mis likes") quedaba inerte: se veia
    como un boton pero no hacia nada. Y el cambio de pantalla no tocaba la URL,
    de modo que el "atras" del navegador no volvia a la pestana anterior.
    """

    def test_todos_los_controles_data_go_reciben_listener(self, client):
        script = client.get("/galaxy").text.split('<script nonce="', 1)[1]
        assert 'querySelectorAll("[data-go]")' in script
        assert 'b.addEventListener("click"' in script
        # La barra ya no tiene botones: sus cuatro destinos son enlaces reales.
        assert 'document.querySelectorAll("#tabbar button")' not in script

    def test_cambiar_de_pantalla_no_escribe_fragmentos(self, client):
        """La consola alterna pantallas, pero no crea copias con ``#``."""
        script = client.get("/galaxy").text.split('<script nonce="', 1)[1]
        assert "location.hash" not in script
        assert "history.replaceState" not in script
        assert "HASH_SCREEN" not in script

    def test_los_accesos_internos_usan_data_go(self, client):
        """El formulario de Likes se abre sin recargar y sin fragmento."""
        body = client.get("/galaxy").text
        assert 'data-go="likes"' in body
        assert 'href="#enviar"' not in body
        assert 'href="/#perfiles"' not in body

    def test_la_navegacion_sigue_sin_recargar_la_pagina(self, client):
        script = client.get("/galaxy").text.split('<script nonce="', 1)[1]
        assert "location.href" not in script
        assert "window.location" not in script


# --------------------------------------------------------------------------- #
# 5. Las dos barras no pueden contradecirse
# --------------------------------------------------------------------------- #
class TestNavigationBarsAgree:
    """Cabecera y barra inferior listan los mismos destinos primarios.

    En escritorio se ven las dos a la vez. Antes la cabecera ponia "Planes" y
    "Herramientas" donde la barra ponia "Historial" y "Planes": tocar la cuarta
    posicion llevaba a un sitio en una barra y a otro en la otra. Ese es el
    "salto a una pagina que no era" que reportaba el uso real.
    """

    PRIMARIOS = ["/", "/explorar", "/publicar", "/monedas", "/perfiles"]

    def _bars(self, client, path="/planes"):
        import re

        body = client.get(path).text
        menu = re.search(r'<nav class="menu"[^>]*>(.*?)</nav>', body, re.S)
        dock = re.search(r'<nav class="tabdock"[^>]*>(.*?)</nav>', body, re.S)
        assert menu and dock, "faltan la cabecera o la barra inferior"
        hdr = re.findall(r'href="([^"]+)"', menu.group(1))
        low = re.findall(r'href="([^"]+)"', dock.group(1))
        return hdr, low

    def test_los_cuatro_destinos_primarios_coinciden_y_en_el_mismo_orden(self, client):
        hdr, low = self._bars(client)
        assert low == self.PRIMARIOS
        assert hdr[:5] == self.PRIMARIOS

    def test_la_barra_no_marca_una_pestana_que_no_corresponde(self, client):
        """Una ruta sin destino propio no debe resaltar "Inicio" en falso."""
        import re

        for path in ("/privacidad", "/terminos", "/cuenta/ajustes"):
            body = client.get(path).text
            dock = re.search(r'<nav class="tabdock"[^>]*>(.*?)</nav>', body, re.S)
            activos = re.findall(r'href="([^"]+)" aria-current="page"', dock.group(1))
            assert activos == [], f"{path} resalta {activos} sin corresponderle"
        body = client.get("/buscar").text
        dock = re.search(r'<nav class="tabdock"[^>]*>(.*?)</nav>', body, re.S)
        assert re.search(r'href="/explorar" aria-current="page"', dock.group(1))

    def test_el_perfil_publico_se_marca_como_perfiles_en_ambas_barras(self, client):
        import re

        body = client.get("/u/1").text
        dock = re.search(r'<nav class="tabdock"[^>]*>(.*?)</nav>', body, re.S)
        assert re.search(r'href="/perfiles" aria-current="page"', dock.group(1))
        assert re.search(r'<a class="on" href="/perfiles"', body)

    def test_comunidad_se_marca_en_la_cabecera_del_feed(self, client):
        body = client.get("/comunidad").text
        assert '<a class="on" href="/comunidad"' in body
