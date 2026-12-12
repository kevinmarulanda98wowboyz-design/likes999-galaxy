import asyncio
from pathlib import Path

from app.providers.firebase_token import get_id_token, clear_token_cache
from app.providers.likeff import LikeFFProvider
from app.providers.likesff import LikesFFProvider
from app.providers.limitelike import LimiteLikeProvider


def test_evidence_readmes_exist_for_configured_providers():
    for name in ["limitelike", "likesff", "likeff", "likesffx", "hyperlikesff"]:
        readme = Path(f"docs/wire/evidence/{name}/2026-12-11/README.md")
        assert readme.exists(), f"Falta {readme}"


def test_firebase_token_caches_result():
    async def _run():
        clear_token_cache()
        calls = 0

        async def fake_post(url, data):
            nonlocal calls
            calls += 1
            return {"id_token": "tok_test_123"}

        t1 = await get_id_token("ref_1", "key_1", post_fn=fake_post)
        t2 = await get_id_token("ref_1", "key_1", post_fn=fake_post)
        assert t1 == "tok_test_123"
        assert t2 == "tok_test_123"
        assert calls == 1

    asyncio.run(_run())


def test_likesff_not_vip_and_delta():
    async def _run():
        clear_token_cache()

        async def fake_post(url, data):
            return {"id_token": "tok_ok"}

        async def fake_get_vip(url, params, headers):
            if "/api/INFO" in url:
                return 200, {"likes": 500}
            return 200, {"message": "NOT_VIP"}

        provider_vip = LikesFFProvider("ref_2", "key_2", get_fn=fake_get_vip)
        import app.providers.likesff as mod
        orig_post = mod.get_id_token
        mod.get_id_token = lambda r, k: fake_post("", {})
        try:
            res_vip = await provider_vip.send("449151906", "US")
            assert res_vip.status == "rejected"
            assert res_vip.reason == "NOT_VIP"

            async def fake_get_ok(url, params, headers):
                if "/api/INFO" in url:
                    return 200, {"likes": 500}
                return 200, {"likes_after": 600}

            provider_ok = LikesFFProvider("ref_2", "key_2", get_fn=fake_get_ok)
            res_ok = await provider_ok.send("449151906", "US")
            assert res_ok.status == "ok"
            assert res_ok.likes_after == 600
        finally:
            mod.get_id_token = orig_post

    asyncio.run(_run())


def test_limitelike_missing_code_and_delta():
    async def _run():
        empty_prov = LimiteLikeProvider(lambda: None)
        r_empty = await empty_prov.send("449151906")
        assert r_empty.status == "sin_baseline"

        async def fake_post(url, payload, headers):
            if "/api/verificar" in url:
                return 200, {"ok": True}
            return 200, {"job": "job_1"}

        async def fake_get(url, params, headers):
            return 200, {"likes_antes": 24411, "likes_despues": 24511}

        measures = iter([24411, 24511])
        prov = LimiteLikeProvider(
            lambda: "code_prueba_no_real",
            post_fn=fake_post,
            get_fn=fake_get,
            poll_attempts=1,
        )
        res = await prov.send(
            "449151906", measure=lambda uid, region: next(measures)
        )
        assert res.status == "ok"
        assert res.likes_before == 24411
        assert res.likes_after == 24511

    asyncio.run(_run())


def test_likeff_minimal_contract_and_garena_delta():
    async def _run():
        calls = []

        async def fake_post(url, payload, headers):
            calls.append((url, payload, headers))
            return 200, {"status": "accepted"}

        measures = iter([100, 110])
        prov = LikeFFProvider(
            "anon-no-real",
            post_fn=fake_post,
            device_id="device-test",
        )
        res = await prov.send(
            "449151906", "US", measure=lambda uid, region: next(measures)
        )
        assert res.status == "ok"
        assert res.likes_before == 100
        assert res.likes_after == 110
        assert calls[0][0].endswith("/functions/v1/free-likes-claim")
        assert calls[0][1] == {"player_id": "449151906", "device_id": "device-test"}

    asyncio.run(_run())


def test_likeff_free_disabled_is_state_not_failure():
    async def _run():
        async def fake_post(url, payload, headers):
            return 200, {"status": "failed", "message": "free_disabled"}

        prov = LikeFFProvider("anon-no-real", post_fn=fake_post)
        res = await prov.send("449151906", "US", baseline=100)
        assert res.status == "rejected"
        assert res.reason == "free_disabled"

    asyncio.run(_run())


def test_likeff_requires_garena_baseline_before_writing():
    async def _run():
        async def fake_post(url, payload, headers):
            raise AssertionError("no debe enviar sin baseline")

        prov = LikeFFProvider("anon-no-real", post_fn=fake_post)
        res = await prov.send("449151906", "US")
        assert res.status == "sin_baseline"

    asyncio.run(_run())


def test_likeff_device_id_persists_in_vault(tmp_path):
    from cryptography.fernet import Fernet

    from app.providers.tier_registry import build_entries

    env = {
        "LIKESFF_LIKEOFF_ANON": "anon-no-real",
        "GARENA_MAIN_KEY": "dummy",
        "GARENA_MAIN_IV": "dummy",
        "LIKES999_WIRE_VAULT_KEY": Fernet.generate_key().decode("ascii"),
        "LIKES999_WIRE_VAULT": str(tmp_path / "vault.json"),
    }
    first = next(e for e in build_entries(env=env) if e.spec.name == "likeff")
    second = next(e for e in build_entries(env=env) if e.spec.name == "likeff")
    assert first.adapter._provider.device_id == second.adapter._provider.device_id
