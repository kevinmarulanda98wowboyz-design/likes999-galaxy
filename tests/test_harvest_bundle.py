"""Pruebas offline de bundle.py y de la integración KeyPool -> TierRegistry."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend.app.wire.keypool import KeyPool
from tools.harvest.bundle import (
    harvest,
    import_to_keypool,
    masked_report,
    provider_for,
    write_report,
)

ANON = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.012345678901234567890123456789"
FIREBASE = "AIza" + "a" * 35
TURNSTILE = "0x4AAAAAAAtestSitekey000"
PUBLISHABLE = "sb_publishable_test_0000000000"
HTML = (
    '<html><script src="/assets/app.js"></script>'
    f'<script>window.__k="{ANON}";</script></html>'
)
JS = (
    f'const f="{FIREBASE}";const s="{TURNSTILE}";const p="{PUBLISHABLE}";'
    'fetch("/api/likes/send");'
    'fetch("/functions/v1/free-likes-claim");'
)


class BundleTests(unittest.TestCase):
    def test_likeff_br_is_not_likeff_com(self) -> None:
        self.assertEqual(provider_for("https://likeff.com.br"), "likeffbr")
        self.assertEqual(provider_for("https://likeff.com"), "likeff")

    def test_harvest_extracts_public_constants_without_network(self) -> None:
        def fake_fetch(url: str) -> tuple[int, str]:
            if url.endswith("/assets/app.js"):
                return 200, JS
            return 200, HTML

        report = harvest("https://likesffx.com", fetcher=fake_fetch)
        self.assertEqual(report["provider"], "likesffx")
        self.assertIn(ANON, report["found"]["supabase_jwt"])
        self.assertIn(FIREBASE, report["found"]["firebase_key"])
        self.assertIn(TURNSTILE, report["found"]["turnstile"])
        self.assertIn(PUBLISHABLE, report["found"]["supabase_publishable"])
        self.assertIn("/api/likes/send", report["found"]["api_path"])
        self.assertIn("functions/v1/free-likes-claim", report["found"]["fn_path"])

    def test_masked_report_does_not_leak_values(self) -> None:
        def fake_fetch(url: str) -> tuple[int, str]:
            if url.endswith(".js"):
                return 200, JS
            return 200, HTML

        report = harvest("https://likesffx.com", fetcher=fake_fetch)
        rendered = json.dumps(masked_report(report))
        self.assertNotIn(ANON, rendered)
        self.assertNotIn(FIREBASE, rendered)

    def test_write_report_and_import_into_keypool(self) -> None:
        def fake_fetch(url: str) -> tuple[int, str]:
            if url.endswith(".js"):
                return 200, JS
            return 200, HTML

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = harvest("https://likesffx.com", fetcher=fake_fetch)
            path = write_report(report, root / "drafts")
            self.assertTrue(path.is_file())
            pool = KeyPool(root / "keys.json")
            result = import_to_keypool(report, pool)
            self.assertGreater(result["imported"], 0)
            self.assertEqual(pool.get("likesffx", "anon_key"), ANON)
            self.assertEqual(pool.get("likesffx", "firebase_key"), FIREBASE)
            self.assertEqual(pool.get("likesffx", "turnstile_sitekey"), TURNSTILE)
            self.assertEqual(pool.get("likesffx", "supabase_publishable"), PUBLISHABLE)

    def test_failed_fetch_is_reported_not_fabricated(self) -> None:
        report = harvest("https://no-existe.example", fetcher=lambda url: (0, ""))
        self.assertEqual(report["status"], 0)
        self.assertEqual(report["found"], {})
        self.assertTrue(report["error"])


class KeyPoolTierIntegrationTests(unittest.TestCase):
    def test_keypool_supplies_public_keys_to_adapters(self) -> None:
        from app.providers.tier_registry import build_entries

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool = KeyPool(root / "keys.json")
            pool.put("likesffx", "anon_key", ANON)
            pool.put("likesff", "firebase_key", FIREBASE)
            pool.put("likeff", "anon_key", ANON)
            pool.put("likesffx", "supabase_url", "https://fuaxlyohbkicivbdillj.supabase.co")
            pool.put("likesffx", "turnstile_sitekey", TURNSTILE)
            env = {
                "LIKESFF_REFRESH_TOKEN": "refresh-no-real",
                "LIMITELIKE_CODE": "code-no-real",
                "LIKESFFX_REFRESH_TOKEN": "refresh-no-real",
                "LIKESFFX_TURNSTILE_TOKEN": "turnstile-no-real",
                "GARENA_MAIN_KEY": "00" * 16,
                "GARENA_MAIN_IV": "11" * 16,
                "LIKES999_WIRE_VAULT_KEY": "YWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE=",
                "LIKES999_WIRE_VAULT": str(root / "vault.json"),
            }
            entries = {
                entry.spec.name: entry
                for entry in build_entries(env=env, measure=lambda uid, region: 1, keypool=pool)
            }
        self.assertTrue(entries["likesff"].ready)
        self.assertTrue(entries["likeff"].ready)
        self.assertTrue(entries["likesffx"].ready)
        self.assertEqual(entries["likesffx"].adapter.anon_key, ANON)


if __name__ == "__main__":
    unittest.main()
