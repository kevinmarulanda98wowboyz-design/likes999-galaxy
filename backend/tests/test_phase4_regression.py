"""Phase 4 regression tests: the real-dispatch block is not configurable away.

The Phase 3 gate is the code that refuses a real side effect from an
unauthorized adapter. These tests attack it from every angle a configuration
mistake could take, and assert the same outcome every time:

* ``LIKES999_DRY_RUN=false`` does **not** unlock sending;
* an adapter that flips ``authorized = True`` on itself is still refused while
  it lacks a verifiable reference, and is *not* in the default registry;
* a "provider says success" outcome never becomes ``confirmado`` without a
  measured before/after increase.

No test performs a real network call. The "real" adapter used here is a local
stub that counts its own invocations, so we can prove it was never called.
"""

from __future__ import annotations

import pytest

from app import providers as providers_module
from app.domain import ProviderOutcome
from app.providers import ProviderError, register, reset_registry_for_tests
from app.providers.base import CounterReading, DispatchResult, LikeProvider
from app.service import submit_request


class _CountingRealProvider(LikeProvider):
    """A real-effects adapter that records whether it was ever invoked.

    It is deliberately *unauthorized* by default. If the gate ever lets it
    through, ``dispatch_calls`` becomes non-zero and the test fails loudly.
    """

    key = "counting-real"
    display_name = "Contador de invocaciones (sin red)"
    version = "0.0.1"
    supports_reading = True
    supports_dispatch = True
    regions = ("BR",)
    performs_real_side_effects = True
    authorized = False
    authorization_reference = ""

    def __init__(self) -> None:
        self.dispatch_calls = 0
        self.read_calls = 0

    def read_counter(self, uid: str, region: str) -> CounterReading:
        self.read_calls += 1
        return CounterReading(uid=uid, region=region, likes=100, source=self.key)

    def request_likes(self, uid: str, region: str, amount: int, *, dry_run: bool, operation_id: str = ""):
        # A real side effect must never reach this line while unauthorized.
        self.dispatch_calls += 1
        if dry_run:
            return DispatchResult(outcome=ProviderOutcome.SIMULADO)
        return DispatchResult(outcome=ProviderOutcome.ACEPTADO, http_status=200)


# --------------------------------------------------------------------------- #
# The gate cannot be bypassed by configuration
# --------------------------------------------------------------------------- #
def test_dry_run_false_still_refuses_unauthorized_real_adapter(session, set_setting):
    """The headline guarantee: turning dry-run off does not enable sending."""
    provider = _CountingRealProvider()
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)

    result = submit_request(session, uid="123456789", region="BR", amount=10)

    assert result.accepted is False
    assert result.rejection_code == "proveedor_no_autorizado"
    # The refusal happened *before* any side effect: the adapter was never called.
    assert provider.dispatch_calls == 0


@pytest.mark.parametrize("dry_run", [True, False])
def test_unauthorized_real_adapter_never_dispatches_in_either_mode(
    session, set_setting, dry_run
):
    provider = _CountingRealProvider()
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", dry_run)

    submit_request(session, uid="123456789", region="BR", amount=10)

    # Dry-run is allowed to reach the adapter (it must self-simulate); a real
    # dispatch is not. Either way, no *real* effect may occur.
    if dry_run:
        assert provider.dispatch_calls == 1
    else:
        assert provider.dispatch_calls == 0


def test_self_declared_authorization_without_reference_is_refused(session, set_setting):
    """An adapter cannot authorize itself; it must point at a real reference."""
    provider = _CountingRealProvider()
    provider.authorized = True  # self-declared, no reference
    provider.authorization_reference = ""
    # Registration itself refuses this, so bypass it to test the runtime gate.
    providers_module._REGISTRY[provider.key] = provider
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)

    result = submit_request(session, uid="123456789", region="BR", amount=10)

    assert result.accepted is False
    assert result.rejection_code == "proveedor_no_autorizado"
    assert provider.dispatch_calls == 0


def test_real_adapter_is_never_in_the_default_registry():
    """Shipping a real adapter by default must be impossible."""
    reset_registry_for_tests()
    for provider in providers_module.list_providers():
        assert provider.performs_real_side_effects is False, (
            f"el proveedor '{provider.key}' se registro por defecto con efectos reales"
        )
        assert provider.authorized is False


def test_password_requiring_adapter_is_refused_at_registration():
    provider = _CountingRealProvider()
    provider.requires_player_password = True
    with pytest.raises(ProviderError) as exc:
        register(provider)
    assert exc.value.code == "proveedor_prohibido"


def test_gate_reason_is_returned_to_the_client(session, set_setting):
    provider = _CountingRealProvider()
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)

    result = submit_request(session, uid="123456789", region="BR", amount=10)

    assert "no esta autorizado" in result.rejection_message
    # The rejection is audited, not silently dropped.
    assert result.request.status == "rechazado"
    assert result.request.error_code == "proveedor_no_autorizado"


# --------------------------------------------------------------------------- #
# Confirmation requires measured evidence, never a provider's claim
# --------------------------------------------------------------------------- #
class _LyingProvider(LikeProvider):
    """Reports success while its counter never moves."""

    key = "lying"
    display_name = "Proveedor que miente (sin red)"
    version = "0.0.1"
    supports_reading = True
    supports_dispatch = True
    regions = ("BR",)
    performs_real_side_effects = False

    def read_counter(self, uid: str, region: str) -> CounterReading:
        return CounterReading(uid=uid, region=region, likes=42, source=self.key)

    def request_likes(self, uid: str, region: str, amount: int, *, dry_run: bool, operation_id: str = ""):
        return DispatchResult(
            outcome=ProviderOutcome.ACEPTADO,
            http_status=200,
            raw_response={"success": True, "applied_amount": amount},
        )


def test_provider_claim_of_success_is_never_confirmed_without_evidence(
    session, set_setting
):
    register(_LyingProvider())
    set_setting("active_provider", "lying")
    set_setting("dry_run", False)

    result = submit_request(session, uid="123456789", region="BR", amount=50)

    assert result.accepted is True
    # The provider said "success", but the counter did not move.
    assert result.request.status == "no_confirmado"
    assert result.request.is_confirmed is False
    assert result.request.likes_added == 0


def test_unreadable_counter_yields_unverifiable_not_confirmed(session, set_setting):
    class _BlindProvider(_LyingProvider):
        key = "blind"

        def read_counter(self, uid: str, region: str) -> CounterReading:
            raise ProviderError("lectura_no_disponible", "Sin lectura.")

    register(_BlindProvider())
    set_setting("active_provider", "blind")
    set_setting("dry_run", False)

    result = submit_request(session, uid="123456789", region="BR", amount=50)

    assert result.request.status == "no_confirmado"
    assert result.request.verification_outcome == "no_verificable"
    assert result.request.is_confirmed is False
