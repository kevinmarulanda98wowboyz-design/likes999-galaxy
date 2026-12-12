import asyncio
from pathlib import Path

from app.providers.likesff import SendResult
from app.providers.tier_registry import TierRegistry, build_entries, load_specs
from app.wire.adapters.tier_b import LikesFFAdapter


def test_config_has_tier_b_and_tier_c():
    specs = {spec.name: spec for spec in load_specs(Path("config/providers.yaml"))}
    for name in ("limitelike", "likesff", "likeff", "likesffx"):
        assert specs[name].tier == "B"
        assert specs[name].authorized is True
        assert specs[name].authorization_reference.startswith("docs/wire/evidence/")
    assert specs["hyperlikesff"].tier == "C"
    assert specs["hyperlikesff"].authorized is False


def test_tier_b_requires_credentials_and_independent_measure():
    entries = {
        entry.spec.name: entry
        for entry in build_entries(env={}, measure=lambda uid, region: 1)
    }
    assert not entries["likesff"].ready
    assert "LIKESFF_REFRESH_TOKEN" in entries["likesff"].missing
    assert not entries["limitelike"].ready
    assert "LIMITELIKE_CODE" in entries["limitelike"].missing
    assert not entries["likesffx"].ready
    assert "LIKESFFX_TURNSTILE_TOKEN" in entries["likesffx"].missing


def test_tier_b_ready_with_credentials_and_measure():
    entries = {
        entry.spec.name: entry
        for entry in build_entries(
            env={
                "LIKESFF_REFRESH_TOKEN": "refresh-no-real",
                "LIKESFF_WEB_API_KEY": "key-no-real",
                "LIMITELIKE_CODE": "code-no-real",
            },
            measure=lambda uid, region: 1,
        )
    }
    assert entries["likesff"].ready
    assert entries["limitelike"].ready
    assert entries["likesff"].adapter.authorization_reference.endswith("README.md")
    assert entries["limitelike"].adapter.authorization_reference.endswith("README.md")


def test_ready_provider_names_reflects_rule_86():
    registry = TierRegistry.from_config(env={}, measure=None)
    names = registry.ready_provider_names()
    assert names == ["limitelike", "likesff", "likeff", "likesffx"]
    assert "hyperlikesff" not in names
    # Doctrina no equivale a credenciales: el despacho sigue cerrado.
    assert registry.ready_adapters() == []


def test_tier_c_is_never_ready_and_likeff_has_no_adapter():
    entries = {
        entry.spec.name: entry
        for entry in build_entries(env={}, measure=lambda uid, region: 1)
    }
    assert not entries["hyperlikesff"].ready
    assert "tier_c" in entries["hyperlikesff"].missing
    assert not entries["likeff"].ready
    assert "adaptador_no_implementado" in entries["likeff"].missing


def test_empty_registry_fails_closed_without_network():
    registry = TierRegistry.from_config(env={}, measure=lambda uid, region: 1)
    result = registry.route("449151906", "US")
    assert result["status"] == "sin_adaptador"
    assert result["attempts"] == []


def test_likesff_adapter_maps_measured_delta():
    class FakeProvider:
        def is_ready(self):
            return True

        async def send(self, uid, region, *, measure=None):
            return SendResult("ok", likes_before=10, likes_after=20, reported=10)

    adapter = LikesFFAdapter("refresh", "key", lambda uid, region: 1)
    adapter._provider = FakeProvider()
    result = adapter.send("449151906", "US", operation_id="op-test")
    assert result.status == "ok"
    assert result.measured == 10
    assert result.evidence_ref == "op-test"


def test_likesff_adapter_without_measure_is_not_healthy():
    adapter = LikesFFAdapter("refresh", "key", None)
    assert adapter.health() is False
