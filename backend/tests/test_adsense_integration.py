"""Integración de Google AdSense en las cinco superficies públicas.

Reglas que estas pruebas fijan:

* el cargador oficial aparece **una sola vez** y solo en ``/galaxy``,
  ``/galaxy/solicitud``, ``/consulta``, ``/comunidad`` y ``/directorio``;
* la CSP se ensancha **solo** en esas rutas, y en ninguna otra;
* ``/ads.txt`` declara el mismo publisher que el cargador;
* cada espacio manual está apagado por defecto y se enciende por separado;
* un id de slot mal formado se ignora en vez de pintar un marco vacío.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import adsense
from app.config import settings
from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clean_adsense_env(monkeypatch):
    for env_name in adsense.NAMED_SLOTS.values():
        monkeypatch.delenv(env_name, raising=False)
    object.__setattr__(settings, "ads_enabled", False)
    yield


PAGES = ["/galaxy", "/consulta", "/comunidad", "/directorio"]
OTHER_PAGES = ["/privacidad", "/planes", "/portal"]


def _nonce_of(response) -> str:
    csp = response.headers.get("content-security-policy", "")
    match = re.search(r"'nonce-([A-Za-z0-9_-]+)'", csp)
    assert match, csp
    return match.group(1)


class TestLoader:
    @pytest.mark.parametrize("path", PAGES)
    def test_each_public_page_carries_the_loader_once(self, client, path):
        response = client.get(path)
        assert response.status_code == 200
        html = response.text
        assert html.count("adsbygoogle.js") == 1
        assert adsense.ADSENSE_CLIENT in html
        nonce = _nonce_of(response)
        assert f'nonce="{nonce}"' in html

    def test_the_result_page_carries_the_loader_once(self, client):
        response = client.post("/galaxy/solicitud", data={})
        assert "adsbygoogle.js" in response.text
        assert response.text.count("adsbygoogle.js") == 1

    @pytest.mark.parametrize("path", OTHER_PAGES)
    def test_other_surfaces_stay_without_the_loader(self, client, path):
        response = client.get(path)
        assert "adsbygoogle.js" not in response.text

    def test_the_react_shell_carries_no_manual_units(self, client):
        # La SPA ya traia el cargador de verificacion en su ``index.html``
        # (0114466). Lo que esta fase no hace es ponerle unidades: si el shell
        # se sirve construido, el cargador aparece una vez y ningun ``ins``.
        for path in ("/", "/v2"):
            html = client.get(path).text
            assert html.count("adsbygoogle.js") <= 1
            assert "data-ad-slot=" not in html

    def test_the_loader_and_the_meta_share_the_publisher(self, client):
        html = client.get("/galaxy").text
        assert (
            '<meta name="google-adsense-account" content="ca-pub-4628365603985976">'
            in html
        )


class TestCsp:
    def test_the_five_pages_allow_the_adsense_hosts(self, client):
        for path in PAGES:
            csp = client.get(path).headers["content-security-policy"]
            assert "pagead2.googlesyndication.com" in csp
            assert "googleads.g.doubleclick.net" in csp
            assert "frame-src" in csp

    def test_a_page_without_ads_keeps_the_narrow_policy(self, client):
        # ``/`` sirve la SPA, que ya traia el cargador de verificacion desde
        # 0114466; la politica estrecha se comprueba en una pagina sin anuncio.
        csp = client.get("/privacidad").headers["content-security-policy"]
        assert "googlesyndication" not in csp
        assert "doubleclick" not in csp
        assert "frame-src" not in csp

    def test_google_is_only_an_ad_frame_source(self, client):
        # ``www.google.com`` sirve frames publicitarios, no scripts: no debe
        # entrar en ``script-src`` ni abrir hosts que AdSense no usa.
        csp = client.get("/galaxy").headers["content-security-policy"]
        script_src = csp.split("script-src", 1)[1].split(";", 1)[0]
        assert "www.google.com" not in script_src
        assert "www.gstatic.com" not in csp
        assert "www.google.com" in csp.split("frame-src", 1)[1].split(";", 1)[0]

    def test_the_policy_is_per_response_not_global(self, client):
        wide = client.get("/galaxy").headers["content-security-policy"]
        narrow = client.get("/privacidad").headers["content-security-policy"]
        assert wide != narrow


class TestAdsTxt:
    def test_ads_txt_authorises_the_publisher(self, client):
        response = client.get("/ads.txt")
        assert response.status_code == 200
        assert response.text.strip() == (
            "google.com, pub-4628365603985976, DIRECT, f08c47fec0942fa0"
        )
        assert response.headers["content-type"].startswith("text/plain")

    def test_ads_txt_is_not_a_404(self, client):
        assert client.get("/ads.txt").status_code != 404

    def test_ads_txt_is_derived_from_the_loader_publisher(self, client):
        # Una sola fuente del publisher: cambiar ``ADSENSE_CLIENT`` mueve el
        # cargador, la meta y ``/ads.txt`` a la vez.
        assert client.get("/ads.txt").text.strip() == adsense.ads_txt_line()
        assert adsense.ADSENSE_CLIENT.removeprefix("ca-") in adsense.ads_txt_line()


class TestSlots:
    def test_all_slots_are_off_by_default(self, client):
        for path in PAGES:
            html = client.get(path).text
            assert "adsbygoogle=window.adsbygoogle" not in html
            assert 'data-ad-slot=' not in html

    def test_enabling_one_slot_does_not_enable_the_others(self, client, monkeypatch):
        monkeypatch.setenv("LIKES999_ADSENSE_SLOT_GALAXY_TOP", "1234567890")
        galaxy = client.get("/galaxy").text
        consulta = client.get("/consulta").text
        comunidad = client.get("/comunidad").text
        assert 'data-ad-slot="1234567890"' in galaxy
        assert 'data-ad-slot="1234567890"' not in consulta
        assert 'data-ad-slot="1234567890"' not in comunidad

    def test_each_placement_lands_on_its_own_page(self, client, monkeypatch):
        monkeypatch.setenv("LIKES999_ADSENSE_SLOT_CONSULTA_FOOTER", "2234567890")
        monkeypatch.setenv("LIKES999_ADSENSE_SLOT_COMUNIDAD_FOOTER", "3234567890")
        monkeypatch.setenv("LIKES999_ADSENSE_SLOT_DIRECTORIO_FOOTER", "4234567890")
        consulta = client.get("/consulta").text
        comunidad = client.get("/comunidad").text
        directorio = client.get("/directorio").text
        assert 'data-ad-slot="2234567890"' in consulta
        assert 'data-ad-slot="3234567890"' in comunidad
        assert 'data-ad-slot="4234567890"' in directorio
        assert 'data-ad-slot="2234567890"' not in comunidad
        assert 'data-ad-slot="4234567890"' not in consulta

    def test_a_malformed_slot_id_is_ignored(self, client, monkeypatch):
        for bad in ("abc", "12", "<script>", "123456789012345678901234567890"):
            monkeypatch.setenv("LIKES999_ADSENSE_SLOT_GALAXY_TOP", bad)
            html = client.get("/galaxy").text
            assert 'data-ad-slot=' not in html

    def test_the_unit_is_labelled_and_in_flow(self, client, monkeypatch):
        monkeypatch.setenv("LIKES999_ADSENSE_SLOT_GALAXY_TOP", "1234567890")
        html = client.get("/galaxy").text
        unit = html[html.index('class="adslot adsense-slot"') :]
        unit = unit[: unit.index("</aside>")]
        assert "Publicidad" in unit
        assert "position:fixed" not in unit
        assert "position:sticky" not in unit
        assert "z-index" not in unit


class TestHelpers:
    def test_allowed_paths_are_exact(self):
        assert adsense.allowed_path("/galaxy")
        assert adsense.allowed_path("/galaxy/")
        assert adsense.allowed_path("/consulta")
        assert not adsense.allowed_path("/galaxy/algo")
        assert not adsense.allowed_path("/")

    def test_the_publisher_is_public_not_a_secret(self):
        assert adsense.ADSENSE_CLIENT.startswith("ca-pub-")
        assert "?" in adsense.ADSENSE_SCRIPT_URL
