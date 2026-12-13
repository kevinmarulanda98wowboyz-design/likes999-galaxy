"""Pruebas offline del helper SSO: sin red y sin secretos reales."""

from __future__ import annotations

import os
import unittest
import urllib.parse
from unittest import mock

from backend.app.guests import sso


class SsoHelperTests(unittest.TestCase):
    def test_extract_code_from_url_and_query(self) -> None:
        self.assertEqual(
            sso.extract_code("https://sso.garena.com/callback?code=abc123&state=x"),
            "abc123",
        )
        self.assertEqual(sso.extract_code("code=abc123"), "abc123")
        with self.assertRaises(ValueError):
            sso.extract_code("https://sso.garena.com/callback?state=x")

    def test_extract_code_from_fragment_urlencoded_and_json(self) -> None:
        self.assertEqual(
            sso.extract_code("gop100067://auth/#code=abc%2F123"), "abc/123"
        )
        self.assertEqual(sso.extract_code("?code=a%2Bb"), "a+b")
        self.assertEqual(sso.extract_code('{"code":"abc123"}'), "abc123")
        with self.assertRaises(ValueError):
            sso.extract_code("gop100067://auth/#state=x")

    def test_auth_url_uses_public_defaults_and_encodes_params(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            default_url = sso.auth_url("state-1")
        default_query = urllib.parse.parse_qs(
            urllib.parse.urlparse(default_url).query
        )
        self.assertEqual(default_query["client_id"], ["100067"])
        self.assertEqual(default_query["platform"], ["4"])
        self.assertEqual(default_query["all_platforms"], ["1"])
        self.assertEqual(
            default_query["redirect_uri"],
            [
                "https://api.ff.garena.co.id/auth/auth/callback_n"
                "?site=https://api-discountstore.kiosgamer.gameid.garena.co.id"
                "/oauth/callback_redirect/"
            ],
        )
        env = {
            "GARENA_SSO_APP_ID": "app-1",
            "GARENA_SSO_REDIRECT": "garena://callback",
            "GARENA_SSO_AUTH_URL": "https://sso.example.test/login",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            url = sso.auth_url("state-1")
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertEqual(query["client_id"], ["app-1"])
        self.assertEqual(query["redirect_uri"], ["garena://callback"])
        self.assertEqual(query["response_type"], ["code"])
        self.assertNotIn("state", query)
        self.assertNotIn("format", query)

    def test_exchange_requires_secret(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(sso.SsoConfigError):
                sso.exchange("one-use-code")

    def test_exchange_uses_form_and_returns_tokens(self) -> None:
        seen: list[tuple[str, bytes, dict[str, str]]] = []

        def transport(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
            seen.append((url, body, headers))
            return 200, b'{"access_token":"access-1","refresh_token":"refresh-1"}'

        env = {
            "GARENA_SSO_APP_ID": "app-1",
            "GARENA_SSO_REDIRECT": "garena://callback",
            "GARENA_CLIENT_SECRET": "s" * 64,
            "GARENA_SSO_TOKEN_URL": "https://sso.example.test/token",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            data = sso.exchange("one-use-code", transport=transport)
        self.assertEqual(data["access_token"], "access-1")
        self.assertEqual(data["refresh_token"], "refresh-1")
        self.assertIn("_keys", data)
        self.assertIn("access_token", data["_keys"])
        self.assertNotIn("one-use-code", data["_keys"])
        self.assertEqual(len(seen), 1)
        url, body, headers = seen[0]
        self.assertEqual(url, "https://sso.example.test/token")
        form = urllib.parse.parse_qs(body.decode("utf-8"))
        self.assertEqual(form["code"], ["one-use-code"])
        self.assertEqual(form["app_id"], ["app-1"])
        self.assertEqual(form["redirect_uri"], ["garena://callback"])
        self.assertEqual(headers["Content-Type"], "application/x-www-form-urlencoded")

    def test_exchange_falls_back_to_next_candidate(self) -> None:
        seen: list[str] = []

        def transport(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
            seen.append(url)
            if url == sso.TOKEN_CANDIDATES[0]:
                return 400, b'{"error":"invalid_grant"}'
            return 200, b'{"access_token":"access-2"}'

        env = {
            "GARENA_SSO_APP_ID": "app-1",
            "GARENA_SSO_REDIRECT": "garena://callback",
            "GARENA_CLIENT_SECRET": "s" * 64,
        }
        with mock.patch.dict(os.environ, env, clear=True):
            data = sso.exchange("one-use-code", transport=transport)
        self.assertEqual(data["access_token"], "access-2")
        self.assertEqual(seen, list(sso.TOKEN_CANDIDATES[:2]))

    def test_exchange_fails_closed_on_http_error(self) -> None:
        env = {
            "GARENA_SSO_APP_ID": "app-1",
            "GARENA_SSO_REDIRECT": "garena://callback",
            "GARENA_CLIENT_SECRET": "s" * 64,
            "GARENA_SSO_TOKEN_URL": "https://sso.example.test/token",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(sso.SsoExchangeError):
                sso.exchange("code", transport=lambda *_: (400, b'{"error":"invalid_grant"}'))

    def test_level_gate_and_env_default(self) -> None:
        self.assertFalse(sso.admisible(49, minimo=50))
        self.assertTrue(sso.admisible(50, minimo=50))
        self.assertFalse(sso.admisible("x", minimo=50))
        with mock.patch.dict(os.environ, {"LIKES_NIVEL_MINIMO": "60"}, clear=True):
            self.assertFalse(sso.admisible(59))
            self.assertTrue(sso.admisible(60))
        with mock.patch.dict(os.environ, {"LIKES_NIVEL_MINIMO": "basura"}, clear=True):
            self.assertEqual(sso.minimo_nivel(), sso.DEFAULT_NIVEL_MINIMO)


if __name__ == "__main__":
    unittest.main()
