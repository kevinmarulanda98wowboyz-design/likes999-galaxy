"""Tests del adaptador likesffx: refresh, Turnstile, idempotencia y fidelidad."""

from __future__ import annotations

import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.fernet import Fernet

from backend.app.wire.adapters.likesffx import SITEKEY, SUPABASE_URL_DEFAULT, LikesFFXAdapter
from backend.app.wire.idempotency import IdempotencyStore
from backend.app.wire.vault import WireVault

NOW = dt.datetime(2026, 12, 11, 12, 0, tzinfo=dt.timezone.utc)
SUPABASE_URL = "https://fuaxlyohbkicivbdillj.supabase.co"


class FakeTransport:
    def __init__(self, responses: list[tuple[int, str]]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict, dict | None]] = []

    def __call__(self, method: str, url: str, headers: dict, body: dict | None) -> tuple[int, str]:
        self.calls.append((method, url, dict(headers), body))
        return self.responses.pop(0)


class LikesFFXAdapterTests(unittest.TestCase):
    def _setup(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.vault = WireVault(
            self.root / "vault.json",
            key=Fernet.generate_key().decode(),
            clock=lambda: NOW,
        )
        self.vault.put_turnstile(SITEKEY, "turnstile-1", ttl=300)
        self.vault.put_refresh_token("likesffx", "refresh-1")
        self.idem = IdempotencyStore(self.root / "idem.json")

    def test_refresh_grant_send_and_idempotency(self) -> None:
        self._setup()
        transport = FakeTransport(
            [
                (200, '{"access_token":"access-1","refresh_token":"refresh-2"}'),
                (200, '{"likes":220}'),
                (200, '{"access_token":"access-2","refresh_token":"refresh-3"}'),
                (200, '{"likes":220}'),
            ]
        )
        measures = iter([100, 200, 300, 400])
        adapter = LikesFFXAdapter(
            anon_key="anon-key",
            supabase_url=SUPABASE_URL,
            transport=transport,
            vault=self.vault,
            idempotency=self.idem,
            measure=lambda uid, region: next(measures),
        )

        first = adapter.send("8587184740", "US", operation_id="op-1")
        self.assertEqual(first.status, "ok")
        self.assertEqual(first.reported, 220)
        self.assertEqual(first.measured, 100)
        self.assertEqual(first.evidence_ref, "op-1")
        self.assertEqual(len(transport.calls), 2)

        method, url, headers, body = transport.calls[0]
        self.assertEqual(method, "POST")
        self.assertIn("/auth/v1/token?grant_type=refresh_token", url)
        self.assertEqual(headers["apikey"], "anon-key")
        self.assertEqual(body, {"refresh_token": "refresh-1"})

        method, url, headers, body = transport.calls[1]
        self.assertEqual(url, "https://likesffx.com/api/likes/send")
        self.assertEqual(headers["Authorization"], "Bearer access-1")
        self.assertEqual(body["operationId"], "op-1")
        self.assertEqual(body["turnstileToken"], "turnstile-1")
        self.assertEqual(self.vault.get_refresh_token("likesffx"), "refresh-2")
        self.assertEqual(self.vault.queue_size(SITEKEY), 0)

        again = adapter.send("8587184740", "US", operation_id="op-1")
        self.assertEqual(again.reported, 220)
        self.assertEqual(len(transport.calls), 2)  # idempotente: no reenvia

        self.vault.put_turnstile(SITEKEY, "turnstile-2", ttl=300)
        second = adapter.send("8587184740", "US", operation_id="op-2")
        self.assertEqual(second.status, "ok")
        self.assertEqual(len(transport.calls), 4)
        self.assertEqual(transport.calls[2][3], {"refresh_token": "refresh-2"})
        self.assertEqual(transport.calls[3][3]["operationId"], "op-2")

    def test_403_cloudflare_is_retryable_and_not_cached(self) -> None:
        self._setup()
        transport = FakeTransport(
            [
                (200, '{"access_token":"access-1","refresh_token":"refresh-2"}'),
                (403, '{"error":"cloudflare challenge"}'),
                (200, '{"access_token":"access-2","refresh_token":"refresh-3"}'),
                (403, '{"error":"cloudflare challenge"}'),
            ]
        )
        adapter = LikesFFXAdapter(
            anon_key="anon-key",
            supabase_url=SUPABASE_URL,
            transport=transport,
            vault=self.vault,
            idempotency=self.idem,
            measure=lambda uid, region: 100,
        )
        first = adapter.send("8587184740", "US", operation_id="op-403")
        self.assertTrue(first.retryable)
        self.assertEqual(first.status, "retryable")
        self.assertIn("cloudflare_403", first.error_code)
        self.assertIsNone(self.idem.get("op-403"))

        self.vault.put_turnstile(SITEKEY, "turnstile-2", ttl=300)
        second = adapter.send("8587184740", "US", operation_id="op-403")
        self.assertTrue(second.retryable)
        self.assertEqual(len(transport.calls), 4)

    def test_sin_baseline_no_envia(self) -> None:
        self._setup()
        transport = FakeTransport(
            [(200, '{"access_token":"access-1","refresh_token":"refresh-2"}')]
        )
        adapter = LikesFFXAdapter(
            anon_key="anon-key",
            supabase_url=SUPABASE_URL,
            transport=transport,
            vault=self.vault,
            idempotency=self.idem,
            measure=lambda uid, region: None,
        )
        result = adapter.send("8587184740", "US", operation_id="op-no-baseline")
        self.assertEqual(result.status, "rejected")
        self.assertEqual(result.error_code, "sin_baseline")
        self.assertEqual(len(transport.calls), 1)
        self.assertIn("/auth/v1/token?grant_type=refresh_token", transport.calls[0][1])

    def test_sin_veredicto_no_es_ok(self) -> None:
        self._setup()
        transport = FakeTransport(
            [
                (200, '{"access_token":"access-1","refresh_token":"refresh-2"}'),
                (200, '{"likes":220}'),
            ]
        )
        measures = iter([100, None])
        adapter = LikesFFXAdapter(
            anon_key="anon-key",
            supabase_url=SUPABASE_URL,
            transport=transport,
            vault=self.vault,
            idempotency=self.idem,
            measure=lambda uid, region: next(measures),
        )
        result = adapter.send("8587184740", "US", operation_id="op-no-verdict")
        self.assertEqual(result.status, "no_confirmado")
        self.assertEqual(result.error_code, "sin_veredicto")
        self.assertIsNone(result.measured)
        self.assertEqual(len(transport.calls), 2)
        self.assertIsNotNone(self.idem.get("op-no-verdict"))

    def test_2xx_sin_delta_es_no_confirmado(self) -> None:
        self._setup()
        transport = FakeTransport(
            [
                (200, '{"access_token":"access-1","refresh_token":"refresh-2"}'),
                (200, '{"likes":220}'),
            ]
        )
        measures = iter([100, 100])
        adapter = LikesFFXAdapter(
            anon_key="anon-key",
            supabase_url=SUPABASE_URL,
            transport=transport,
            vault=self.vault,
            idempotency=self.idem,
            measure=lambda uid, region: next(measures),
        )
        result = adapter.send("8587184740", "US", operation_id="op-sin-delta")
        self.assertEqual(result.status, "no_confirmado")
        self.assertEqual(result.error_code, "sin_delta")
        self.assertEqual(result.measured, 0)
        self.assertIsNotNone(self.idem.get("op-sin-delta"))

    def test_missing_turnstile_fails_before_network(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        vault = WireVault(Path(tmp.name) / "vault.json", key=Fernet.generate_key().decode())
        vault.put_refresh_token("likesffx", "refresh-1")
        transport = FakeTransport([])
        adapter = LikesFFXAdapter(
            anon_key="anon-key",
            supabase_url=SUPABASE_URL,
            transport=transport,
            vault=vault,
        )
        result = adapter.send("8587184740", "US", operation_id="op-x")
        self.assertTrue(result.retryable)
        self.assertEqual(result.error_code, "sin_turnstile")
        self.assertEqual(transport.calls, [])

    def test_client_turnstile_is_used_without_touching_the_vault(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        vault = WireVault(Path(tmp.name) / "vault.json", key=Fernet.generate_key().decode())
        vault.put_refresh_token("likesffx", "refresh-1")
        transport = FakeTransport(
            [
                (200, '{"access_token":"access-1","refresh_token":"refresh-2"}'),
                (200, '{"likes":220}'),
            ]
        )
        measures = iter([100, 200])
        adapter = LikesFFXAdapter(
            anon_key="anon-key",
            supabase_url=SUPABASE_URL,
            transport=transport,
            vault=vault,
            measure=lambda uid, region: next(measures),
        )
        result = adapter.send(
            "8587184740", "US", operation_id="op-client", turnstile="client-token"
        )
        self.assertEqual(result.status, "ok")
        self.assertEqual(transport.calls[1][3]["turnstileToken"], "client-token")
        # El token del navegador no se encola ni se reutiliza.
        self.assertEqual(vault.queue_size(SITEKEY), 0)

    def test_missing_anon_or_refresh_fails_closed(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        transport = FakeTransport([])
        no_anon = LikesFFXAdapter(anon_key="", refresh_token="r", transport=transport)
        self.assertEqual(no_anon.send("u", "US").error_code, "sin_anon_key")
        no_refresh = LikesFFXAdapter(anon_key="a", refresh_token="", transport=transport)
        self.assertEqual(no_refresh.send("u", "US").error_code, "sin_refresh_token")
        self.assertEqual(transport.calls, [])

    def test_from_env_uses_anon_key_and_encrypts_refresh_token(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        vault = WireVault(Path(tmp.name) / "vault.json", key=Fernet.generate_key().decode())
        env = {
            "LIKESFFX_SUPABASE_ANON_KEY": "anon-env",
            "LIKESFFX_SUPABASE_URL": SUPABASE_URL,
            "LIKESFFX_REFRESH_TOKEN": "refresh-env",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            adapter = LikesFFXAdapter.from_env(transport=FakeTransport([]), vault=vault)
        self.assertEqual(adapter.anon_key, "anon-env")
        self.assertEqual(adapter.refresh_token, "refresh-env")
        self.assertEqual(vault.get_refresh_token("likesffx"), "refresh-env")
        raw = (Path(tmp.name) / "vault.json").read_text(encoding="utf-8")
        self.assertNotIn("refresh-env", raw)

    def test_supabase_url_defaults_to_public_host(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        vault = WireVault(Path(tmp.name) / "vault.json", key=Fernet.generate_key().decode())
        env = {
            "LIKESFFX_SUPABASE_ANON_KEY": "anon-env",
            "LIKESFFX_REFRESH_TOKEN": "refresh-env",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            adapter = LikesFFXAdapter.from_env(transport=FakeTransport([]), vault=vault)
        self.assertEqual(adapter.supabase_url, SUPABASE_URL_DEFAULT)
        self.assertEqual(SUPABASE_URL_DEFAULT, SUPABASE_URL)

    def test_idempotency_store_persists(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "idem.json"
        store = IdempotencyStore(path)
        store.put("op-1", {"reported": 220, "status": "ok"})
        self.assertEqual(store.get("op-1"), {"reported": 220, "status": "ok"})
        self.assertIn("op-1", store)
        reloaded = IdempotencyStore(path)
        self.assertEqual(reloaded.get("op-1"), {"reported": 220, "status": "ok"})


if __name__ == "__main__":
    unittest.main()
