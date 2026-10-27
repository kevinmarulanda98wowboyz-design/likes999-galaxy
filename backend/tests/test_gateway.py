"""Tests for the PROVIDER GATEWAY.

Every test here asserts a *refusal*. The gateway exists to say no safely, so a
green suite means an unknown region, an unpublished price or an uncertain error
cannot slip through.
"""

from __future__ import annotations

import pytest

from app.providers.capabilities import (
    NO_CAPABILITIES,
    Capability,
    Package,
    ProviderCapabilities,
)
from app.providers.gateway import (
    ErrorClass,
    can_confirm,
    check_capability,
    check_region,
    check_retry,
    check_status_query,
    classify_error,
    estimate_cost,
)

#: A provider that declares everything, for happy-path checks.
FULL = ProviderCapabilities(
    capabilities=frozenset(Capability),
    regions=("BR", "SAC"),
    packages=(
        Package(code="p100", likes=100, price_minor=500, currency="BRL"),
        Package(code="p1000", likes=1000, price_minor=4000, currency="BRL"),
    ),
)


# --------------------------------------------------------------------------- #
# Scenario: nothing is compatible by default
# --------------------------------------------------------------------------- #
def test_empty_capabilities_supports_nothing():
    assert NO_CAPABILITIES.supports(Capability.DISPATCH) is False
    assert NO_CAPABILITIES.supports_region("BR") is False
    assert NO_CAPABILITIES.normalized_regions() == ()


def test_undeclared_capability_is_refused():
    decision = check_capability(NO_CAPABILITIES, Capability.DISPATCH)
    assert decision.allowed is False
    assert decision.code == "capacidad_no_declarada"


def test_declared_capability_is_allowed():
    assert check_capability(FULL, Capability.DISPATCH).allowed is True


# --------------------------------------------------------------------------- #
# Scenario 7: unsupported region
# --------------------------------------------------------------------------- #
def test_undeclared_region_is_refused():
    decision = check_region(FULL, "US")
    assert decision.allowed is False
    assert decision.code == "region_no_soportada"
    assert "US" in decision.reason


def test_provider_with_no_regions_refuses_every_region():
    decision = check_region(NO_CAPABILITIES, "BR")
    assert decision.allowed is False
    assert decision.code == "region_no_declarada"


def test_declared_region_is_allowed_and_case_insensitive():
    assert check_region(FULL, "br").allowed is True


# --------------------------------------------------------------------------- #
# Scenario 16: unpublished price
# --------------------------------------------------------------------------- #
def test_unpublished_price_yields_unknown_cost():
    caps = ProviderCapabilities(
        capabilities=frozenset({Capability.COST_ESTIMATE, Capability.PACKAGE_CATALOG}),
        regions=("BR",),
        packages=(Package(code="hidden", likes=1000, price_minor=None),),
    )
    estimate = estimate_cost(caps, 500)
    assert estimate.known is False
    assert "no publica precio" in estimate.detail


def test_published_price_yields_a_known_cost():
    estimate = estimate_cost(FULL, 500)
    assert estimate.known is True
    assert estimate.package_code == "p1000"
    assert estimate.price_minor == 4000


def test_cost_without_capability_is_unknown_not_free():
    estimate = estimate_cost(NO_CAPABILITIES, 100)
    assert estimate.known is False
    assert estimate.price_minor is None


# --------------------------------------------------------------------------- #
# Error classification
# --------------------------------------------------------------------------- #
def test_timeout_is_uncertain():
    assert classify_error("timeout") is ErrorClass.INCIERTO


def test_unknown_code_defaults_to_permanent_not_harmless():
    assert classify_error("algo_nunca_visto") is ErrorClass.PERMANENTE


def test_429_is_safe_to_retry_because_nothing_was_dispatched():
    assert classify_error("", 429) is ErrorClass.TRANSITORIO_SEGURO


def test_5xx_is_uncertain_because_the_effect_may_have_landed():
    assert classify_error("", 503) is ErrorClass.INCIERTO


# --------------------------------------------------------------------------- #
# Scenario 14/15: retry policy
# --------------------------------------------------------------------------- #
def test_uncertain_result_is_never_retried_automatically():
    decision = check_retry(FULL, ErrorClass.INCIERTO)
    assert decision.allowed is False
    assert decision.code == "reintento_inseguro"
    assert decision.requires_status_check is True


def test_permanent_error_is_not_retried():
    decision = check_retry(FULL, ErrorClass.PERMANENTE)
    assert decision.allowed is False
    assert decision.code == "reintento_inutil"


def test_safe_retry_requires_idempotency():
    caps = ProviderCapabilities(
        capabilities=frozenset({Capability.DISPATCH}), regions=("BR",)
    )
    decision = check_retry(caps, ErrorClass.TRANSITORIO_SEGURO, attempts=0, max_attempts=2)
    assert decision.allowed is False
    assert decision.code == "sin_idempotencia"
    assert decision.requires_status_check is True


def test_safe_retry_allowed_when_idempotent_and_attempts_remain():
    decision = check_retry(FULL, ErrorClass.TRANSITORIO_SEGURO, attempts=0, max_attempts=2)
    assert decision.allowed is True


def test_retry_refused_once_attempts_exhausted():
    decision = check_retry(FULL, ErrorClass.TRANSITORIO_SEGURO, attempts=2, max_attempts=2)
    assert decision.allowed is False
    assert decision.code == "reintentos_agotados"


def test_status_query_refused_when_not_declared():
    caps = ProviderCapabilities(
        capabilities=frozenset({Capability.DISPATCH}), regions=("BR",)
    )
    assert check_status_query(caps).allowed is False
    assert check_status_query(FULL).allowed is True


# --------------------------------------------------------------------------- #
# Confirmation capability
# --------------------------------------------------------------------------- #
def test_provider_without_independent_verification_can_never_confirm():
    caps = ProviderCapabilities(
        capabilities=frozenset({Capability.DISPATCH, Capability.READ_COUNTER}),
        regions=("BR",),
    )
    decision = can_confirm(caps)
    assert decision.allowed is False
    assert decision.code == "capacidad_no_declarada"


def test_provider_with_independent_verification_may_confirm():
    assert can_confirm(FULL).allowed is True


def test_capabilities_serialisation_lists_regions_and_packages():
    payload = FULL.to_dict()
    assert "BR" in payload["regions"]
    assert payload["packages"][0]["price_known"] is True
    assert "dispatch" in payload["capabilities"]
