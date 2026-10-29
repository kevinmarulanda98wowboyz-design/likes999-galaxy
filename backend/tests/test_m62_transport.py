"""M62 — Transport, security and dry-run tests.

Exercises the parts of the pipeline that touch the outside world *without*
touching it: HTTP status handling, timeouts, credential absence, dry-run and
secret redaction. Every network interaction uses a local fake client; no socket
is opened and no real provider is called.
"""

from __future__ import annotations

import pytest

from app.providers.gateway import ErrorClass, classify_error
from app.providers.template import (
    TemplateLikeProvider,
    classify_error_body,
    classify_transport_error,
)
from app.validation import redact, redact_text
from app.domain import ProviderOutcome

# --------------------------------------------------------------------------- #
# HTTP status handling
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("status", [401, 403])
def test_auth_failures_are_permanent(status):
    # An auth failure is a definite non-delivery: retrying cannot help.
    assert classify_error("no_autorizado", status) is ErrorClass.PERMANENTE


def test_rate_limit_is_safe_to_retry():
    # A 429 refuses the operation outright; nothing was dispatched.
    assert classify_error("cuota_excedida", 429) is ErrorClass.TRANSITORIO_SEGURO


def test_5xx_is_uncertain_never_auto_retried():
    assert classify_error("proveedor_error", 503) is ErrorClass.INCIERTO


def test_unknown_error_defaults_to_permanent():
    # An unfamiliar failure must not be assumed harmless.
    assert classify_error("algo_raro_desconocido") is ErrorClass.PERMANENTE


def test_http_200_with_error_body_is_an_explicit_rejection():
    code, message = classify_error_body({"success": False, "error": "AUTH_001"})
    assert code == "no_autorizado"
    assert message


def test_http_200_with_quota_body_is_quota():
    code, _ = classify_error_body({"ok": False, "error": "429 QUOTA exceeded"})
    assert code == "cuota_excedida"


def test_http_200_with_success_body_is_not_an_error():
    assert classify_error_body({"success": True, "likes": 10}) is None
    assert classify_error_body({"status": "success", "likes": 10}) is None


# --------------------------------------------------------------------------- #
# Timeouts and uncertain outcomes
# --------------------------------------------------------------------------- #
def test_timeout_classifies_as_uncertain():
    assert classify_transport_error(TimeoutError()) in {
        "timeout",
        "conexion_interrumpida",
        "proveedor_error",
    }
    assert classify_error("timeout") is ErrorClass.INCIERTO


def test_unconfigured_template_refuses_to_dispatch():
    from app.providers.base import ProviderError

    provider = TemplateLikeProvider()
    assert provider.configured is False
    with pytest.raises(ProviderError) as exc:
        provider.request_likes("100000001", "BR", 40, dry_run=False)
    assert exc.value.code == "proveedor_no_configurado"


def test_missing_credentials_keep_provider_unconfigured():
    provider = TemplateLikeProvider(base_url="https://example.invalid", read_path="/r")
    assert provider.configured is False  # no api_key, no dispatch_path


# --------------------------------------------------------------------------- #
# Dry-run
# --------------------------------------------------------------------------- #
def test_dry_run_never_touches_the_network():
    provider = TemplateLikeProvider()  # completely unconfigured
    result = provider.request_likes("100000001", "BR", 40, dry_run=True)
    assert result.outcome is ProviderOutcome.SIMULADO
    assert result.raw_response["dry_run"] is True
    assert result.reported_likes is None  # a simulation claims nothing


def test_template_forbids_player_passwords():
    assert TemplateLikeProvider.requires_player_password is False


def test_template_is_not_authorized_by_default():
    provider = TemplateLikeProvider()
    assert provider.authorized is False
    assert provider.authorization_reference == ""


# --------------------------------------------------------------------------- #
# Secret redaction
# --------------------------------------------------------------------------- #
def test_redact_hides_credential_fields():
    payload = {
        "uid": "100000001",
        "api_key": "super-secret-value",
        "Authorization": "Bearer abc123def456",
        "region": "BR",
    }
    cleaned = redact(payload)
    assert cleaned["uid"] == "100000001"
    assert cleaned["region"] == "BR"
    assert cleaned["api_key"] == "<redactado>"
    assert "abc123def456" not in str(cleaned)


def test_redact_text_hides_bearer_tokens():
    text = 'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.sig'
    cleaned = redact_text(text)
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in cleaned
    assert "<redactado>" in cleaned


def test_redact_text_caps_length():
    assert len(redact_text("x" * 10000, limit=100)) <= 100


def test_accidental_secret_in_error_body_is_redacted():
    body = '{"error": "invalid", "api_key": "leaked-value-here"}'
    cleaned = redact_text(body)
    assert "leaked-value-here" not in cleaned


# --------------------------------------------------------------------------- #
# No real endpoint is ever baked in
# --------------------------------------------------------------------------- #
def test_template_has_no_default_endpoints():
    provider = TemplateLikeProvider()
    assert provider.read_path == ""
    assert provider.dispatch_path == ""


def test_registry_does_not_include_the_template():
    from app.providers import list_providers

    keys = {p.key for p in list_providers()}
    assert "template" not in keys
