"""Pruebas del KeyPool local de credenciales públicas."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend.app.wire.keypool import KeyPool, KeyPoolPathError, mask


class KeyPoolTests(unittest.TestCase):
    def _pool(self) -> tuple[KeyPool, tempfile.TemporaryDirectory]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return KeyPool(Path(tmp.name) / "keys.json"), tmp

    def test_put_get_summary_masks_value_and_persists(self) -> None:
        pool, _ = self._pool()
        value = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abcdefghijklmnopqrstuvwxyz.0123456789"
        pool.put("likesffx", "anon_key", value, source="https://likesffx.com")
        self.assertEqual(pool.get("likesffx", "anon_key"), value)
        summary = pool.summary()
        rendered = json.dumps(summary)
        self.assertNotIn(value, rendered)
        self.assertEqual(
            summary["providers"]["likesffx"]["kinds"]["anon_key"][0]["value"],
            mask(value),
        )
        self.assertEqual(oct(pool.path.stat().st_mode & 0o777), "0o600")

        reloaded = KeyPool(pool.path)
        self.assertEqual(reloaded.get("likesffx", "anon_key"), value)

    def test_duplicate_is_not_stored_twice(self) -> None:
        pool, _ = self._pool()
        pool.put("likeff", "anon_key", "same-value-12345")
        pool.put("likeff", "anon_key", "same-value-12345")
        self.assertEqual(len(pool.records()), 1)

    def test_acquire_rotates_by_use_count(self) -> None:
        pool, _ = self._pool()
        pool.put("likesff", "firebase_key", "AIza-first-000000000000000000000000000")
        pool.put("likesff", "firebase_key", "AIza-second-00000000000000000000000000")
        first = pool.acquire("likesff", "firebase_key")
        second = pool.acquire("likesff", "firebase_key")
        self.assertNotEqual(first, second)
        self.assertEqual({first, second}, {
            "AIza-first-000000000000000000000000000",
            "AIza-second-00000000000000000000000000",
        })

    def test_refuses_path_inside_repository(self) -> None:
        repo_path = Path(__file__).resolve().parents[1] / "keys-should-not-live-here.json"
        with self.assertRaises(KeyPoolPathError):
            KeyPool(repo_path)

    def test_missing_file_is_an_empty_pool(self) -> None:
        pool, _ = self._pool()
        self.assertEqual(pool.records(), [])
        self.assertEqual(pool.get("nadie", "nada"), "")


if __name__ == "__main__":
    unittest.main()
