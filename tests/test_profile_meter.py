"""Tests del resolver `meter`: solo lee un medidor existente (T-58)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from backend.app.guests import register  # noqa: E402
from backend.app.providers.profile import (  # noqa: E402
    MeterProfileResolver,
    ResolutionStatus,
    load_meter,
    meter_likes,
)
from backend.app.providers.tier_registry import resolver_measure  # noqa: E402


def _profile_raw(likes: int = 99) -> bytes:
    inner = register.encode_fields({1: [123], 21: [likes]})
    return register.encode_fields({1: [inner], 2: [b"x"]})


class FakeMeterClient:
    def __init__(self, likes: int = 99) -> None:
        self.base_url = ""
        self.likes = likes
        self.calls: list[tuple] = []

    def major_login(self, **kwargs):
        self.calls.append(("login", kwargs))
        return SimpleNamespace(token="session-jwt")

    def read_profile(self, uid: str, region: str, *, access_token: str = ""):
        self.calls.append(("read", uid, region, access_token))
        return SimpleNamespace(raw=_profile_raw(self.likes))


class MeterResolverTests(unittest.TestCase):
    def _meter(self, tmp: str, **overrides) -> Path:
        data = {
            "access_token": "token-existente",
            "open_id": "open-existente",
            "server_url": "https://garena.example",
            "region": "BR",
        }
        data.update(overrides)
        path = Path(tmp) / "meter.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_load_meter_reads_env_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._meter(tmp)
            with mock.patch.dict(os.environ, {"LIKES999_METER_FILE": str(path)}, clear=False):
                self.assertEqual(load_meter()["region"], "BR")

    def test_jwt_meter_reads_without_open_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._meter(tmp, open_id="")
            client = FakeMeterClient(likes=42)
            likes = meter_likes(
                "8587184740",
                "US",
                meter_path=path,
                client_factory=lambda: client,
            )
            self.assertEqual(likes, 42)
            self.assertEqual(client.base_url, "https://garena.example")
            self.assertEqual(
                client.calls, [("read", "8587184740", "US", "token-existente")]
            )

    def test_from_curl_extracts_jwt_and_public_host(self) -> None:
        from tools.harvest.meter import from_curl

        jwt = "eyJ" + "a" * 60
        data = from_curl(
            f'curl -H "Authorization: Bearer {jwt}" '
            "https://prod.freefiremobile.com/api/profile"
        )
        self.assertEqual(data["access_token"], jwt)
        self.assertEqual(data["open_id"], "")
        self.assertEqual(data["server_url"], "https://prod.freefiremobile.com")
        self.assertEqual(data["kind"], "jwt")

    def test_meter_likes_uses_existing_token_and_never_registers_guest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._meter(tmp)
            client = FakeMeterClient(likes=123)
            with mock.patch(
                "backend.app.guests.oauth.register_guest",
                side_effect=AssertionError("T-58: no debe registrar invitados"),
            ):
                likes = meter_likes(
                    "8587184740",
                    "US",
                    meter_path=path,
                    client_factory=lambda: client,
                )
            self.assertEqual(likes, 123)
            self.assertEqual(client.base_url, "https://garena.example")
            self.assertEqual(client.calls[0][0], "login")
            self.assertEqual(client.calls[1], ("read", "8587184740", "US", "session-jwt"))

    def test_resolver_uses_meter_region(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._meter(tmp, region="BR")
            client = FakeMeterClient(likes=77)
            result = MeterProfileResolver(
                path, client_factory=lambda: client
            ).resolve("8587184740")
            self.assertEqual(result.status, ResolutionStatus.RESUELTA)
            self.assertEqual(result.region, "BR")
            self.assertEqual(result.likes, 77)
            self.assertTrue(result.likes_verified)
            self.assertEqual(client.calls[-1][2], "BR")

    def test_resolver_measure_uses_requested_region(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._meter(tmp, region="BR")
            client = FakeMeterClient(likes=55)
            resolver = MeterProfileResolver(path, client_factory=lambda: client)
            with mock.patch(
                "backend.app.providers.active_resolver", return_value=resolver
            ):
                self.assertEqual(resolver_measure("8587184740", "US"), 55)
            self.assertEqual(client.calls[-1][2], "US")

    def test_meter_mint_refuses_guest_registration(self) -> None:
        from tools.harvest.meter import mint

        with mock.patch(
            "backend.app.guests.oauth.register_guest",
            side_effect=AssertionError("T-58: no debe registrar invitados"),
        ):
            with self.assertRaises(SystemExit) as raised:
                mint("US")
        self.assertIn("T-58", str(raised.exception))

    def test_missing_or_incomplete_meter_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.json"
            self.assertIsNone(
                meter_likes("8587184740", "US", meter_path=missing)
            )
            result = MeterProfileResolver(missing).resolve("8587184740")
            self.assertEqual(result.status, ResolutionStatus.INDETERMINADA)
            self.assertIsNone(result.likes)

            incomplete = Path(tmp) / "incomplete.json"
            incomplete.write_text(json.dumps({"region": "BR"}), encoding="utf-8")
            self.assertIsNone(
                meter_likes("8587184740", "US", meter_path=incomplete)
            )


if __name__ == "__main__":
    unittest.main()
