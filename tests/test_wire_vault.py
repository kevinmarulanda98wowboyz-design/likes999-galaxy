"""Tests del vault cifrado: TTL, single-use, sitekey y refresh_token."""

from __future__ import annotations

import datetime as dt
import tempfile
import unittest
from pathlib import Path

from cryptography.fernet import Fernet

from backend.app.wire.vault import VaultKeyMissing, WireVault

NOW = dt.datetime(2026, 12, 11, 12, 0, tzinfo=dt.timezone.utc)


class WireVaultTests(unittest.TestCase):
    def _vault(self) -> WireVault:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self._tmp = Path(tmp.name)
        return WireVault(
            self._tmp / "vault.json",
            key=Fernet.generate_key().decode(),
            clock=lambda: NOW,
        )

    def test_turnstile_is_tied_to_sitekey_and_single_use(self) -> None:
        vault = self._vault()
        vault.put_turnstile("site-a", "tok-a", ttl=300)
        self.assertEqual(vault.queue_size("site-b"), 0)
        self.assertIsNone(vault.pop_turnstile("site-b"))
        self.assertEqual(vault.pop_turnstile("site-a"), "tok-a")
        self.assertIsNone(vault.pop_turnstile("site-a"))

    def test_turnstile_ttl_expires(self) -> None:
        vault = self._vault()
        vault.put_turnstile("site-a", "tok-a", ttl=1)
        later = NOW + dt.timedelta(seconds=2)
        self.assertIsNone(vault.pop_turnstile("site-a", now=later))
        self.assertEqual(vault.queue_size("site-a", now=later), 0)

    def test_refresh_token_is_encrypted_at_rest(self) -> None:
        vault = self._vault()
        vault.put_refresh_token("likesffx", "refresh-secret")
        self.assertEqual(vault.get_refresh_token("likesffx"), "refresh-secret")
        raw = (self._tmp / "vault.json").read_text(encoding="utf-8")
        self.assertNotIn("refresh-secret", raw)

    def test_turnstile_value_is_encrypted_at_rest(self) -> None:
        vault = self._vault()
        vault.put_turnstile("site-a", "tok-secret", ttl=300)
        raw = (self._tmp / "vault.json").read_text(encoding="utf-8")
        self.assertNotIn("tok-secret", raw)

    def test_missing_key_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(VaultKeyMissing):
                WireVault(Path(tmp) / "vault.json", key="")


if __name__ == "__main__":
    unittest.main()
