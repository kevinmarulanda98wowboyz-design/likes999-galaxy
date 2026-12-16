"""ADR-0011: auth de operador (session_cookie / api_key) en wire.

Pruebas offline: no abren red, no usan credenciales reales y no escriben fuera
de directorios temporales.
"""

from __future__ import annotations

import datetime as dt
import stat
import tempfile
import unittest
from pathlib import Path

from cryptography.fernet import Fernet

from backend.app.wire.contracts import SurfaceContract, load_surface_contracts
from backend.app.wire.gate import allow_dispatch
from backend.app.wire.panel import (
    PanelAuth,
    PanelAuthError,
    PanelCaptureSession,
    auth_for_surface,
    capture,
    cookie_header_from_file,
    csrf_from_cookie,
    extract_csrf_token,
    fetch_csrf_token,
    join_url,
    redact_text,
)
from backend.app.wire.quota import Quota
from backend.app.wire.vault import WireVault

NOW = dt.datetime(2026, 12, 13, 12, 0, tzinfo=dt.timezone.utc)
REPO_ROOT = Path(__file__).resolve().parent.parent


def _surface(**overrides) -> SurfaceContract:
    data = dict(
        name="likeffbr_panel",
        provenance="pendiente",
        billing_enabled=False,
        evidence=(),
        limite_dia=1,
        region_soportada=("BR",),
        host="likeff.com.br",
        url="https://likeff.com.br/painel/autolike",
        method="GET",
        auth="session_cookie",
        titularidad="operador",
    )
    data.update(overrides)
    return SurfaceContract(**data)


class _VaultMixin:
    def _vault(self) -> WireVault:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self._tmp = Path(tmp.name)
        return WireVault(
            self._tmp / "vault.json",
            key=Fernet.generate_key().decode(),
            clock=lambda: NOW,
        )


class ContractAuthTests(unittest.TestCase):
    def test_contract_accepts_operator_auth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "surfaces.yaml"
            path.write_text(
                "version: 1\nsuperficies:\n"
                "  - nombre: cookie\n    host: a.example\n    url: https://a.example/x\n"
                "    auth: session_cookie\n    limite_dia: 1\n    region_soportada: [BR]\n"
                "  - nombre: key\n    host: b.example\n    url: https://b.example/y\n"
                "    auth: api_key\n    limite_dia: 1\n    region_soportada: [BR]\n"
                "  - nombre: raro\n    host: c.example\n    url: https://c.example/z\n"
                "    auth: otra_cosa\n    limite_dia: 1\n    region_soportada: [BR]\n",
                encoding="utf-8",
            )
            surfaces = {item.name: item for item in load_surface_contracts(path)}
        self.assertEqual(surfaces["cookie"].auth, "session_cookie")
        self.assertEqual(surfaces["key"].auth, "api_key")
        self.assertEqual(surfaces["raro"].auth, "none")

    def test_likeffbr_surfaces_are_declared(self) -> None:
        surfaces = {s.name: s for s in load_surface_contracts(
            REPO_ROOT / "contracts" / "mirror.surfaces.yaml"
        )}
        self.assertEqual(surfaces["likeffbr_panel"].auth, "session_cookie")
        self.assertEqual(surfaces["likeffbr_panel"].titularidad, "operador")
        self.assertEqual(surfaces["likeffbr"].auth, "api_key")


