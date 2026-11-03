"""M84 — credenciales de PayPal Sandbox y despliegue automatico (checksPass).

Cubre dos cambios de cierre:

1. **Credenciales de PayPal Sandbox** cableadas desde el entorno
   (``PAYPAL_CLIENT_ID`` / ``PAYPAL_CLIENT_SECRET``). El punto critico es que
   tener credenciales **no** abre el cobro: la unica puerta sigue siendo
   ``checkout_enabled()``, que ademas exige un proveedor autorizado. El modal
   refleja el estado real (``off`` / ``sandbox`` / ``live``) en vez de decir
   siempre un rotulo fijo de simulacion.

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
# 2. El modal dice la verdad sobre su estado
# =========================================================================== #
class TestModalHonesto:
    def test_sin_credenciales_el_modal_dice_no_habilitado(self, client, restore_payments):
        _set_sandbox("", "")
        body = client.get("/galaxy").text
        assert "Cobro no habilitado" in body
        assert "no cobra nada" in body

    def test_con_credenciales_el_modal_dice_sandbox(self, client, restore_payments):
        _set_sandbox("client-id-de-prueba", "client-secret-de-prueba")
        body = client.get("/galaxy").text
        assert "PayPal Sandbox" in body
        assert "es un ensayo y no se cobra nada" in body
        # El modal nunca anuncia un cobro real.
        assert "Pasarela habilitada" not in body

    def test_el_modal_nunca_promete_un_cobro_con_la_entrega_apagada(
        self, client, restore_payments
    ):
        _set_sandbox("client-id-de-prueba", "client-secret-de-prueba")
        body = client.get("/galaxy").text
        assert "checkout_enabled" in body or "proveedor autorizado" in body

    def test_el_boton_no_anuncia_paypal_sin_pasarela(self, client, restore_payments):
        """Un boton "Pagar con PayPal" sin PayPal configurado es una promesa falsa.

        El rotulo del modal ya decia la verdad, pero el boton seguia anunciando
        PayPal en los tres estados. Aqui se fija que el texto del boton siga al
        estado real: sin credenciales no se menciona PayPal.
        """
        _set_sandbox("", "")
        body = client.get("/galaxy").text
        assert "Pagar con PayPal" not in body
        assert "Confirmar el plan" in body

    def test_el_boton_nombra_paypal_solo_en_el_ensayo(self, client, restore_payments):
        _set_sandbox("client-id-de-prueba", "client-secret-de-prueba")
        body = client.get("/galaxy").text
        assert "Probar el cobro (ensayo)" in body
        assert "Pagar con PayPal" not in body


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
