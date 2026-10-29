"""M58 — integration readiness tests.

They pin the exact split between *technical* prerequisites (we can satisfy) and
*authorization* prerequisites (only an external party can grant), and prove that
readiness never claims a real dispatch is possible while dry-run is on.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.integration_readiness import (
    KIND_AUTORIZACION,
    KIND_TECNICO,
    IntegrationReadiness,
    Requirement,
    assess_readiness,
)


@dataclass
class FakeSettings:
    active_provider: str = "simulated"
    dry_run: bool = True
    provider_base_url: str = ""
    provider_api_key: str = ""
    provider_read_path: str = ""
    provider_dispatch_path: str = ""
    provider_regions: list[str] = field(default_factory=list)
    provider_authorization_reference: str = ""


@dataclass
class FakeProvider:
    requires_player_password: bool = False
    authorized: bool = False
    authorization_reference: str = ""


# --------------------------------------------------------------------------- #
# Defaults: nothing configured
# --------------------------------------------------------------------------- #
def test_default_state_is_blocked_on_both_kinds():
    r = assess_readiness(settings=FakeSettings(), provider=FakeProvider())
    assert r.ready_for_real_dispatch is False
    assert {x.key for x in r.technical_missing} >= {"base_url", "read_path", "dispatch_path"}
    assert {x.key for x in r.authorization_missing} == {"api_key", "authorization_reference"}


def test_blocking_reason_names_authorization_first():
    r = assess_readiness(settings=FakeSettings(), provider=FakeProvider())
    assert "AUTORIZACION" in r.blocking_reason


# --------------------------------------------------------------------------- #
# Technical prerequisites satisfied, authorization still missing
# --------------------------------------------------------------------------- #
def test_technical_complete_but_authorization_missing():
    s = FakeSettings(
        active_provider="template",
        provider_base_url="https://provider.example.invalid",
        provider_read_path="/api/check",
        provider_dispatch_path="/api/like",
        provider_regions=["BR"],
    )
    r = assess_readiness(settings=s, provider=FakeProvider())
    assert r.technical_missing == []
    assert {x.key for x in r.authorization_missing} == {"api_key", "authorization_reference"}
    assert "AUTORIZACION" in r.blocking_reason
    assert r.ready_for_real_dispatch is False


# --------------------------------------------------------------------------- #
# Everything present, but dry-run still on
# --------------------------------------------------------------------------- #
def test_fully_configured_still_not_ready_while_dry_run():
    s = FakeSettings(
        active_provider="template",
        dry_run=True,
        provider_base_url="https://provider.example.invalid",
        provider_api_key="key-from-env",
        provider_read_path="/api/check",
        provider_dispatch_path="/api/like",
        provider_regions=["BR"],
        provider_authorization_reference="contract-2026-001",
    )
    p = FakeProvider(authorized=True, authorization_reference="contract-2026-001")
    r = assess_readiness(settings=s, provider=p)
    assert r.technical_missing == [] and r.authorization_missing == []
    assert r.ready_for_real_dispatch is False
    assert "DRY_RUN" in r.blocking_reason


def test_ready_only_when_everything_present_and_dry_run_lifted():
    s = FakeSettings(
        active_provider="template",
        dry_run=False,
        provider_base_url="https://provider.example.invalid",
        provider_api_key="key-from-env",
        provider_read_path="/api/check",
        provider_dispatch_path="/api/like",
        provider_regions=["BR", "SAC"],
        provider_authorization_reference="contract-2026-001",
    )
    p = FakeProvider(authorized=True, authorization_reference="contract-2026-001")
    r = assess_readiness(settings=s, provider=p)
    assert r.ready_for_real_dispatch is True
    assert r.blocking_reason == "Sin bloqueos detectados."


# --------------------------------------------------------------------------- #
# A provider that wants the player's password is a technical veto
# --------------------------------------------------------------------------- #
def test_password_requiring_provider_is_a_technical_veto():
    s = FakeSettings(
        active_provider="template",
        provider_base_url="https://provider.example.invalid",
        provider_api_key="k",
        provider_read_path="/api/check",
        provider_dispatch_path="/api/like",
        provider_regions=["BR"],
    )
    r = assess_readiness(settings=s, provider=FakeProvider(requires_player_password=True))
    assert "auth_mode_uid_only" in {x.key for x in r.technical_missing}


# --------------------------------------------------------------------------- #
# Shape / honesty
# --------------------------------------------------------------------------- #
def test_to_dict_is_serialisable_and_typed():
    r = assess_readiness(settings=FakeSettings(), provider=FakeProvider())
    payload = r.to_dict()
    assert payload["ready_for_real_dispatch"] is False
    kinds = {req["kind"] for req in payload["requirements"]}
    assert kinds == {KIND_TECNICO, KIND_AUTORIZACION}


def test_no_io_and_no_enabling():
    import ast
    import inspect

    import app.integration_readiness as mod

    tree = ast.parse(inspect.getsource(mod))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & {"socket", "requests", "httpx", "urllib", "http", "aiohttp"})


def test_requirement_dataclass_fields():
    req = Requirement("base_url", KIND_TECNICO, False, "detalle", "ENV")
    assert req.to_dict()["satisfied"] is False
    assert isinstance(IntegrationReadiness(provider="x", configured=False, authorized=False, dry_run=True), IntegrationReadiness)


def test_default_path_uses_real_settings_and_registry():
    """Regression: the no-injection path must resolve settings and the registry.

    Both defaults are only reachable without injecting ``settings``/``provider``;
    a broken import there would slip past every injected test.
    """
    r = assess_readiness()
    assert r.provider  # resolved from real settings
    assert r.ready_for_real_dispatch is False
    assert r.authorization_missing  # api_key / authorization_reference still missing

