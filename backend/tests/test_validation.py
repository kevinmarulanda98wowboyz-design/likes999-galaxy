"""Validation and redaction tests."""

from __future__ import annotations

import pytest

from app.domain import MAX_LIKES_PER_REQUEST
from app.validation import (
    ValidationError,
    normalize_amount,
    normalize_profile_region_optional,
    normalize_region,
    normalize_uid,
    redact,
    redact_text,
)


class TestNormalizeUid:
    def test_accepts_digit_string(self):
        assert normalize_uid("123456789") == "123456789"

    def test_accepts_int(self):
        assert normalize_uid(987654321) == "987654321"

    def test_strips_leading_zeros_for_stable_dedup(self):
        assert normalize_uid("000123456") == "123456"

    def test_strips_surrounding_whitespace(self):
        assert normalize_uid("  123456  ") == "123456"

    @pytest.mark.parametrize("bad", ["", "   ", "abc123", "12 34", "1234-56", "user@x.com"])
    def test_rejects_non_numeric(self, bad):
        with pytest.raises(ValidationError):
            normalize_uid(bad)

    def test_rejects_none(self):
        with pytest.raises(ValidationError) as exc:
            normalize_uid(None)
        assert exc.value.code == "uid_requerido"

    def test_rejects_bool(self):
        with pytest.raises(ValidationError):
            normalize_uid(True)

    def test_rejects_too_short(self):
        with pytest.raises(ValidationError) as exc:
            normalize_uid("123")
        assert exc.value.code == "uid_longitud_invalida"

    def test_rejects_too_long(self):
        with pytest.raises(ValidationError) as exc:
            normalize_uid("1" * 20)
        assert exc.value.code == "uid_longitud_invalida"

    def test_rejects_credential_smuggling(self):
        with pytest.raises(ValidationError):
            normalize_uid("password123")


class TestNormalizeRegion:
    @pytest.mark.parametrize("region", ["BR", "SAC", "US", "NA"])
    def test_accepts_allowed(self, region):
        assert normalize_region(region) == region

    def test_lowercase_is_upcased(self):
        assert normalize_region("br") == "BR"

    def test_rejects_unknown(self):
        with pytest.raises(ValidationError) as exc:
            normalize_region("XX")
        assert exc.value.code == "region_no_soportada"

    def test_rejects_empty(self):
        with pytest.raises(ValidationError):
            normalize_region("")


class TestNormalizeProfileRegion:
    @pytest.mark.parametrize("raw", ["LATAM", "latam", "LATAM Sur", "LATAM Norte"])
    def test_group_label_is_left_to_auto_detection(self, raw):
        assert normalize_profile_region_optional(raw) == ""

    @pytest.mark.parametrize("raw", ["EEUU", "EE.UU.", "EE. UU.", "USA"])
    def test_us_alias_maps_to_us(self, raw):
        assert normalize_profile_region_optional(raw) == "US"

    def test_concrete_region_is_preserved(self):
        assert normalize_profile_region_optional("br") == "BR"

    def test_blank_is_allowed(self):
        assert normalize_profile_region_optional("") == ""

    def test_unknown_region_is_rejected(self):
        with pytest.raises(ValidationError):
            normalize_profile_region_optional("XX")


class TestNormalizeAmount:
    def test_defaults_zero(self):
        assert normalize_amount(None) == 0

    def test_accepts_positive(self):
        assert normalize_amount(100) == 100

    def test_accepts_the_top_of_the_range(self):
        """El plan Elite pide 6.000 al dia; el tope por solicitud lo cubre."""
        assert MAX_LIKES_PER_REQUEST == 6000
        assert normalize_amount(MAX_LIKES_PER_REQUEST) == 6000

    def test_rejects_negative(self):
        with pytest.raises(ValidationError):
            normalize_amount(-1)

    def test_rejects_excessive(self):
        with pytest.raises(ValidationError) as exc:
            normalize_amount(MAX_LIKES_PER_REQUEST + 1)
        assert exc.value.code == "cantidad_excesiva"

    def test_rejects_non_numeric(self):
        with pytest.raises(ValidationError):
            normalize_amount("many")


class TestRedaction:
    def test_redacts_sensitive_keys(self):
        payload = {
            "uid": "123456",
            "password": "hunter2",
            "api_key": "abcdef",
            "nested": {"authorization": "Bearer xyz"},
        }
        out = redact(payload)
        assert out["uid"] == "123456"
        assert out["password"] == "<redactado>"
        assert out["api_key"] == "<redactado>"
        assert out["nested"]["authorization"] == "<redactado>"

    def test_redacts_long_opaque_tokens_in_strings(self):
        token = "a" * 40
        out = redact({"note": f"token={token}"})
        assert token not in out["note"]

    def test_redacts_text_blob(self):
        text = 'error: {"password": "s3cr3t", "token": "' + "b" * 40 + '"}'
        cleaned = redact_text(text)
        assert "s3cr3t" not in cleaned
        assert "b" * 40 not in cleaned

    def test_redact_text_caps_length(self):
        text = "fallo de red " * 500
        assert len(redact_text(text, limit=100)) == 100

    def test_redact_text_hides_whole_long_opaque_blob(self):
        # A 5000-char alphanumeric run is indistinguishable from a token, so it
        # is redacted entirely rather than truncated and leaked.
        assert redact_text("x" * 5000, limit=100) == "<redactado>"
