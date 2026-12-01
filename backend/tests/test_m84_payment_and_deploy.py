"""M84 — credenciales de PayPal Sandbox y despliegue automatico (checksPass).

Cubre dos cambios de cierre:

1. **Credenciales de PayPal Sandbox** cableadas desde el entorno
   (``PAYPAL_CLIENT_ID`` / ``PAYPAL_CLIENT_SECRET``). El punto critico es que
   tener credenciales **no** abre el cobro: la unica puerta sigue siendo
   ``checkout_enabled()``, que ademas exige un proveedor autorizado. El unico
   checkout visible es ``/planes``; la consola ya no duplica ese modal.

2. **``autoDeployTrigger: checksPass``** en ``render.yaml``: un push a ``main``
   despliega solo cuando la CI esta verde.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import plans
from app.config import settings
from app.main import app

BLUEPRINT = Path(__file__).resolve().parents[2] / "render.yaml"


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def restore_payments():
    """Restaura las credenciales y el interruptor de pagos tras cada prueba."""
    saved = (
        settings.payments_enabled,
        settings.payments_paypal_base_url,
        settings.payments_paypal_client_id,
        settings.payments_paypal_client_secret,
    )
    yield
    for name, value in zip(
        (
            "payments_enabled",
            "payments_paypal_base_url",
            "payments_paypal_client_id",
            "payments_paypal_client_secret",
        ),
        saved,
    ):
        object.__setattr__(settings, name, value)


def _set_sandbox(client_id: str, secret: str) -> None:
    object.__setattr__(settings, "payments_paypal_client_id", client_id)
    object.__setattr__(settings, "payments_paypal_client_secret", secret)


# =========================================================================== #
# 1. sandbox_configured / payment_mode
# =========================================================================== #
class TestPaymentMode:
    def test_sin_credenciales_el_modo_es_off(self, restore_payments):
        _set_sandbox("", "")
        assert plans.sandbox_configured() is False
        assert plans.payment_mode() == "off"

    def test_credenciales_completas_ponen_el_modo_en_sandbox(self, restore_payments):
        _set_sandbox("client-id-de-prueba", "client-secret-de-prueba")
        assert plans.sandbox_configured() is True
        assert plans.payment_mode() == "sandbox"

    def test_una_sola_credencial_no_basta(self, restore_payments):
        _set_sandbox("client-id-de-prueba", "")
        assert plans.sandbox_configured() is False
        assert plans.payment_mode() == "off"

    def test_las_credenciales_no_habilitan_el_cobro(self, restore_payments):
        """El punto de seguridad: tener credenciales NO abre el cobro.

        ``checkout_enabled`` sigue exigiendo un proveedor autorizado, que con el
        despacho real desactivado no existe. Un plan no genera URL de cobro.
        """
        _set_sandbox("client-id-de-prueba", "client-secret-de-prueba")
        object.__setattr__(settings, "payments_enabled", True)
        object.__setattr__(
            settings, "payments_paypal_base_url", "https://paypal.me/likesgalaxy999"
        )
        assert plans.checkout_enabled() is False
        assert plans.checkout_url("pro") == ""
        # Con credenciales y sin entrega real, el modo honesto es "sandbox".
        assert plans.payment_mode() == "sandbox"


# =========================================================================== #
# 2. El checkout vive solo en /planes y dice la verdad
# =========================================================================== #
class TestCheckoutHonesto:
    def test_la_consola_no_duplica_el_checkout(self, client, restore_payments):
        _set_sandbox("client-id-de-prueba", "client-secret-de-prueba")
        body = client.get("/galaxy").text
        for text in (
            "Cobro no habilitado",
            "PayPal Sandbox",
            "Confirmar el plan",
            "Pagar con PayPal",
            "Probar el cobro",
            'id="ov-pay"',
            "data-plan",
        ):
            assert text not in body, text

    def test_sin_credenciales_planes_dice_no_habilitado(self, client, restore_payments):
        _set_sandbox("", "")
        body = client.get("/planes").text
        assert "Cobro no habilitado todavia." in body
        assert "Pagar con PayPal" not in body
        assert "Confirmar el plan" not in body

    def test_planes_no_promete_paypal_sin_pasarela(self, client, restore_payments):
        """Tener credenciales Sandbox no abre el cobro ni pinta el boton."""
        _set_sandbox("client-id-de-prueba", "client-secret-de-prueba")
        body = client.get("/planes").text
        assert "Cobro no habilitado todavia." in body
        assert "Pago seguro con PayPal." not in body
        assert plans.checkout_enabled() is False


# =========================================================================== #
# 3. Despliegue automatico condicionado a la CI
# =========================================================================== #
class TestAutoDeploy:
    def test_el_blueprint_despliega_solo_con_la_ci_verde(self):
        text = BLUEPRINT.read_text(encoding="utf-8")
        assert re.search(r'autoDeployTrigger:\s*"checksPass"', text)

    def test_el_blueprint_ya_no_esta_en_off(self):
        text = BLUEPRINT.read_text(encoding="utf-8")
        assert not re.search(r'autoDeployTrigger:\s*"off"', text)


# =========================================================================== #
# 4. Aislamiento intacto
# =========================================================================== #
def test_aislamiento_intacto():
    assert settings.dry_run is True
    assert settings.active_provider == "simulated"
    assert plans.checkout_enabled() is False
