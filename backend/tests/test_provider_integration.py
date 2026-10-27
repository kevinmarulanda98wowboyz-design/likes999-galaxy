"""Tests for the Phase 3 provider integration contract.

The point of these tests is that the *gate*, not the adapter, decides whether a
real side effect may happen. A future adapter author cannot enable real sending
by accident: they must flip ``authorized`` and name the authorization, and even
then the pipeline still refuses while dry-run is on.

No test performs a real network call. The template adapter is exercised against
an injected fake client.
"""

from __future__ import annotations

import pytest

from app import providers as providers_module
from app.domain import ProviderOutcome
from app.providers import (
    ProviderError,
    SimulatedProvider,
    TemplateLikeProvider,
    dispatch_allowed,
    register,
    reset_registry_for_tests,
)
from app.service import submit_request


# --------------------------------------------------------------------------- #
# dispatch_allowed: the gate itself
# --------------------------------------------------------------------------- #
def test_simulated_provider_is_allowed_because_it_has_no_real_side_effect():
    allowed, reason = dispatch_allowed(SimulatedProvider())
    assert allowed is True
    assert reason == ""


def test_unauthorized_real_provider_is_refused():
    provider = TemplateLikeProvider()
    assert provider.performs_real_side_effects is True
    assert provider.authorized is False
    allowed, reason = dispatch_allowed(provider)
    assert allowed is False
    assert "no esta autorizado" in reason


def test_authorized_but_reference_less_provider_is_refused():
    provider = TemplateLikeProvider(authorized=True, authorization_reference="")
    allowed, reason = dispatch_allowed(provider)
    assert allowed is False
    assert "referencia" in reason


def test_authorized_provider_with_reference_is_allowed():
    provider = TemplateLikeProvider(
        authorized=True, authorization_reference="https://contract.example.invalid/42"
    )
    allowed, reason = dispatch_allowed(provider)
    assert allowed is True
    assert reason == ""


# --------------------------------------------------------------------------- #
# Registry refusals
# --------------------------------------------------------------------------- #
def test_registry_rejects_password_requiring_provider():
    provider = TemplateLikeProvider()
    provider.requires_player_password = True
    with pytest.raises(ProviderError) as exc:
        register(provider)
    assert exc.value.code == "proveedor_prohibido"


def test_registry_rejects_authorized_without_reference():
    provider = TemplateLikeProvider(authorized=True, authorization_reference="")
    with pytest.raises(ProviderError) as exc:
        register(provider)
    assert exc.value.code == "autorizacion_sin_referencia"


def test_template_is_not_in_the_default_registry():
    """An empty-endpoint template must never show up as an available provider."""
    reset_registry_for_tests()
    keys = {p.key for p in providers_module.list_providers()}
    assert keys == {"simulated"}


# --------------------------------------------------------------------------- #
# Service-level enforcement
# --------------------------------------------------------------------------- #
def _activate(provider, set_setting):
    register(provider)
    set_setting("active_provider", provider.key)


def test_real_dispatch_is_refused_when_provider_unauthorized(session, set_setting):
    _activate(TemplateLikeProvider(), set_setting)
    set_setting("dry_run", False)
    result = submit_request(session, uid="123456789", region="BR", amount=10)
    assert result.accepted is False
    assert result.rejection_code == "proveedor_no_autorizado"


def test_dry_run_bypasses_gate_and_never_contacts_network(session, set_setting):
    """In dry-run the template must not even try to configure a transport."""
    provider = TemplateLikeProvider()
    _activate(provider, set_setting)
    set_setting("dry_run", True)
    result = submit_request(session, uid="123456789", region="BR", amount=10)
    assert result.accepted is True
    assert result.request.status == "simulado"


def test_unconfigured_template_raises_on_real_read():
    provider = TemplateLikeProvider()
    with pytest.raises(ProviderError) as exc:
        provider.read_counter("123456789", "BR")
    assert exc.value.code == "proveedor_no_configurado"


