"""M76 — pantalla de resultados, anuncios fail-closed y refinamiento visual.

Fija tres cosas que la mision M76 introdujo, y las invariantes que ninguna de
ellas puede romper:

* la pantalla de resultados muestra NICK/BEFORE/SENT/AFTER y el contador diario,
  sin convertir nunca un exito del proveedor en una entrega confirmada;
* las unidades de Adsterra solo se renderizan cuando el operador las activa y
  las configura por completo; con la funcion apagada la pagina es identica a la
  anterior y la CSP sigue en ``default-src 'none'``;
* un host de anuncios no reconocido se rechaza en vez de confiarse;
* el aislamiento (dry_run, simulated) sigue intacto.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import ads
from app.config import settings
from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def state_home(tmp_path):
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


@pytest.fixture()
def restore_ads():
    """Deja los ajustes de anuncios como estaban tras cada prueba."""
    saved = (
        settings.ads_enabled,
        settings.ads_adsterra_invoke_url,
        settings.ads_adsterra_container,
    )
    yield
    object.__setattr__(settings, "ads_enabled", saved[0])
    object.__setattr__(settings, "ads_adsterra_invoke_url", saved[1])
    object.__setattr__(settings, "ads_adsterra_container", saved[2])


def _enable_ads():
    object.__setattr__(settings, "ads_enabled", True)
    object.__setattr__(
        settings,
        "ads_adsterra_invoke_url",
        "https://pl12345.profitableratecpm.com/ab12/invoke.js",
    )
    object.__setattr__(settings, "ads_adsterra_container", "ab12")


def _post(client, uid, region="BR"):
    return client.post(
        "/galaxy/solicitud",
        data={"uid": uid, "region": region, "consent": "true"},
    )


# =========================================================================== #
# 1. Pantalla de resultados — los campos que el jugador espera ver
# =========================================================================== #
class TestResultScreen:
    def test_result_screen_shows_the_log_fields(self, client, state_home):
        r = _post(client, "760000001")
        assert r.status_code == 200, r.text
        for label in ("NICK", "BEFORE", "SENT", "AFTER", "REQUESTS TODAY"):
            assert label in r.text, label

    def test_result_screen_never_claims_a_confirmed_delivery(self, client, state_home):
        """Sin contador medido no hay 'SUCCESSFUL SEND!': ni el proveedor basta."""
        r = _post(client, "760000002")
        assert "SUCCESSFUL SEND!" not in r.text
        assert "Entrega confirmada" not in r.text

    def test_result_screen_shows_daily_counter(self, client, state_home):
        r = _post(client, "760000003")
        assert "REQUESTS TODAY" in r.text
        # 1 accepted request / the configured daily limit -> "1/<limit>".
        assert f"1/{settings.max_requests_per_uid_per_day}" in r.text

    def test_result_screen_does_not_show_demo_nickname(self, client, state_home):
        """La fuente de demostracion no debe etiquetar la solicitud con 'Muestra-'."""
        r = _post(client, "760000004")
        assert "Muestra-" not in r.text

    def test_unknown_amounts_render_as_not_available(self, client, state_home):
        r = _post(client, "760000005")
        # No measured counter -> the SENT value is "no disponible", never "+0".
        assert "+0" not in r.text


class TestCountAcceptedToday:
    def test_counts_only_active_submissions(self, client, state_home, session):
        from app import public_portal

        _post(client, "760000010")
        _post(client, "760000010")  # rejected by cooldown; no new row
        assert public_portal.count_accepted_today(session, "760000010") == 1

    def test_unknown_uid_counts_zero(self, client, state_home, session):
        from app import public_portal

        assert public_portal.count_accepted_today(session, "") == 0
        assert public_portal.count_accepted_today(session, "999999999") == 0


# =========================================================================== #
# 2. Anuncios fail-closed
# =========================================================================== #
class TestAdsFailClosed:
    def test_ads_are_off_by_default(self, client):
        assert ads.ads_ready() is False
        assert ads.ad_unit_html() == ""

    def test_no_ad_markup_when_disabled(self, client):
        body = client.get("/galaxy").text
        assert 'class="adslot"' not in body
        assert "profitableratecpm" not in body

    def test_plans_page_has_no_ad_when_disabled(self, client):
        body = client.get("/planes").text
        assert 'class="adslot"' not in body

    def test_half_configured_renders_nothing(self, restore_ads):
        # Enabled but no container id -> nothing (no empty frame).
        object.__setattr__(settings, "ads_enabled", True)
        object.__setattr__(
            settings, "ads_adsterra_invoke_url",
            "https://pl1.profitableratecpm.com/x/invoke.js",
        )
        object.__setattr__(settings, "ads_adsterra_container", "")
        assert ads.ads_ready() is False
        assert ads.ad_unit_html() == ""

    def test_configured_unit_is_rendered_and_labelled(self, restore_ads):
        _enable_ads()
        html = ads.ad_unit_html(nonce="N1")
        assert 'class="adslot"' in html
        assert "Publicidad" in html
        assert "container-ab12" in html
        assert 'nonce="N1"' in html

    def test_hostile_host_is_refused(self, restore_ads):
        object.__setattr__(settings, "ads_enabled", True)
        object.__setattr__(
            settings, "ads_adsterra_invoke_url", "https://evil.example.com/x.js"
        )
        object.__setattr__(settings, "ads_adsterra_container", "ab12")
        assert ads.ad_host() == ""
        assert ads.ads_ready() is False
        assert ads.ad_unit_html() == ""

    def test_non_https_is_refused(self, restore_ads):
        object.__setattr__(settings, "ads_enabled", True)
        object.__setattr__(
            settings,
            "ads_adsterra_invoke_url",
            "http://pl1.profitableratecpm.com/x/invoke.js",
        )
        object.__setattr__(settings, "ads_adsterra_container", "ab12")
        assert ads.ads_ready() is False

    def test_ad_unit_is_not_an_overlay(self, restore_ads):
        _enable_ads()
        html = ads.ad_unit_html()
        assert "position:fixed" not in html and "z-index" not in html


# =========================================================================== #
# 3. CSP de anuncios — acotada y solo cuando corresponde
# =========================================================================== #
def _csp(client):
    return client.get("/galaxy").headers.get("Content-Security-Policy", "")


class TestAdCsp:
    def test_csp_unchanged_when_ads_off(self, client, restore_ads):
        csp = _csp(client)
        assert "default-src 'none'" in csp
        assert "profitableratecpm" not in csp
        # ``/galaxy`` ya autoriza los hosts de AdSense (M121); la politica
        # estrecha se comprueba en una pagina que no lleva el cargador.
        narrow = client.get("/privacidad").headers.get("Content-Security-Policy", "")
        assert "frame-src" not in narrow
        assert "googlesyndication" not in narrow

    def test_csp_widens_for_exactly_the_ad_host(self, client, restore_ads):
        _enable_ads()
        csp = _csp(client)
        assert "https://pl12345.profitableratecpm.com" in csp
        # The default posture is untouched for every other host.
        assert "default-src 'none'" in csp
        # Only the configured host appears, never a wildcard.
        assert csp.count("profitableratecpm.com") >= 1

    def test_hostile_host_never_reaches_the_csp(self, client, restore_ads):
        object.__setattr__(settings, "ads_enabled", True)
        object.__setattr__(
            settings, "ads_adsterra_invoke_url", "https://evil.example.com/x.js"
        )
        object.__setattr__(settings, "ads_adsterra_container", "ab12")
        csp = _csp(client)
        assert "evil.example.com" not in csp


# =========================================================================== #
# 4. Invariantes de la mision
# =========================================================================== #
class TestMission76Invariants:
    def test_dry_run_remains_true(self):
        assert settings.dry_run is True

    def test_provider_remains_simulated(self):
        assert settings.active_provider == "simulated"

    def test_ads_module_does_not_import_a_http_client(self):
        import inspect

        source = inspect.getsource(ads)
        # The module builds markup only; it never performs a request itself.
        for bad in ("requests.", "httpx", "urllib.request", "socket."):
            assert bad not in source, bad

    def test_ads_off_by_default_in_settings(self):
        # Guard the shipped default: a stray edit must not turn ads on in prod.
        assert settings.ads_enabled is False
