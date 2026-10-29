"""Mission 43: the dispatch path must not read a 2xx error body as success.

A 2xx status only proves the *transport* succeeded. Providers in this
ecosystem answer some failures with ``200`` and a body such as
``{"success": false, "error": "AUTH_001"}`` or ``{"ok": false, "error": "Key
requerida"}``. If the dispatch path treats that as ``ACEPTADO`` it records a
confirmed-looking outcome for an operation the provider actually refused --
the exact failure mode this project forbids (the same class of bug Mission 40
fixed on the *profile* path).

These tests drive the *template* adapter against injected fake HTTP clients, so
no real network call is ever made and no real provider is enabled. They cover
the six response shapes the mission asks for: success, explicit rejection,
quota exceeded, timeout, 5xx, and ambiguous/error-body-200.
"""

from __future__ import annotations

import httpx
import pytest

from app.domain import ProviderOutcome
from app.providers.template import TemplateLikeProvider, classify_error_body


def _configured_provider(client) -> TemplateLikeProvider:
    """A template adapter wired to a fake client, endpoints filled in-shape."""
    return TemplateLikeProvider(
        base_url="https://provider.invalid",
        api_key="test-key-not-real",
        read_path="/info",
        dispatch_path="/like",
        authorized=True,
        authorization_reference="mission-43-test",
        client=client,
    )


class _JsonClient:
    def __init__(self, status: int, payload: dict):
        self._status = status
        self._payload = payload

    def get(self, *a, **k):
        return httpx.Response(self._status, json=self._payload)

    def post(self, *a, **k):
        return httpx.Response(self._status, json=self._payload)


class _TimeoutClient:
    def get(self, *a, **k):
        raise httpx.TimeoutException("simulated timeout")

    def post(self, *a, **k):
        raise httpx.TimeoutException("simulated timeout")


# =========================================================================== #
# 1. The pure detector
# =========================================================================== #
@pytest.mark.parametrize(
    "payload,expected_code",
    [
        ({"success": False, "error": "AUTH_001"}, "no_autorizado"),
        ({"ok": False, "error": "Key requerida"}, "no_autorizado"),
        ({"success": False, "code": "429", "message": "rate limit"}, "cuota_excedida"),
        ({"success": False, "error": "NOT_FOUND"}, "uid_invalido"),
        ({"success": False, "error": "algo raro"}, "proveedor_error"),
    ],
)
def test_error_envelope_is_detected(payload, expected_code):
    got = classify_error_body(payload)
    assert got is not None
    assert got[0] == expected_code


@pytest.mark.parametrize(
    "payload",
    [
        {"success": True, "likes_enviados": 220},
        {"ok": True, "apodo": "X"},
        {"status": "success"},
        {"likes_enviados": 220},
        {"apodo": "Pepe", "likes_antes": 1},
        {},
    ],
)
def test_success_shaped_bodies_are_not_error_envelopes(payload):
    assert classify_error_body(payload) is None


# =========================================================================== #
# 2. Success (2xx, genuine body) -> ACCEPTED, claim kept separate
# =========================================================================== #
def test_genuine_2xx_is_accepted_and_claim_is_not_a_measurement():
    provider = _configured_provider(
        _JsonClient(200, {"ok": True, "apodo": "Pepe", "likes_enviados": 220})
    )

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.outcome is ProviderOutcome.ACEPTADO
    assert result.reported_likes == 220  # a claim, never a measurement


# =========================================================================== #
# 3. A 2xx error body -> RECHAZADO, never ACCEPTED (the Mission 43 fix)
# =========================================================================== #
def test_2xx_error_body_is_rejected_not_accepted():
    provider = _configured_provider(
        _JsonClient(200, {"success": False, "error": "AUTH_001", "message": "invalid key"})
    )

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.outcome is ProviderOutcome.RECHAZADO
    assert result.outcome is not ProviderOutcome.ACEPTADO
    assert result.error_code == "no_autorizado"


def test_2xx_error_body_never_carries_a_reported_claim():
    provider = _configured_provider(
        _JsonClient(200, {"ok": False, "error": "Key requerida"})
    )

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.reported_likes is None
    assert result.provider_request_id == ""


# =========================================================================== #
# 4. Explicit rejection / quota (HTTP status driven)
# =========================================================================== #
def test_http_429_is_a_rejection_not_an_uncertain_error():
    provider = _configured_provider(_JsonClient(429, {"error": "rate limit"}))

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.outcome is ProviderOutcome.RECHAZADO
    assert result.error_code == "cuota_excedida"


def test_http_401_is_an_error_not_an_acceptance():
    provider = _configured_provider(_JsonClient(401, {"error": "unauthorized"}))

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.outcome is ProviderOutcome.ERROR
    assert result.error_code == "no_autorizado"


# =========================================================================== #
# 5. Timeout and 5xx -> ERROR (classified uncertain upstream, never success)
# =========================================================================== #
def test_timeout_is_an_error_never_a_success():
    provider = _configured_provider(_TimeoutClient())

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.outcome is ProviderOutcome.ERROR
    assert result.error_code == "timeout"
    assert result.outcome is not ProviderOutcome.ACEPTADO


def test_5xx_is_an_error_never_a_success():
    provider = _configured_provider(_JsonClient(502, {"error": "bad gateway"}))

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.outcome is ProviderOutcome.ERROR
    assert result.http_status == 502


# =========================================================================== #
# 6. The secret never leaks into the stored raw response
# =========================================================================== #
def test_api_key_never_appears_in_the_raw_response():
    provider = _configured_provider(
        _JsonClient(200, {"success": False, "error": "AUTH_001"})
    )

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert "test-key-not-real" not in str(result.raw_response)