# --------------------------------------------------------------------------- #
# Template adapter against a local fake client (no network)
# --------------------------------------------------------------------------- #
class _FakeResponse:
    def __init__(self, status_code: int, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _FakeClient:
    def __init__(self, get_response=None, post_response=None, error=None):
        self._get_response = get_response
        self._post_response = post_response
        self._error = error
        self.calls: list[dict] = []

    def get(self, url, *, headers=None, params=None, timeout=None):
        self.calls.append({"method": "GET", "url": url, "params": params})
        if self._error is not None:
            raise self._error
        return self._get_response

    def post(self, url, *, headers=None, json=None, timeout=None):
        self.calls.append({"method": "POST", "url": url, "json": json})
        if self._error is not None:
            raise self._error
        return self._post_response


def _configured_template(client):
    return TemplateLikeProvider(
        base_url="https://provider.example.invalid",
        api_key="test-key-not-real",
        read_path="/counter",
        dispatch_path="/likes",
        client=client,
    )


def test_template_reads_counter_with_uid_and_region_only():
    client = _FakeClient(get_response=_FakeResponse(200, {"likes": 321}))
    reading = _configured_template(client).read_counter("123456789", "BR")
    assert reading.likes == 321
    call = client.calls[0]
    assert call["method"] == "GET"
    assert call["params"] == {"uid": "123456789", "region": "BR"}


def test_template_2xx_is_accepted_not_confirmed():
    """A 2xx must map to ACEPTADO; only verification may yield CONFIRMADO."""
    client = _FakeClient(post_response=_FakeResponse(200, {"ok": True}))
    result = _configured_template(client).request_likes("123456789", "BR", 50, dry_run=False)
    assert result.outcome is ProviderOutcome.ACEPTADO
    assert result.http_status == 200


def test_template_429_is_rejected():
    client = _FakeClient(post_response=_FakeResponse(429, {}))
    result = _configured_template(client).request_likes("123456789", "BR", 50, dry_run=False)
    assert result.outcome is ProviderOutcome.RECHAZADO
    assert result.error_code == "cuota_excedida"


def test_template_401_is_error():
    client = _FakeClient(post_response=_FakeResponse(401, {}))
    result = _configured_template(client).request_likes("123456789", "BR", 50, dry_run=False)
    assert result.outcome is ProviderOutcome.ERROR
    assert result.error_code == "no_autorizado"


def test_template_dry_run_makes_no_request():
    client = _FakeClient(post_response=_FakeResponse(200, {}))
    result = _configured_template(client).request_likes("123456789", "BR", 50, dry_run=True)
    assert result.outcome is ProviderOutcome.SIMULADO
    assert client.calls == []


def test_template_api_key_never_appears_in_raw_response():
    client = _FakeClient(post_response=_FakeResponse(200, {"ok": True}))
    result = _configured_template(client).request_likes("123456789", "BR", 50, dry_run=False)
    assert "test-key-not-real" not in str(result.raw_response)


def test_template_rejects_non_integer_counter():
    client = _FakeClient(get_response=_FakeResponse(200, {"likes": "muchos"}))
    with pytest.raises(ProviderError) as exc:
        _configured_template(client).read_counter("123456789", "BR")
    assert exc.value.code == "contador_ilegible"


# --------------------------------------------------------------------------- #
# Schema exposure
# --------------------------------------------------------------------------- #
def test_providers_endpoint_exposes_authorization_flags(temp_db, set_setting, api_keys):
    from fastapi.testclient import TestClient

    from app import main

    set_setting("dry_run", True)
    reset_registry_for_tests()
    with TestClient(main.app) as client:
        keys = api_keys()
        r = client.get("/api/providers", headers={"X-API-Key": keys["viewer"]})
    assert r.status_code == 200
    entry = r.json()[0]
    assert entry["key"] == "simulated"
    assert entry["authorized"] is False
    assert entry["performs_real_side_effects"] is False
    assert entry["requires_player_password"] is False
