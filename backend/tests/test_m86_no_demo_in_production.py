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

Tambien se fija que los accesos rapidos del inicio (``#enviar``, ``#perfiles``,
``#planes``) tengan destino: sin un enrutador que lea el fragmento de la URL, el
toque no abria ninguna pantalla.
"""

from __future__ import annotations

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
        """Las credenciales se declaran en el Dashboard, no como valor en el repo."""
        keys = set(_env_map())
        assert "LIKES999_PROFILE_API_KEY" not in keys
        assert "LIKES999_PROFILE_API_BASE_URL" not in keys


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
        assert "Sin proveedor" in body


# --------------------------------------------------------------------------- #
# 3. Los accesos rapidos del inicio tienen destino
# --------------------------------------------------------------------------- #
class TestQuickAccessHasATarget:
    def test_el_script_mapea_los_anclajes_del_inicio(self, console_script):
        assert "hashchange" in console_script
        for anchor in ("enviar", "perfiles", "planes"):
            assert anchor in console_script, anchor

    def test_los_accesos_rapidos_siguen_siendo_anclas_sin_recarga(self, console_script):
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
