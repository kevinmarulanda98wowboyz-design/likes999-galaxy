"""T-03 — el cobro se gatea por ``provider_registration``, no por un flag.

Cuatro casos: sin fila, ``tolerated``, ``contracted`` incompleto y
``contracted`` completo. Los tres primeros dejan ``checkout_enabled()`` en
False; el cuarto lo enciende. Un ``authorized=True`` de adaptador no cuenta, y
el portal lee el mismo gate que ``/planes``.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app import plans, provider_authorization, public_portal, supply
from app.config import settings


@pytest.fixture()
def isolated_state(tmp_path):
    saved = settings.state_home
    object.__setattr__(settings, "state_home", str(tmp_path))
    supply.reset_supply_store_for_tests()
    yield tmp_path
    object.__setattr__(settings, "state_home", saved)
    supply.reset_supply_store_for_tests()


@pytest.fixture()
def payments_on():
    saved = (settings.payments_enabled, settings.payments_paypal_base_url)
    object.__setattr__(settings, "payments_enabled", True)
    object.__setattr__(settings, "payments_paypal_base_url", "https://paypal.me/x")
    yield
    object.__setattr__(settings, "payments_enabled", saved[0])
    object.__setattr__(settings, "payments_paypal_base_url", saved[1])


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def test_sin_fila_no_hay_cobro(isolated_state, payments_on):
    ok, reason = provider_authorization.verify()
    assert ok is False
    assert reason == provider_authorization.REASON_NO_ROW
    assert plans.checkout_enabled() is False


def test_tolerated_no_hay_cobro(isolated_state, payments_on):
    provider_authorization.register(
        "proveedor-tolerado",
        authorization="tolerated",
        canary_green_at=_now(),
    )
    ok, reason = provider_authorization.verify()
    assert ok is False
    assert reason == provider_authorization.REASON_TOLERATED
    assert plans.checkout_enabled() is False


def test_contracted_incompleto_no_hay_cobro(isolated_state, payments_on):
    provider_authorization.register(
        "proveedor-incompleto",
        authorization="contracted",
        contract_ref="CTR-001",
        evidence_ref="",
        canary_green_at=_now(),
    )
    ok, reason = provider_authorization.verify()
    assert ok is False
    assert reason == provider_authorization.REASON_INCOMPLETE
    assert plans.checkout_enabled() is False


def test_contracted_completo_enciende_el_cobro(isolated_state, payments_on, monkeypatch):
    # El canario (T-09) se aisla: aqui se prueba la puerta del contrato.
    monkeypatch.setattr("app.guests.canary.canary_green", lambda **kwargs: True)
    provider_authorization.register(
        "proveedor-contratado",
        authorization="contracted",
        contract_ref="CTR-001",
        evidence_ref="EVD-001",
        canary_green_at=_now(),
    )
    ok, reason = provider_authorization.verify()
    assert ok is True
    assert reason == provider_authorization.REASON_VALID
    assert plans.checkout_enabled() is True


def test_canario_caducado_no_hay_cobro(isolated_state, payments_on):
    provider_authorization.register(
        "proveedor-caducado",
        authorization="contracted",
        contract_ref="CTR-001",
        evidence_ref="EVD-001",
        canary_green_at=_now() - dt.timedelta(hours=25),
    )
    ok, reason = provider_authorization.verify()
    assert ok is False
    assert reason == provider_authorization.REASON_STALE
    assert plans.checkout_enabled() is False


def test_adaptador_autorizado_no_cuenta(isolated_state, payments_on):
    """``authorized=True`` en el registro de supply no abre el cobro."""
    store = supply.get_supply_store()
    store.upsert_provider(
        {
            "id": "real-declarado",
            "name": "Declarado real",
            "provider_type": "http",
            "state": "active",
            "adapter_key": "http",
            "regions": ["BR"],
            "capacity_available": 10,
            "capacity_max": 10,
            "real_capacity": True,
            "authorized": True,
            "authorization_reference": "AUT-1",
        }
    )
    assert plans.provider_authorized() is False
    assert plans.checkout_enabled() is False


def test_portal_y_planes_leen_el_mismo_gate(isolated_state):
    assert public_portal.has_authorized_provider() is False
    assert plans.provider_authorized() is False

    provider_authorization.register(
        "proveedor-contratado",
        authorization="contracted",
        contract_ref="CTR-002",
        evidence_ref="EVD-002",
    )
    assert public_portal.has_authorized_provider() is True
    assert plans.provider_authorized() is True


def test_registro_es_idempotente_por_id(isolated_state):
    first = provider_authorization.register("p1", authorization="tolerated")
    second = provider_authorization.register(
        "p1",
        authorization="contracted",
        contract_ref="CTR-3",
        evidence_ref="EVD-3",
    )
    assert first["id"] == second["id"] == "p1"
    assert second["authorization"] == "contracted"
    assert len(supply.get_supply_store().list_registrations()) == 1
