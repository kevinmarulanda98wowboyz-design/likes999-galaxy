"""M82 — las dos consolas deben dar la misma respuesta para el mismo UID.

La app tenia dos puertas publicas al mismo pipeline:

* ``POST /api/public/scan``    — la usa ``/galaxy``.
* ``POST /api/public/profile`` — la usa ``/consulta``.

La fuente de ejemplo respondia a **cualquier** UID con un ``nickname``
fabricado (``Muestra-XXXX``), pero el resolvedor de region — que decide si un
UID existe — solo conoce tres. Resultado: para un UID real, ``/galaxy``
mostraba un jugador de demostracion y ``/consulta`` respondia "Perfil no
encontrado". Dos verdades para el mismo dato es justo la confusion que este
proyecto existe para evitar, asi que aqui se fija que no vuelva.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.profile_source import OfflineSampleProfileSource


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def _not_found_profile(client, uid: str) -> bool:
    return client.post("/api/public/profile", json={"uid": uid}).json()["status"] == "no_encontrado"


def _not_found_scan(client, uid: str) -> bool:
    return client.post("/api/public/scan", json={"uid": uid}).json()["found"] is False


#: UIDs que ninguna fuente real conoce: la respuesta honesta es "no encontrado".
UNKNOWN_UIDS = ["123456789", "987654321", "555666777", "999999999"]
#: UIDs de demostracion: la unica lista que la fuente de ejemplo responde.
DEMO_UIDS = sorted(OfflineSampleProfileSource.DEMO_UIDS)


class TestBothConsolesAgree:
    @pytest.mark.parametrize("uid", UNKNOWN_UIDS)
    def test_unknown_uid_is_not_found_on_both_routes(self, client, uid):
        assert _not_found_profile(client, uid) is True, f"/profile invento datos para {uid}"
        assert _not_found_scan(client, uid) is True, f"/scan invento datos para {uid}"

    @pytest.mark.parametrize("uid", DEMO_UIDS)
    def test_demo_uid_is_found_on_both_routes(self, client, uid):
        assert _not_found_profile(client, uid) is False
        assert _not_found_scan(client, uid) is False

    @pytest.mark.parametrize("uid", UNKNOWN_UIDS + DEMO_UIDS)
    def test_the_two_routes_never_disagree(self, client, uid):
        assert _not_found_profile(client, uid) == _not_found_scan(client, uid), (
            f"las dos consolas discrepan sobre el UID {uid}"
        )


class TestNoFabricatedIdentity:
    @pytest.mark.parametrize("uid", UNKNOWN_UIDS)
    def test_scan_never_returns_a_muestra_nickname(self, client, uid):
        body = client.post("/api/public/scan", json={"uid": uid}).json()
        assert body["nickname"] is None, body["nickname"]
        assert "Muestra-" not in str(body)

    def test_demo_list_stays_in_step_with_the_region_resolver(self):
        """Añadir un UID de demo en un solo sitio parte la app en dos verdades."""
        from app.providers.profile import OfflineCatalogResolver

        assert set(OfflineSampleProfileSource.DEMO_UIDS) == set(
            OfflineCatalogResolver.DEFAULT_CATALOG
        )


class TestNoSourceIsNotAMissingPlayer:
    """Sin fuente conectada, "no encontrado" es una afirmacion que nadie probo.

    El backend ya los separa (``fuente_no_configurada`` vs ``no_encontrado``, ver
    test_m32). La consola los mezclaba: pintaba "Perfil no encontrado" para
    ambos, de modo que un UID real parecia inexistente cuando en realidad no
    habia ninguna fuente que pudiera leerlo. Aqui se fija que la vista diga
    "Fuente sin conectar" y no confunda las dos cosas.
    """

    def test_scan_reports_unconfigured_source_not_missing_uid(self, client):
        """Con una fuente real sin credenciales, el codigo es ``fuente_no_configurada``.

        La fuente por defecto en pruebas es la de ejemplo, que si conoce tres
        UIDs: aqui se instala a proposito una fuente real sin URL ni clave, que
        es el estado de produccion.
        """
        from app import galaxy as galaxy_module
        from app.galaxy import GalaxyService, ProfileCache
        from app.profile_source import HttpProfileSource

        from tests.test_m32_profile_api_core import _catalog

        galaxy_module.set_galaxy_service(
            GalaxyService(
                catalog=_catalog(),
                source=HttpProfileSource(base_url="", api_key=""),
                cache=ProfileCache(ttl_seconds=300),
            )
        )
        try:
            body = client.post("/api/public/scan", json={"uid": "123456789"}).json()
            assert body["error_code"] == "fuente_no_configurada"
            assert body["is_real_data"] is False
            assert body["found"] is False
        finally:
            galaxy_module.set_galaxy_service(None)

    def test_console_renders_the_unconfigured_source_state(self, client):
        script = client.get("/galaxy").text
        assert 'error_code==="fuente_no_configurada"' in script
        assert "Fuente sin conectar" in script

    def test_console_no_longer_reads_a_status_field_the_api_never_sends(self, client):
        """``ProfileScanOut`` no tiene ``status``: leerlo era codigo muerto."""
        from app.schemas import ProfileScanOut

        assert "status" not in ProfileScanOut.model_fields
        assert "resp.status" not in client.get("/galaxy").text