class VaultOperatorAuthTests(_VaultMixin, unittest.TestCase):
    def test_session_cookie_is_encrypted_and_single_surface(self) -> None:
        vault = self._vault()
        vault.put_session_cookie("likeffbr_panel", "sid=secreto", ttl=300)
        self.assertEqual(vault.get_session_cookie("likeffbr_panel"), "sid=secreto")
        self.assertIsNone(vault.get_session_cookie("otra"))
        raw = (self._tmp / "vault.json").read_text(encoding="utf-8")
        self.assertNotIn("sid=secreto", raw)
        mode = stat.S_IMODE((self._tmp / "vault.json").stat().st_mode)
        self.assertEqual(mode, 0o600)

    def test_expired_session_needs_relink(self) -> None:
        vault = self._vault()
        vault.put_session_cookie(
            "likeffbr_panel", "sid=viejo", expires_at=NOW - dt.timedelta(seconds=1)
        )
        self.assertEqual(vault.session_cookie_status("likeffbr_panel"), "needs_relink")
        self.assertIsNone(vault.get_session_cookie("likeffbr_panel"))
        self.assertTrue(vault.expired("session_cookie", "likeffbr_panel"))
        self.assertTrue(vault.needs_relink("session_cookie", "likeffbr_panel"))
        self.assertFalse(vault.valid("session_cookie", "likeffbr_panel"))

    def test_api_key_is_encrypted(self) -> None:
        vault = self._vault()
        vault.put_api_key("likeffbr", "lk_secreto")
        self.assertEqual(vault.get_api_key("likeffbr"), "lk_secreto")
        raw = (self._tmp / "vault.json").read_text(encoding="utf-8")
        self.assertNotIn("lk_secreto", raw)
        self.assertTrue(vault.valid("api_key", "likeffbr"))

    def test_generic_auth_secret_roundtrip(self) -> None:
        vault = self._vault()
        vault.put_auth_secret("supabase_jwt", "likeffx", "jwt-secreto")
        self.assertEqual(vault.get_auth_secret("supabase_jwt", "likeffx"), "jwt-secreto")
        self.assertTrue(vault.valid("supabase_jwt", "likeffx"))


class GateOperatorAuthTests(_VaultMixin, unittest.TestCase):
    def _quota(self, tmp: str) -> Quota:
        return Quota(Path(tmp), today="2026-12-13")

    def test_active_cookie_allows_probe(self) -> None:
        vault = self._vault()
        vault.put_session_cookie("likeffbr_panel", "sid=ok", ttl=300)
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(
                _surface(), region="BR", quota=self._quota(tmp), vault=vault
            )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "sonda")

    def test_expired_cookie_is_needs_relink(self) -> None:
        vault = self._vault()
        vault.put_session_cookie(
            "likeffbr_panel", "sid=viejo", expires_at=NOW - dt.timedelta(seconds=1)
        )
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(
                _surface(), region="BR", quota=self._quota(tmp), vault=vault
            )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "needs_relink")

    def test_missing_cookie_is_sin_auth(self) -> None:
        vault = self._vault()
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(
                _surface(), region="BR", quota=self._quota(tmp), vault=vault
            )
        self.assertEqual(decision.reason, "sin_auth")

    def test_api_key_surface(self) -> None:
        vault = self._vault()
        with tempfile.TemporaryDirectory() as tmp:
            blocked = allow_dispatch(
                _surface(name="likeffbr", auth="api_key"),
                region="BR",
                quota=self._quota(tmp),
                vault=vault,
            )
            self.assertEqual(blocked.reason, "sin_auth")
            vault.put_api_key("likeffbr", "lk_ok")
            allowed = allow_dispatch(
                _surface(name="likeffbr", auth="api_key"),
                region="BR",
                quota=self._quota(tmp),
                vault=vault,
            )
        self.assertTrue(allowed.allowed)

    def test_explicit_operator_cookie_allows_probe_without_vault(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(
                _surface(),
                region="BR",
                quota=self._quota(tmp),
                provided_auth="session_cookie",
            )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "sonda")

    def test_explicit_auth_must_match_the_surface(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(
                _surface(),
                region="BR",
                quota=self._quota(tmp),
                provided_auth="api_key",
            )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "sin_auth")


class _Response:
    def __init__(self, status: int = 200, text: str = '{"ok": true}') -> None:
        self.status_code = status
        self.text = text


