"""Pruebas offline para tools/endpoint_probe.py y contracts/garena.routes.yaml."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

from tools import endpoint_probe

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = REPO_ROOT / "contracts" / "garena.routes.yaml"
FIXTURES_DIR = REPO_ROOT / "fixtures" / "probe"


class WireProbeTests(unittest.TestCase):
    def test_fail_closed_when_cipher_not_configured(self) -> None:
        clean_env = {k: v for k, v in os.environ.items() if k not in ("GARENA_MAIN_KEY", "GARENA_MAIN_IV")}
        with mock.patch.dict(os.environ, clean_env, clear=True):
            with self.assertRaises(endpoint_probe.cipher.CipherNotConfigured):
                endpoint_probe.run_probe(CONTRACT_PATH)

    def test_classification_order_and_fixtures(self) -> None:
        env_patch = {
            "GARENA_MAIN_KEY": "00112233445566778899aabbccddeeff",
            "GARENA_MAIN_IV": "0102030405060708090a0b0c0d0e0f10",
        }
        b_200 = (FIXTURES_DIR / "resp_200.bin").read_bytes()
        b_400 = (FIXTURES_DIR / "resp_400.bin").read_bytes()
        b_404 = (FIXTURES_DIR / "resp_404.bin").read_bytes()
        b_429 = (FIXTURES_DIR / "resp_429.bin").read_bytes()
        b_sign = (FIXTURES_DIR / "resp_sign_error.bin").read_bytes()

        self.assertEqual(endpoint_probe.classify_response(200, b_sign), "SignError")
        self.assertEqual(endpoint_probe.classify_response(200, b_200), "EXISTE")
        self.assertEqual(endpoint_probe.classify_response(400, b_400), "existe-cuerpo-mal")
        self.assertEqual(endpoint_probe.classify_response(404, b_404), "no-existe")
        self.assertEqual(endpoint_probe.classify_response(401, b""), "auth")
        self.assertEqual(endpoint_probe.classify_response(403, b""), "auth")
        self.assertEqual(endpoint_probe.classify_response(429, b_429), "rate-limit")

        seen_paths: list[str] = []

        def fake_requester(path: str, headers: dict[str, str], payload: bytes) -> tuple[int, bytes]:
            seen_paths.append(path)
            self.assertEqual(headers["Authorization"], "Bearer test-token")
            self.assertGreater(len(payload), 0)
            if path == "/GetMailList":
                return 200, b_200
            if path == "/ClaimMail":
                return 400, b_400
            if path == "/GetLevelRewardsConfig":
                return 200, b_sign
            return 404, b_404

        with mock.patch.dict(os.environ, env_patch, clear=False):
            rows = endpoint_probe.run_probe(CONTRACT_PATH, jwt="test-token", requester=fake_requester)

        self.assertGreater(len(rows), 0)
        self.assertIn("/GetMailList", seen_paths)
        classifications = {(r["path"], r["cuerpo"]): r["clasificacion"] for r in rows}
        self.assertEqual(classifications[("/GetMailList", "vacio")], "EXISTE")
        self.assertEqual(classifications[("/ClaimMail", "vacio")], "existe-cuerpo-mal")
        self.assertEqual(classifications[("/GetLevelRewardsConfig", "vacio")], "SignError")
        self.assertEqual(classifications[("/GetEPInfo", "vacio")], "no-existe")


if __name__ == "__main__":
    unittest.main()
