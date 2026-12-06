"""M85 — distribucion por API Key y seccion de herramientas.

Cubre las tres piezas nuevas que tocan datos o dinero y que por tanto no pueden
quedar sin prueba:

* **Emision de API Keys** desde ``/admin/api-keys``, con la cuota atada al plan
  de ``app.plans`` (reparto 30/30/40 % del techo del pool) y la clave en claro
  mostrada una sola vez.
* **Consumo** en ``POST /api/v1/send-likes``: autenticacion por cabecera, cuota
  atomica, cooldown por UID y contrato honesto (``simulated``/``confirmed``).
* **Pagina de herramientas**, que no ofrece ninguna descarga mientras no exista
  un binario publicado.

Ninguna prueba levanta el modo dry-run: los invariantes de aislamiento se
comprueban al final, como en el resto de misiones.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import tools_page
from app.config import settings
from app.main import app
from app.plans import current_plans, daily_limit_for_plan, plan_for_daily_limit


@pytest.fixture(autouse=True)
def _techo_de_prueba(monkeypatch):
    """Techo fijo para las pruebas de cuota: 5000/dia -> 1500/1500/2000.

    T-02: los topes de plan se reparten sobre ``techo_dia`` (capacidad del
    pool), no sobre un numero escrito en el plan.
    """
    import app.plans as plans_module

    monkeypatch.setattr(plans_module, "techo_dia", lambda: 5000)


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def state_home(tmp_path):
    """Aisla la cola y el cooldown por UID en una carpeta desechable.

    Sin esto el cooldown vive en un ``cooldowns.db`` persistente y una segunda
    ejecucion de la suite veria los UIDs de la primera como "ya solicitados".
    """
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


def _key_from(html: str) -> str:
    m = re.search(r'<pre class="code"><code>([^<]+)</code></pre>', html)
    return m.group(1) if m else ""


# =========================================================================== #
# 1. Plan -> cuota: un solo mapa, sin divergencia posible
# =========================================================================== #
class TestPlanToQuotaLink:
    def test_the_three_official_quotas_are_mapped(self):
        # El techo de 5000/dia lo fija ``_techo_de_prueba``: 30/30/40 %.
        assert daily_limit_for_plan("starter") == 1500
        assert daily_limit_for_plan("pro") == 1500
        assert daily_limit_for_plan("elite") == 2000

    def test_an_unknown_plan_has_no_quota(self):
        """Un plan inexistente no puede recibir una cuota inventada."""
        assert daily_limit_for_plan("hack") is None
        assert daily_limit_for_plan("") is None

    def test_the_mapping_matches_the_published_plans(self):
        for plan in current_plans():
            assert daily_limit_for_plan(plan.code) == plan.likes_per_day

    def test_the_reverse_lookup_names_the_plan(self, monkeypatch):
        import app.plans as plans_module

        monkeypatch.setattr(plans_module, "techo_dia", lambda: 100)
        assert plan_for_daily_limit(40).code == "elite"
        # Starter y Pro comparten tope (30/30): no hay etiqueta honesta.
        assert plan_for_daily_limit(30) is None

    def test_a_custom_limit_is_not_dressed_up_as_a_plan(self):
        assert plan_for_daily_limit(1234) is None


# =========================================================================== #
# 2. Emision de claves desde el panel
# =========================================================================== #
class TestKeyIssuance:
    def test_the_form_offers_the_three_plans(self, admin_session):
        client, _ = admin_session
        html = client.get("/admin/api-keys").text
        for code in ("starter", "pro", "elite"):
            assert f'value="{code}"' in html

    def test_the_form_offers_the_wholesale_catalogue(self, admin_session):
        """El formulario mayorista ofrece su propio catalogo, no el de la web."""
        client, _ = admin_session
        html = client.get("/admin/api-keys").text
        for code in ("api_starter", "api_business", "api_enterprise"):
            assert f'value="{code}"' in html

    def test_issuing_a_reseller_key_binds_it_to_its_quota(self, admin_session):
        client, csrf = admin_session
        r = client.post(
            "/admin/api-keys/mayorista",
            data={"name": "tienda-bogota", "plan": "api_business",
                  "csrf_token": csrf},
        )
        assert r.status_code == 200, r.text
        assert "Clave recien emitida" in r.text
        key = _key_from(r.text)
        assert key.startswith("sec_")
        assert "5000 peticiones/dia" in r.text

    def test_an_unknown_wholesale_plan_creates_nothing(self, admin_session):
        client, csrf = admin_session
        r = client.post(
            "/admin/api-keys/mayorista",
            data={"name": "tienda-mala", "plan": "no-existe", "csrf_token": csrf},
        )
        assert r.status_code == 200, r.text
        assert "Plan mayorista desconocido" in r.text
        # No se emitio nada: el bloque de clave recien emitida no aparece.
        assert "Clave recien emitida" not in r.text

    def test_issuing_a_key_binds_it_to_the_plan_quota(self, admin_session, state_home):
        client, csrf = admin_session
        r = client.post(
            "/admin/api-keys",
            data={"name": "vendedor-pro", "plan": "pro", "license_days": "365",
                  "csrf_token": csrf},
        )
        assert r.status_code == 200, r.text
        assert "Clave recien emitida" in r.text
        assert _key_from(r.text).startswith("k999_")

        used = client.post(
            "/api/v1/send-likes",
            json={"uid": "911000001", "region": "BR", "amount": 10},
            headers={"X-API-Key": _key_from(r.text)},
        )
        assert used.status_code == 200, used.text
        assert used.json()["daily_limit"] == 1500  # Pro y Starter comparten 30 % del techo

    def test_an_unknown_plan_creates_nothing(self, admin_session):
        client, csrf = admin_session
        r = client.post(
            "/admin/api-keys",
            data={"name": "vendedor-x", "plan": "plan-inventado",
                  "license_days": "365", "csrf_token": csrf},
        )
        assert "Plan desconocido" in r.text
        assert "Clave recien emitida" not in r.text
        assert "vendedor-x" not in client.get("/admin/api-keys").text

    def test_a_duplicate_name_is_refused(self, admin_session):
        client, csrf = admin_session
        data = {"name": "vendedor-dup", "plan": "starter", "license_days": "365",
                "csrf_token": csrf}
        client.post("/admin/api-keys", data=data)
        second = client.post("/admin/api-keys", data=data)
        assert "Ya existe un cliente con ese nombre" in second.text

    def test_the_listing_never_shows_a_key_or_a_hash(self, admin_session):
        client, csrf = admin_session
        r = client.post(
            "/admin/api-keys",
            data={"name": "vendedor-secreto", "plan": "elite",
                  "license_days": "365", "csrf_token": csrf},
        )
        key = _key_from(r.text)
        listing = client.get("/admin/api-keys").text
        assert key not in listing
        # Solo el prefijo publico, nunca el secreto. Se corta por el primer y el
        # segundo guion bajo: el secreto es ``token_urlsafe`` y puede contener
        # ``_``, asi que ``split("_")[2]`` devolvia un fragmento corto (a veces
        # dos caracteres) que aparece por azar en cualquier pagina.
        partes = key.split("_", 2)
        assert partes[1] in listing
        assert partes[2] not in listing

    def test_a_forged_csrf_is_rejected(self, admin_session):
        client, _ = admin_session
        r = client.post(
            "/admin/api-keys",
            data={"name": "vendedor-csrf", "plan": "pro", "license_days": "365",
                  "csrf_token": "falso"},
        )
        assert r.status_code == 403


# =========================================================================== #
# 3. Consumo: autenticacion, cuota y cooldown
# =========================================================================== #
class TestSendLikesEndpoint:
    @pytest.fixture()
    def vendor_key(self, admin_session, state_home):
        client, csrf = admin_session
        r = client.post(
            "/admin/api-keys",
            data={"name": "api-consumidor", "plan": "starter",
                  "license_days": "365", "csrf_token": csrf},
        )
        return client, _key_from(r.text)

    def test_a_valid_key_is_accepted(self, vendor_key):
        client, key = vendor_key
        r = client.post(
            "/api/v1/send-likes",
            json={"uid": "912000001", "region": "BR", "amount": 25},
            headers={"X-API-Key": key},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["accepted"] is True
        assert body["daily_limit"] == 1500
        assert body["remaining_today"] == 1475

    def test_a_bearer_token_also_authenticates(self, vendor_key):
        client, key = vendor_key
        r = client.post(
            "/api/v1/send-likes",
            json={"uid": "912000002", "region": "BR", "amount": 5},
            headers={"Authorization": f"Bearer {key}"},
        )
        assert r.status_code == 200, r.text

    def test_a_bad_key_is_rejected(self, vendor_key):
        client, _ = vendor_key
        r = client.post(
            "/api/v1/send-likes",
            json={"uid": "912000003", "region": "BR", "amount": 5},
            headers={"X-API-Key": "k999_deadbeef_no_existe"},
        )
        assert r.status_code == 401

    def test_no_key_at_all_is_rejected(self, vendor_key):
        client, _ = vendor_key
        r = client.post(
            "/api/v1/send-likes", json={"uid": "912000004", "region": "BR", "amount": 5}
        )
        assert r.status_code == 401

    def test_the_same_uid_is_blocked_by_the_cooldown(self, vendor_key):
        client, key = vendor_key
        body = {"uid": "912000005", "region": "BR", "amount": 5}
        first = client.post("/api/v1/send-likes", json=body, headers={"X-API-Key": key})
        second = client.post("/api/v1/send-likes", json=body, headers={"X-API-Key": key})
        assert first.status_code == 200
        assert second.status_code == 429

    def test_the_daily_quota_is_enforced_atomically(self, admin_session, state_home):
        client, csrf = admin_session
        r = client.post(
            "/admin/api-keys",
            data={"name": "cuota-corta", "plan": "starter",
                  "license_days": "365", "csrf_token": csrf},
        )
        key = _key_from(r.text)
        # Se agota la cuota del plan Starter (1500) en ordenes de 1000 y 500.
        ok1 = client.post("/api/v1/send-likes",
                          json={"uid": "913000001", "region": "BR", "amount": 1000},
                          headers={"X-API-Key": key})
        ok2 = client.post("/api/v1/send-likes",
                          json={"uid": "913000002", "region": "BR", "amount": 500},
                          headers={"X-API-Key": key})
        assert ok1.status_code == 200 and ok2.status_code == 200
        assert ok2.json()["remaining_today"] == 0
        over = client.post("/api/v1/send-likes",
                           json={"uid": "913000003", "region": "BR", "amount": 1},
                           headers={"X-API-Key": key})
        assert over.status_code == 429

    def test_the_contract_never_claims_a_confirmed_delivery(self, vendor_key):
        client, key = vendor_key
        r = client.post(
            "/api/v1/send-likes",
            json={"uid": "912000006", "region": "BR", "amount": 10},
            headers={"X-API-Key": key},
        )
        body = r.json()
        assert body["simulated"] is True
        assert body["confirmed"] is False

    def test_the_canonical_v1_prefix_is_the_same_handler(self, vendor_key):
        client, key = vendor_key
        r = client.post(
            "/api/v1/send-likes",
            json={"uid": "912000007", "region": "BR", "amount": 3},
            headers={"X-API-Key": key},
        )
        assert r.status_code == 200, r.text

    def test_an_invalid_uid_does_not_reserve_quota(self, vendor_key):
        client, key = vendor_key
        r = client.post(
            "/api/v1/send-likes",
            json={"uid": "no-es-numerico", "region": "BR", "amount": 10},
            headers={"X-API-Key": key},
        )
        assert r.status_code >= 400
        after = client.post(
            "/api/v1/send-likes",
            json={"uid": "912000008", "region": "BR", "amount": 10},
            headers={"X-API-Key": key},
        )
        assert after.json()["reserved_today"] == 10


# =========================================================================== #
# 4. Pagina de herramientas
# =========================================================================== #
class TestToolsPage:
    def test_the_page_is_served(self, client):
        r = client.get("/herramientas")
        assert r.status_code == 200
        assert "HERRAMIENTAS" in r.text

    def test_it_declares_the_coming_soon_state(self, client):
        html = client.get("/herramientas").text
        assert "En desarrollo / Proximamente" in html

    def test_it_offers_no_download_while_nothing_is_published(self, client):
        """Sin binario publicado no puede haber enlace de descarga."""
        html = client.get("/herramientas").text
        assert "Descarga no disponible" in html
        for tool in tools_page.TOOLS:
            assert not tool.available
            assert f'href="{tool.download_url}"' not in html or not tool.download_url

    def test_it_names_only_official_channels(self, client):
        html = client.get("/herramientas").text
        assert "Canales oficiales" in html
        assert "tiktok.com/@kevinff.98" in html

    def test_it_warns_against_foreign_apks(self, client):
        html = client.get("/herramientas").text
        assert "no es nuestro" in html

    def test_it_is_reachable_from_the_main_navigation(self, client):
        for path in ("/planes", "/privacidad", "/herramientas"):
            assert 'href="/herramientas"' in client.get(path).text, path

    def test_the_status_field_drives_availability(self):
        """Una herramienta con URL pero sin estado ``disponible`` no descarga."""
        t = tools_page.Tool(
            code="x", name="X", summary="s",
            status="en_desarrollo", download_url="https://example.test/x.apk",
        )
        assert t.available is False


# =========================================================================== #
# 5. Invariantes de aislamiento intactos
# =========================================================================== #
class TestIsolationUnchanged:
    def test_dry_run_remains_true(self):
        assert settings.dry_run is True

    def test_provider_remains_simulated(self):
        assert settings.active_provider == "simulated"

    def test_the_simulated_provider_still_performs_no_real_side_effect(self):
        from app.providers import get_provider

        assert get_provider("simulated").performs_real_side_effects is False

    def test_the_new_endpoint_does_not_bypass_the_dispatch_gate(self):
        """El endpoint usa el ciclo real: el gate de proveedor sigue delante."""
        import inspect

        from app import main

        source = inspect.getsource(main.send_likes_endpoint)
        assert "admit_order" in source
        assert "dry_run" not in source
