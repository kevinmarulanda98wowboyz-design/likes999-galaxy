"""Pruebas del puente de medidor y del alias ``keypool add``."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from tools.harvest.keypool import main as keypool_main  # noqa: E402
from tools.wire_send import _load_meter, main as wire_main  # noqa: E402


class MeterBridgeTests(unittest.TestCase):
    def test_load_meter_reads_json_and_missing_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "meter.json"
            path.write_text(
                json.dumps({"access_token": "token-no-real", "open_id": "open-no-real"}),
                encoding="utf-8",
            )
            self.assertEqual(_load_meter(str(path))["open_id"], "open-no-real")
            self.assertEqual(_load_meter(str(Path(tmp) / "missing.json")), {})

    def test_dry_run_does_not_send_or_require_meter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                "LIKES999_STATE_HOME": tmp,
                "LIKES999_KEYPOOL": str(Path(tmp) / "keys.json"),
            }
            out = io.StringIO()
            with mock.patch.dict(os.environ, env, clear=True), mock.patch(
                "tools.wire_send._keypool", return_value=None
            ), contextlib.redirect_stdout(out):
                rc = wire_main(
                    [
                        "--provider",
                        "likesffx",
                        "--uid",
                        "123",
                        "--region",
                        "US",
                        "--dry-run",
                        "--meter-file",
                        str(Path(tmp) / "missing-meter.json"),
                    ]
                )
            self.assertEqual(rc, 0)
            report = json.loads(out.getvalue())
            self.assertFalse(report["ready"])
            self.assertIn("medidor_garena", report["missing"])


class KeyPoolAddTests(unittest.TestCase):
    def test_add_alias_stores_public_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keys.json"
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = keypool_main(
                    [
                        "--path",
                        str(path),
                        "add",
                        "likesffx",
                        "sb_publishable_test_0000000000",
                        "--kind",
                        "anon_key",
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("sb_publishable_test_0000000000", json.dumps(stored))


if __name__ == "__main__":
    unittest.main()
