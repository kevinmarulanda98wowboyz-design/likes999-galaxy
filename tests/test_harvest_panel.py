"""Pruebas offline del inventario/replay de panel (ADR-0011)."""

from __future__ import annotations

import unittest

from tools.harvest.panel import map_page, replay


class _Response:
    def __init__(self, status: int = 200, text: str = "", headers: dict | None = None) -> None:
        self.status_code = status
        self.text = text
        self.headers = headers or {"content-type": "application/json"}


class _Client:
    def __init__(self) -> None:
        self.cookies = {"XSRF-TOKEN": "csrf-secreto"}
        self.calls: list[tuple[str, str]] = []
        self.responses = {
            "https://panel.example/painel": _Response(
                text='<meta name="csrf-token" content="x">'
                '<script src="/js/app.js"></script><a href="/api/page">'
            ),
            "https://panel.example/js/app.js": _Response(
                text='fetch("/api/autolike"); const h="X-XSRF-TOKEN";'
            ),
        }

    def get(self, url: str) -> _Response:
        self.calls.append(("GET", url))
        return self.responses.get(url, _Response(status=404))

    def request(self, method: str, url: str, headers: dict | None = None) -> _Response:
        self.calls.append((method, url))
        return _Response(text='{"token":"tok-secreto","likes":1}')


class PanelHarvestTests(unittest.TestCase):
    def test_map_finds_api_routes_and_csrf_names(self) -> None:
        report = map_page(_Client(), "https://panel.example", "/painel")
        self.assertEqual(report["status"], 200)
        self.assertIn("/api/autolike", report["rutas"])
        self.assertIn("/api/page", report["rutas"])
        self.assertIn("X-XSRF-TOKEN", report["csrf"])
        self.assertIn("csrf-token", report["csrf"])

    def test_replay_redacts_body_and_uses_csrf_cookie(self) -> None:
        client = _Client()
        report = replay(client, "https://panel.example", "GET /api/autolike?uid=1")
        self.assertTrue(report["ok"])
        self.assertNotIn("tok-secreto", report["body"])
        self.assertEqual(client.calls[-1][0], "GET")

    def test_non_get_requires_allow_send(self) -> None:
        client = _Client()
        blocked = replay(client, "https://panel.example", "POST /api/like")
        self.assertEqual(blocked["error"], "envio_requiere_allow_send")
        allowed = replay(
            client, "https://panel.example", "POST /api/like", allow_send=True
        )
        self.assertTrue(allowed["ok"])
        self.assertEqual(client.calls[-1][0], "POST")

    def test_replay_classifies_401_409_419(self) -> None:
        class _StatusClient:
            cookies = {"XSRF-TOKEN": "tok%3D"}

            def __init__(self, status: int) -> None:
                self.status = status
                self.headers: dict = {}

            def request(self, method, url, headers=None):
                self.headers = headers or {}
                return _Response(status=self.status, text="{}")

        for status, error in ((401, "needs_relink"), (409, "cooldown_24h"), (419, "csrf_419")):
            report = replay(_StatusClient(status), "https://panel.example", "GET /api/x")
            self.assertEqual(report["error"], error)
            self.assertFalse(report["ok"])

        client = _StatusClient(200)
        replay(client, "https://panel.example", "POST /api/x", allow_send=True)
        self.assertEqual(client.headers["X-XSRF-TOKEN"], "tok=")

    def test_map_page_401_is_needs_relink(self) -> None:
        class _Unauthorized:
            cookies = {}

            def get(self, url):
                return _Response(status=401)

        report = map_page(_Unauthorized(), "https://panel.example", "/painel")
        self.assertEqual(report["error"], "needs_relink")


if __name__ == "__main__":
    unittest.main()
