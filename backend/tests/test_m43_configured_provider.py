"""Mission 43: the real dispatch adapter is opt-in and fail-closed.

The template adapter exists so that, when a verifiable provider finally
appears, enabling it is a *configuration* step, not a code change. These tests
pin down the safety properties of that step:

* with nothing configured, the adapter builds to ``None``;
* a half-configured provider (missing any of URL/key/paths) builds nothing;
* a configured-but-unauthorized provider is *inert* (the dispatch gate refuses);
* an authorized provider is enabled, and its key never leaks into ``describe``.

The settings singleton is mutated in place (the same helper ``conftest`` uses),
never reloaded: reloading would create a second ``settings`` object and break
the identity every other module holds.

No test here performs a real request: the adapter is only *built* and *gated*.
The key used is an obvious placeholder, never a real credential.
"""

from __future__ import annotations

import pytest

from app.config import settings
from app.providers import (
    TemplateLikeProvider,
    build_configured_provider,
    dispatch_allowed,
)

_PLACEHOLDER = "placeholder-not-a-real-key"

_PROVIDER_FIELDS = (
    "provider_base_url",
    "provider_api_key",
    "provider_read_path",
    "provider_dispatch_path",
    "provider_regions",
    "provider_authorization_reference",
)


@pytest.fixture()
def configured():
    """Set the provider settings in place and restore them afterwards."""
    saved = {name: getattr(settings, name) for name in _PROVIDER_FIELDS}

    def _set(**values):
        for name in _PROVIDER_FIELDS:
            object.__setattr__(settings, name, values.get(name, ""))
        if "provider_regions" not in values:
            object.__setattr__(settings, "provider_regions", [])

    yield _set

    for name, value in saved.items():
        object.__setattr__(settings, name, value)


def test_nothing_configured_builds_nothing(configured):
    configured()
    assert build_configured_provider() is None


@pytest.mark.parametrize(
    "missing",
    [
        "provider_base_url",
        "provider_api_key",
        "provider_read_path",
        "provider_dispatch_path",
    ],
)
def test_half_configured_provider_is_not_built(configured, missing):
    full = {
        "provider_base_url": "https://provider.invalid",
        "provider_api_key": _PLACEHOLDER,
        "provider_read_path": "/check",
        "provider_dispatch_path": "/like",
    }
    full.pop(missing)
    configured(**full)

    assert build_configured_provider() is None


def test_configured_without_authorization_is_inert(configured):
    configured(
        provider_base_url="https://provider.invalid",
        provider_api_key=_PLACEHOLDER,
        provider_read_path="/check",
        provider_dispatch_path="/like",
    )

    provider = build_configured_provider()
    assert isinstance(provider, TemplateLikeProvider)
    assert provider.configured is True
    assert provider.authorized is False

    allowed, reason = dispatch_allowed(provider)
    assert allowed is False
    assert "no esta autorizado" in reason


def test_configured_with_authorization_is_enabled(configured):
    configured(
        provider_base_url="https://provider.invalid",
        provider_api_key=_PLACEHOLDER,
        provider_read_path="/check",
        provider_dispatch_path="/like",
        provider_authorization_reference="contrato-2026-10-29",
        provider_regions=["BR", "SAC", "US", "NA"],
    )

    provider = build_configured_provider()
    assert provider.authorized is True
    assert provider.authorization_reference == "contrato-2026-10-29"
    assert provider.regions == ("BR", "SAC", "US", "NA")
    assert dispatch_allowed(provider) == (True, "")


def test_api_key_never_appears_in_describe(configured):
    configured(
        provider_base_url="https://provider.invalid",
        provider_api_key=_PLACEHOLDER,
        provider_read_path="/check",
        provider_dispatch_path="/like",
    )

    provider = build_configured_provider()

    assert _PLACEHOLDER not in str(provider.describe())


# =========================================================================== #
# Configuration validation: an enabled real provider must be complete
# =========================================================================== #
def test_template_without_endpoints_is_a_configuration_problem():
    from app.config import Settings

    problems = Settings(active_provider="template").validate_for_environment()

    assert any("LIKES999_PROVIDER_BASE_URL" in p for p in problems)


def test_template_real_dispatch_without_reference_is_a_configuration_problem():
    from app.config import Settings

    settings_obj = Settings(
        active_provider="template",
        dry_run=False,
        provider_base_url="https://provider.invalid",
        provider_api_key=_PLACEHOLDER,
        provider_read_path="/check",
        provider_dispatch_path="/like",
    )

    problems = settings_obj.validate_for_environment()

    assert any("AUTHORIZATION_REFERENCE" in p for p in problems)


def test_default_simulated_dev_configuration_has_no_problems():
    from app.config import Settings

    assert Settings().validate_for_environment() == []

