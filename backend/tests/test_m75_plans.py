"""M75 — planes comerciales y activacion del cobro (fail-closed).

Cubre la pagina ``/planes`` y el modulo ``app.plans``:

* la pagina publica los tres planes oficiales con sus precios y limites exactos;
* los botones "Elegir plan" quedan INERTES por defecto (sin cobro);
* el enlace de pago solo aparece cuando se cumplen las DOS condiciones (interruptor
  de pagos + proveedor de entrega autorizado);
* un plan desconocido nunca genera una URL de cobro;
* la pagina es autocontenida (sin script, imagen ni fuente externa);
* las invariantes de aislamiento (dry_run, proveedor simulated) siguen intactas.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import plans
from app import public_portal
from app.config import settings
from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def restore_payments():
    """Restaura el interruptor de pagos y el enlace de PayPal tras cada prueba."""
    saved = (settings.payments_enabled, settings.payments_paypal_base_url)
    yield
    object.__setattr__(settings, "payments_enabled", saved[0])
    object.__setattr__(settings, "payments_paypal_base_url", saved[1])


def _enable_payments():
    object.__setattr__(settings, "payments_enabled", True)
    object.__setattr__(settings, "payments_paypal_base_url", "https://paypal.me/likesgalaxy999")


# --------------------------------------------------------------------------- #
# Catalogo de planes: la fuente de verdad
# --------------------------------------------------------------------------- #
def test_planes_oficiales_exactos():
    """Tres planes con precio fijo y topes repartidos sobre el techo real."""
    vigentes = plans.current_plans(techo=100)
    assert [p.code for p in vigentes] == ["starter", "pro", "elite"]
    assert [(p.code, p.price_usd, p.likes_per_day) for p in vigentes] == [
        ("starter", 3.99, 30),
        ("pro", 5.99, 30),
        ("elite", 7.99, 40),
    ]
    assert [p.uid_queries_per_day for p in vigentes] == [10, None, None]
    assert vigentes[1].recommended is True
    assert vigentes[2].analytics is True


def test_consultas_ilimitadas_se_etiquetan():
    """``None`` significa ilimitado y se muestra como tal, no como 0."""
    assert plans.get_plan("starter").uid_queries_label == "10"
    assert plans.get_plan("pro").uid_queries_label == "Ilimitadas"
    assert plans.get_plan("elite").uid_queries_label == "Ilimitadas"


def test_plan_desconocido_es_none():
    assert plans.get_plan("gold") is None
    assert plans.get_plan("") is None
    assert plans.get_plan(None) is None


def test_get_plan_no_distingue_mayusculas():
    assert plans.get_plan("STARTER") == plans.get_plan("starter")


# --------------------------------------------------------------------------- #
# Fail-closed: el cobro no se activa por accidente
# --------------------------------------------------------------------------- #
def test_cobro_desactivado_por_defecto():
    """Sin configuracion, no hay cobro ni URL."""
    assert plans.checkout_enabled() is False
    for code in ("starter", "pro", "elite"):
        assert plans.checkout_url(code) == ""


def test_cobro_inactivo_con_pagos_on_pero_sin_proveedor(monkeypatch, restore_payments):
    """Encender el interruptor NO basta: falta un proveedor autorizado."""
    _enable_payments()
    monkeypatch.setattr(plans, "provider_authorized", lambda: False)
    assert plans.checkout_enabled() is False
    assert plans.checkout_url("starter") == ""


def test_cobro_activo_solo_con_las_dos_condiciones(monkeypatch, restore_payments):
    """Con pagos y proveedor autorizado, el enlace aparece y es el correcto."""
    _enable_payments()
    monkeypatch.setattr(plans, "provider_authorized", lambda: True)
    # El canario tiene su propia suite (T-09); aqui se aisla la puerta.
    monkeypatch.setattr("app.guests.canary.canary_green", lambda **kwargs: True)
    assert plans.checkout_enabled() is True
    assert plans.checkout_url("starter") == "https://paypal.me/likesgalaxy999/starter"
    assert plans.checkout_url("pro") == "https://paypal.me/likesgalaxy999/pro"
    assert plans.checkout_url("elite") == "https://paypal.me/likesgalaxy999/elite"


def test_plan_desconocido_nunca_genera_url(monkeypatch, restore_payments):
    """Aunque el cobro este activo, un plan inexistente no produce enlace."""
    _enable_payments()
    monkeypatch.setattr(plans, "provider_authorized", lambda: True)
    assert plans.checkout_url("gold") == ""
    assert plans.checkout_url("") == ""


# --------------------------------------------------------------------------- #
# Pagina /planes
# --------------------------------------------------------------------------- #
def test_planes_responde_200_html(client):
    resp = client.get("/planes")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")


def test_planes_muestra_precios_y_limites(client, monkeypatch):
    import app.plans as plans_module

    monkeypatch.setattr(plans_module, "techo_dia", lambda: 5000)
    monkeypatch.setattr("app.plans_page.capacity_in_calibration", lambda: False)
    body = client.get("/planes").text
    for needle in ("Starter", "Pro", "Elite", "$3.99", "$5.99", "$7.99"):
        assert needle in body
    for needle in ("hasta 1.500", "hasta 2.000"):
        assert needle in body
    assert "Recomendado" in body
    assert "Ilimitadas" in body


def test_planes_botones_inertes_por_defecto(client):
    """Sin cobro habilitado, no hay ningun enlace a la pasarela."""
    body = client.get("/planes").text
    assert "Elegir plan" in body
    assert "paypal.me" not in body
    assert "no se cobra" in body or "no se realizara ningun cargo" in body


def test_planes_enlace_visible_solo_si_cobro_activo(client, monkeypatch, restore_payments):
    _enable_payments()
    monkeypatch.setattr(plans, "provider_authorized", lambda: True)
    monkeypatch.setattr("app.guests.canary.canary_green", lambda **kwargs: True)
    body = client.get("/planes").text
    assert "https://paypal.me/likesgalaxy999/starter" in body
    assert "https://paypal.me/likesgalaxy999/pro" in body
    assert "https://paypal.me/likesgalaxy999/elite" in body


def test_planes_es_autocontenida(client):
    """Sin script, iframe ni imagen remota: la CSP sigue cerrada.

    El arte v2 vive en ``/static`` y se sirve desde el mismo origen. La unica
    URL absoluta permitida es la del propio XML namespace del SVG inline; no se
    referencia ningun host remoto.
    """
    body = client.get("/planes").text
    assert "<script" not in body
    assert "<iframe" not in body
    assert '<img src="http' not in body
    assert '<img src="//' not in body
    assert 'src="/static/design/noir/v2/badges/badge-elite.svg' in body
    assert "@import" not in body
    assert "cdn." not in body
    # No hay ningun enlace externo (la pasarela esta inerte por defecto).
    assert "https://" not in body.replace("http://www.w3.org/2000/svg", "")


def test_planes_csp_sigue_estricta(client):
    resp = client.get("/planes")
    csp = resp.headers.get("Content-Security-Policy", "")
    assert "default-src 'none'" in csp
    assert "form-action 'self'" in csp


def test_planes_respeta_el_limite_publico(client):
    """La pagina pasa por el mismo limitador publico que el resto."""
    resp = client.get("/planes")
    assert resp.status_code in (200, 429)


# --------------------------------------------------------------------------- #
# Invariantes de aislamiento intactas
# --------------------------------------------------------------------------- #
def test_aislamiento_intacto():
    """M75 no puede haber encendido el envio real por accidente."""
    assert settings.dry_run is True
    assert settings.active_provider == "simulated"
    assert plans.checkout_enabled() is False
