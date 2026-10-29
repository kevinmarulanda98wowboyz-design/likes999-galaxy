"""Mission 38/39: transport-failure classification for a real dispatch.

These tests exercise the *template* adapter (the skeleton a future real
provider would be built on) against an injected fake HTTP client, so no real
network call is ever made. They pin down one behaviour the pipeline depends on:
a transport-level failure during a real dispatch must be reported as an
*uncertain* outcome, never raised as an unhandled exception, never treated as a
safe retry, and never mistaken for a confirmed success or rejection.

Nothing here enables a real provider: the adapter is constructed explicitly,
``authorized`` is set only to get past the configuration check, and no request
leaves the process because the client is a stub.
"""

from __future__ import annotations

import httpx
import pytest

from app.domain import ProviderOutcome
from app.providers.base import ProviderError
from app.providers.gateway import ErrorClass, classify_error
from app.providers.template import TemplateLikeProvider


def _configured_provider(client) -> TemplateLikeProvider:
    """A template adapter wired to a fake client, endpoints filled in-shape."""
    return TemplateLikeProvider(
        base_url="https://provider.invalid",
        api_key="test-key-not-real",
        read_path="/info",
        dispatch_path="/like",
        authorized=True,
        authorization_reference="mission-39-test",
        client=client,
    )


class _TimeoutClient:
    def get(self, *a, **k):
        raise httpx.TimeoutException("simulated timeout")

    def post(self, *a, **k):
        raise httpx.TimeoutException("simulated timeout")


class _ConnectErrorClient:
    def get(self, *a, **k):
        raise httpx.ConnectError("simulated connection drop")

    def post(self, *a, **k):
        raise httpx.ConnectError("simulated connection drop")


class _MalformedJsonClient:
    def get(self, *a, **k):
        return httpx.Response(200, text="<html>not json</html>")

    def post(self, *a, **k):
        return httpx.Response(200, text="<html>not json</html>")


def test_dispatch_transport_timeout_is_uncertain_not_success():
    """A timeout during dispatch must be an uncertain ERROR, never a success."""
    provider = _configured_provider(_TimeoutClient())

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.outcome is ProviderOutcome.ERROR
    assert result.error_code == "timeout"
    assert result.http_status is None
    # The gateway must classify it as uncertain: never auto-retried.
    assert classify_error(result.error_code) is ErrorClass.INCIERTO


def test_dispatch_transport_connect_error_is_uncertain_not_success():
    """A dropped connection is equally uncertain and must not be a clean failure."""
    provider = _configured_provider(_ConnectErrorClient())

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.outcome is ProviderOutcome.ERROR
    assert result.error_code == "conexion_interrumpida"
    assert result.http_status is None
    assert classify_error(result.error_code) is ErrorClass.INCIERTO


def test_dispatch_transport_error_never_claims_likes():
    """An uncertain dispatch must not carry a claim of delivered likes."""
    provider = _configured_provider(_TimeoutClient())

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert result.reported_likes is None
    assert result.provider_request_id == ""


def test_dispatch_transport_error_keeps_secrets_out_of_the_audit():
    """The raw audit record must not leak the API key."""
    provider = _configured_provider(_TimeoutClient())

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    assert "test-key-not-real" not in str(result.raw_response)


def test_read_counter_transport_error_raises_a_classified_provider_error():
    """A failed read must raise a classified error, not an unhandled exception."""
    provider = _configured_provider(_TimeoutClient())

    with pytest.raises(ProviderError) as exc:
        provider.read_counter("123456789", "BR")

    assert exc.value.code == "timeout"


def test_dispatch_malformed_json_is_not_a_confirmed_success():
    """A 2xx with a non-JSON body is accepted-in-shape but carries no claim."""
    provider = _configured_provider(_MalformedJsonClient())

    result = provider.request_likes("123456789", "BR", 100, dry_run=False)

    # Tolerated as an accepted-but-unclaimed operation; never a measured result.
    assert result.outcome is ProviderOutcome.ACEPTADO
    assert result.reported_likes is None