class PanelCaptureTests(_VaultMixin, unittest.TestCase):
    def test_auth_for_surface_reads_vault_and_reports_relink(self) -> None:
        vault = self._vault()
        with self.assertRaises(PanelAuthError) as missing:
            auth_for_surface(_surface(), vault=vault)
        self.assertEqual(missing.exception.code, "sin_auth")

        vault.put_session_cookie("likeffbr_panel", "sid=ok", ttl=300)
        auth = auth_for_surface(_surface(), vault=vault)
        self.assertEqual(auth.kind, "session_cookie")
        self.assertEqual(auth.source, "vault")

        vault.put_session_cookie(
            "likeffbr_panel", "sid=viejo", expires_at=NOW - dt.timedelta(seconds=1)
        )
        with self.assertRaises(PanelAuthError) as expired:
            auth_for_surface(_surface(), vault=vault)
        self.assertEqual(expired.exception.code, "needs_relink")

    def test_capture_redacts_cookie_and_body(self) -> None:
        calls: list[dict] = []

        def transport(method, url, **kwargs):
            calls.append({"method": method, "url": url, **kwargs})
            return _Response(text='{"token":"tok-secreto","likes":3}')

        from backend.app.wire.panel import PanelAuth

        result = capture(
            _surface(),
            PanelAuth("session_cookie", "sid=secreto", "explicita"),
            transport=transport,
        )
        self.assertEqual(calls[0]["method"], "GET")
        self.assertEqual(calls[0]["headers"]["Cookie"], "sid=secreto")
        self.assertEqual(result.headers["Cookie"], "<REDACTADO>")
        self.assertNotIn("sid=secreto", result.request_curl)
        self.assertNotIn("tok-secreto", result.body)
        self.assertIn("<REDACTADO>", result.body)

    def test_401_on_cookie_marks_needs_relink(self) -> None:
        vault = self._vault()
        vault.put_session_cookie("likeffbr_panel", "sid=ok", ttl=300)

        def transport(method, url, **kwargs):
            return _Response(status=401, text='{"error":"sessao"}')

        result = capture(
            _surface(),
            PanelAuth("session_cookie", "sid=ok", "vault"),
            transport=transport,
            vault=vault,
        )
        self.assertEqual(result.error, "needs_relink")
        self.assertTrue(result.needs_relink)
        self.assertEqual(vault.session_cookie_status("likeffbr_panel"), "needs_relink")

    def test_409_is_cooldown_not_broken_route(self) -> None:
        def transport(method, url, **kwargs):
            return _Response(status=409, text='{"error":"cooldown"}')

        result = capture(
            _surface(),
            PanelAuth("session_cookie", "sid=ok", "explicita"),
            transport=transport,
        )
        self.assertEqual(result.error, "cooldown_24h")
        self.assertTrue(result.cooldown)

    def test_419_is_csrf_error(self) -> None:
        def transport(method, url, **kwargs):
            return _Response(status=419, text="CSRF token mismatch")

        result = capture(
            _surface(),
            PanelAuth("session_cookie", "sid=ok", "explicita"),
            transport=transport,
            method="POST",
        )
        self.assertEqual(result.error, "csrf_419")

    def test_csrf_header_is_sent_and_redacted(self) -> None:
        calls: list[dict] = []

        def transport(method, url, **kwargs):
            calls.append(kwargs)
            return _Response()

        result = capture(
            _surface(),
            PanelAuth("session_cookie", "sid=ok", "explicita"),
            transport=transport,
            method="POST",
            csrf="csrf-secreto",
        )
        self.assertEqual(calls[0]["headers"]["X-XSRF-TOKEN"], "csrf-secreto")
        self.assertEqual(result.headers["X-XSRF-TOKEN"], "<REDACTADO>")
        self.assertNotIn("csrf-secreto", result.request_curl)

    def test_csrf_from_cookie_is_url_decoded(self) -> None:
        self.assertEqual(
            csrf_from_cookie("session=abc; XSRF-TOKEN=abc%3D%3D"),
            "abc==",
        )

    def test_csrf_is_taken_from_cookie_when_not_passed(self) -> None:
        calls: list[dict] = []

        def transport(method, url, **kwargs):
            calls.append(kwargs)
            return _Response()

        capture(
            _surface(),
            PanelAuth("session_cookie", "session=abc; XSRF-TOKEN=tok%3D", "explicita"),
            transport=transport,
            method="POST",
        )
        self.assertEqual(calls[0]["headers"]["X-XSRF-TOKEN"], "tok=")

    def test_csrf_is_extracted_from_form_and_meta(self) -> None:
        self.assertEqual(
            extract_csrf_token('<input type="hidden" name="_csrf" value="tok">'),
            ("tok", "_csrf"),
        )
        self.assertEqual(
            extract_csrf_token('<meta name="csrf-token" content="meta">'),
            ("meta", "csrf-token"),
        )

    def test_fetch_csrf_token_does_a_free_get(self) -> None:
        calls: list[dict] = []

        def transport(method, url, **kwargs):
            calls.append({"method": method, "url": url, **kwargs})
            return _Response(text='<input name="_csrf" value="tok">')

        token, field = fetch_csrf_token(
            _surface(),
            PanelAuth("session_cookie", "sid=ok", "explicita"),
            url="/painel/autolike",
            transport=transport,
        )
        self.assertEqual((token, field), ("tok", "_csrf"))
        self.assertEqual(calls[0]["method"], "GET")
        self.assertEqual(calls[0]["headers"]["Cookie"], "sid=ok")

    def test_form_body_is_sent_and_redacted(self) -> None:
        calls: list[dict] = []

        def transport(method, url, **kwargs):
            calls.append(kwargs)
            return _Response()

        result = capture(
            _surface(),
            PanelAuth("session_cookie", "sid=ok", "explicita"),
            transport=transport,
            method="POST",
            form_body={"uid": "123", "regiao": "BR"},
        )
        self.assertEqual(calls[0]["data"], {"uid": "123", "regiao": "BR"})
        self.assertIsNone(calls[0]["json"])
        self.assertIn("uid=123", result.request_curl)

    def test_get_is_free_and_send_is_one_per_test(self) -> None:
        calls: list[str] = []

        def transport(method, url, **kwargs):
            calls.append(f"{method} {url}")
            return _Response()

        from backend.app.wire.panel import PanelAuth

        with tempfile.TemporaryDirectory() as tmp:
            quota = Quota(Path(tmp), today="2026-12-13")
            session = PanelCaptureSession(
                _surface(),
                PanelAuth("session_cookie", "sid=ok", "explicita"),
                quota=quota,
                transport=transport,
            )
            first = session.get("/painel/autolike")
            second = session.get("/painel/chaves")
            self.assertTrue(first.ok)
            self.assertTrue(second.ok)
            self.assertEqual(quota.used("likeffbr_panel"), 0)

            sent = session.send("/v1/like", method="GET", params={"uid": "123"})
            self.assertTrue(sent.ok)
            self.assertEqual(quota.used("likeffbr_panel"), 1)

            again = session.send("/v1/like", method="GET", params={"uid": "123"})
            self.assertEqual(again.error, "un_envio_por_prueba")
            self.assertEqual(quota.used("likeffbr_panel"), 1)

    def test_netscape_cookies_file_becomes_cookie_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cookies.txt"
            path.write_text(
                "# Netscape HTTP Cookie File\n"
                ".likeff.com.br\tTRUE\t/\tFALSE\t1893456000\tsession\tabc123\n",
                encoding="utf-8",
            )
            header = cookie_header_from_file(str(path))
        self.assertEqual(header, "session=abc123")

    def test_join_url_keeps_host_and_replaces_path(self) -> None:
        self.assertEqual(
            join_url("https://likeff.com.br/painel/autolike", "/v1/info?uid=1"),
            "https://likeff.com.br/v1/info?uid=1",
        )
        self.assertEqual(
            join_url("https://likeff.com.br", "painel/chaves"),
            "https://likeff.com.br/painel/chaves",
        )

    def test_redact_text_removes_json_and_pair_secrets(self) -> None:
        text = '{"access_token":"abc","note":"token=def"}'
        clean = redact_text(text)
        self.assertNotIn("abc", clean)
        self.assertNotIn("def", clean)


class PanelCaptureCliTests(unittest.TestCase):
    def test_cookie_only_send_dry_run_does_not_require_vault(self) -> None:
        import io
        import json
        from contextlib import redirect_stdout

        from tools.panel_capture import main

        with tempfile.TemporaryDirectory() as tmp:
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(
                    [
                        "--surface",
                        "likeffbr_panel",
                        "--cookie",
                        "sid=operador",
                        "--get",
                        "/painel/autolike",
                        "--send",
                        "/painel/autolike/novo",
                        "--form",
                        "uid=123456789",
                        "--form",
                        "regiao=BR",
                        "--state-dir",
                        tmp,
                        "--dry-run",
                        "--json",
                    ]
                )
        self.assertEqual(code, 0, output.getvalue())
        rows = json.loads(output.getvalue())
        self.assertTrue(any(row.get("envio") for row in rows))


if __name__ == "__main__":
    unittest.main()
