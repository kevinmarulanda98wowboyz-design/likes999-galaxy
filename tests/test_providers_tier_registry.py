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
        assert specs[name].raw["medidor"] == "garena"
    assert specs["hyperlikesff"].tier == "C"
    assert specs["hyperlikesff"].authorized is False


def test_tier_b_requires_credentials_and_garena_meter():
    entries = {
        entry.spec.name: entry
        for entry in build_entries(env={}, measure=lambda uid, region: 1)
    }
    assert not entries["likesff"].ready
    assert "LIKESFF_REFRESH_TOKEN" in entries["likesff"].missing
    assert not entries["limitelike"].ready
    assert "LIMITELIKE_CODE" in entries["limitelike"].missing
    assert not entries["likesffx"].ready
    assert "LIKESFFX_SUPABASE_ANON_KEY" in entries["likesffx"].missing
    assert "LIKESFFX_REFRESH_TOKEN" in entries["likesffx"].missing
    # El Turnstile ya no es una credencial de arranque: lo aporta el navegador.
    assert "LIKESFFX_TURNSTILE_TOKEN" not in entries["likesffx"].missing

    credentials_only = {
        entry.spec.name: entry
        for entry in build_entries(
            env={
                "LIKESFF_REFRESH_TOKEN": "refresh-no-real",
                "LIKESFF_WEB_API_KEY": "key-no-real",
                "LIMITELIKE_CODE": "code-no-real",
                "LIKESFF_LIKEOFF_ANON": "anon-no-real",
            },
            measure=lambda uid, region: 1,
        )
    }
    assert "medidor_garena" in credentials_only["likesff"].missing
    assert "medidor_garena" in credentials_only["limitelike"].missing


def test_tier_b_ready_with_credentials_and_measure():
    entries = {
        entry.spec.name: entry
        for entry in build_entries(
            env={
                "LIKESFF_REFRESH_TOKEN": "refresh-no-real",
                "LIKESFF_WEB_API_KEY": "key-no-real",
                "LIMITELIKE_CODE": "code-no-real",
                "LIKESFF_LIKEOFF_ANON": "anon-no-real",
                "GARENA_MAIN_KEY": "00" * 16,
                "GARENA_MAIN_IV": "11" * 16,
            },
            measure=lambda uid, region: 1,
        )
    }
    assert entries["likesff"].ready
    assert entries["limitelike"].ready
    assert entries["likeff"].ready
    assert entries["likesff"].adapter.authorization_reference.endswith("README.md")
    assert entries["limitelike"].adapter.authorization_reference.endswith("README.md")
    assert entries["likeff"].adapter.authorization_reference.endswith("README.md")


def test_likeff_device_id_persists_without_vault(tmp_path):
    env = {
        "LIKESFF_LIKEOFF_ANON": "anon-no-real",
        "GARENA_MAIN_KEY": "00" * 16,
        "GARENA_MAIN_IV": "11" * 16,
        "LIKES999_LIKEOFF_DEVICE_FILE": str(tmp_path / "likeff-device"),
    }
    first = {
        entry.spec.name: entry
        for entry in build_entries(env=env, measure=lambda uid, region: 1)
    }["likeff"].adapter
    second = {
        entry.spec.name: entry
        for entry in build_entries(env=env, measure=lambda uid, region: 1)
    }["likeff"].adapter
    assert first._provider.device_id == second._provider.device_id

    rotated = {
        entry.spec.name: entry
        for entry in build_entries(
            env={**env, "LIKESFF_LIKEOFF_ROTATE_DEVICE": "1"},
            measure=lambda uid, region: 1,
        )
    }["likeff"].adapter
    assert rotated._provider.device_id != first._provider.device_id


def test_vault_key_persists_next_to_vault_without_env(tmp_path):
    env = {
        "LIKES999_WIRE_VAULT": str(tmp_path / "vault.json"),
        "LIKESFFX_SUPABASE_ANON_KEY": "anon-no-real",
        "LIKESFFX_REFRESH_TOKEN": "refresh-no-real",
        "GARENA_MAIN_KEY": "00" * 16,
        "GARENA_MAIN_IV": "11" * 16,
    }
    first = {
        entry.spec.name: entry
        for entry in build_entries(env=env, measure=lambda uid, region: 1)
    }["likesffx"].adapter
    first.vault.put_refresh_token("likesffx", "rotated-token")

    second = {
        entry.spec.name: entry
        for entry in build_entries(env=env, measure=lambda uid, region: 1)
    }["likesffx"].adapter
    assert second.refresh_token == "rotated-token"
    assert second.vault.get_refresh_token("likesffx") == "rotated-token"
    keyfile = tmp_path / "vault.key"
    assert keyfile.is_file()
    assert (keyfile.stat().st_mode & 0o777) == 0o600


def test_ready_provider_names_reflects_rule_86():
    registry = TierRegistry.from_config(env={}, measure=None)
    names = registry.ready_provider_names()
    assert names == ["limitelike", "likesff", "likeff", "likesffx"]
    assert "hyperlikesff" not in names
    # Doctrina no equivale a credenciales: el despacho sigue cerrado.
    assert registry.ready_adapters() == []


def test_tier_c_is_never_ready_and_likeff_requires_its_anon_key():
    entries = {
        entry.spec.name: entry
        for entry in build_entries(env={}, measure=lambda uid, region: 1)
    }
    assert not entries["hyperlikesff"].ready
    assert "tier_c" in entries["hyperlikesff"].missing
    assert not entries["likeff"].ready
    assert "LIKESFF_LIKEOFF_ANON" in entries["likeff"].missing
    assert "medidor_garena" in entries["likeff"].missing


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


def test_likesff_adapter_without_measure_is_ready_but_refuses_send():
    adapter = LikesFFAdapter("refresh", "key", None)
    assert adapter.health() is True
    result = adapter.send("449151906", "US")
    assert result.status == "rejected"
    assert result.error_code == "sin_medidor"
