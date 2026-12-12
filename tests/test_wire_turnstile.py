"""Tests del acuñador Turnstile: extracción, TTL/single-use vía vault."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.fernet import Fernet

from backend.app.wire.vault import WireVault
from tools import wire_turnstile


class FakePage:
    def __init__(self, token: str = "tok-turnstile") -> None:
        self.token = token
        self.goto_calls: list[tuple[str, str, int]] = []
        self.wait_calls: list[int] = []

    def goto(self, url: str, wait_until: str, timeout: int) -> None:
        self.goto_calls.append((url, wait_until, timeout))

    def wait_for_function(self, script: str, timeout: int) -> None:
        self.wait_calls.append(timeout)

    def evaluate(self, script: str):
        return self.token


class FakeContext:
    def __init__(self, page: FakePage) -> None:
        self.page = page
        self.closed = False

    def new_page(self) -> FakePage:
        return self.page

    def close(self) -> None:
        self.closed = True


class FakeChromium:
    def __init__(self, context: FakeContext) -> None:
        self.context = context
        self.calls: list[tuple[str, bool, list[str]]] = []

    def launch_persistent_context(self, user_data_dir: str, headless: bool, args: list[str]):
        self.calls.append((user_data_dir, headless, args))
        return self.context


class FakePlaywright:
    def __init__(self, chromium: FakeChromium) -> None:
        self.chromium = chromium

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class WireTurnstileTests(unittest.TestCase):
    def _vault(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return WireVault(Path(tmp.name) / "vault.json", key=Fernet.generate_key().decode())

    def test_extract_token_from_input_or_api(self) -> None:
        self.assertEqual(wire_turnstile.extract_turnstile_token(FakePage(" tok ")), "tok")
        self.assertEqual(wire_turnstile.extract_turnstile_token(FakePage("")), "")

    def test_mint_queues_single_use_token_tied_to_sitekey(self) -> None:
        vault = self._vault()
        page = FakePage("tok-turnstile")
        context = FakeContext(page)
        chromium = FakeChromium(context)
        factory = lambda: FakePlaywright(chromium)
        result = wire_turnstile.mint(
            sitekey="site-a",
            url="https://likesffx.com/",
            vault=vault,
            user_data_dir="/tmp/profile",
            headless=True,
            timeout_ms=1234,
            playwright_factory=factory,
        )
        self.assertEqual(result["status"], "encolado")
        self.assertEqual(vault.queue_size("site-a"), 1)
        self.assertEqual(vault.pop_turnstile("site-a"), "tok-turnstile")
        self.assertIsNone(vault.pop_turnstile("site-a"))
        self.assertEqual(page.goto_calls, [("https://likesffx.com/", "domcontentloaded", 1234)])
        self.assertEqual(chromium.calls, [("/tmp/profile", True, ["--no-sandbox"])])
        self.assertTrue(context.closed)

    def test_mint_without_token_does_not_queue(self) -> None:
        vault = self._vault()
        page = FakePage("")
        context = FakeContext(page)
        factory = lambda: FakePlaywright(FakeChromium(context))
        result = wire_turnstile.mint(
            sitekey="site-a",
            url="https://likesffx.com/",
            vault=vault,
            user_data_dir="/tmp/profile",
            playwright_factory=factory,
        )
        self.assertEqual(result["status"], "sin_token")
        self.assertEqual(vault.queue_size("site-a"), 0)

    def test_missing_playwright_reports_code(self) -> None:
        vault = self._vault()
        with mock.patch.dict(sys.modules, {"playwright": None, "playwright.sync_api": None}):
            result = wire_turnstile.mint(
                sitekey="site-a",
                url="https://likesffx.com/",
                vault=vault,
                user_data_dir="/tmp/profile",
            )
        self.assertEqual(result["status"], "sin_playwright")
        self.assertEqual(result["code"], "missing:playwright")


if __name__ == "__main__":
    unittest.main()
