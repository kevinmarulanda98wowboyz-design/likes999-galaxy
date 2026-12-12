"""Pruebas offline de la sonda de interruptor y del wrapper de constantes."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.wire.contracts import load_surface_contracts
from backend.app.wire.quota import Quota
from tools.harvest import consts
from tools.harvest.switch_probe import probe

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "contracts" / "mirror.surfaces.yaml"
ANON = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.012345678901234567890123456789"


def _surface(name: str):
    return next(item for item in load_surface_contracts(CONTRACT) if item.name == name)


class _Response:
    status_code = 200
    text = "ok"


class SwitchProbeTests(unittest.TestCase):
    def test_dry_run_uses_contract_and_dispatch_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = probe(
                _surface("likeff"),
                uid="123",
                region="US",
                dry_run=True,
                quota=Quota(Path(tmp)),
            )
        self.assertEqual(report["estado"], "dry_run")
        self.assertEqual(report["method"], "POST")
        self.assertTrue(report["url"].startswith("https://"))
        self.assertEqual(report["gate"], {"allowed": True, "reason": "sonda"})

    def test_unsupported_region_is_blocked_before_network(self) -> None:
        def fail_transport(*args, **kwargs):
            raise AssertionError("no debe abrir red")

        with tempfile.TemporaryDirectory() as tmp:
            report = probe(
                _surface("likeff"),
                uid="123",
                region="XX",
                quota=Quota(Path(tmp)),
                transport=fail_transport,
            )
        self.assertEqual(report["estado"], "bloqueado")
        self.assertEqual(report["gate"]["reason"], "region_no_soportada")

    def test_likesff_uses_the_contract_get_method(self) -> None:
        calls: list[tuple[str, str, dict]] = []

        def fake_transport(method, url, **kwargs):
            calls.append((method, url, kwargs))
            return _Response()

        with tempfile.TemporaryDirectory() as tmp:
            quota = Quota(Path(tmp))
            report = probe(
                _surface("likesff"),
                uid="123",
                region="US",
                quota=quota,
                transport=fake_transport,
            )
            self.assertEqual(report["estado"], "acepta")
            self.assertEqual(quota.used("likesff"), 1)
        self.assertEqual(calls[0][0], "GET")
        self.assertIn("params", calls[0][2])
        self.assertNotIn("json", calls[0][2])

    def test_unknown_surface_in_contract_returns_error(self) -> None:
        from tools.harvest.switch_probe import main

        with tempfile.TemporaryDirectory() as tmp:
            contract = Path(tmp) / "contract.yaml"
            contract.write_text(
                "version: 1\nsuperficies:\n  - nombre: alpha\n    host: a.example\n"
                "    url: https://a.example/x\n    limite_dia: 1\n"
                "    region_soportada: [US]\n",
                encoding="utf-8",
            )
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(
                    [
                        "--surface",
                        "likeff",
                        "--uid",
                        "123",
                        "--contract",
                        str(contract),
                    ]
                )
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(out.getvalue())["estado"], "error")


class ConstsWrapperTests(unittest.TestCase):
    def test_reports_supabase_jwt_without_duplicating_the_extractor(self) -> None:
        html = (
            '<html><script>window.__k="'
            f'{ANON}";window.__u="https://abcdefghijklmnopqrst.supabase.co";'
            "</script></html>"
        )

        def fake_fetch(url, *, timeout=25.0, headers=None):
            if url.endswith("/auth/v1/settings"):
                return 200, ""
            return 200, html

        out = io.StringIO()
        with mock.patch.object(consts, "fetch", fake_fetch), mock.patch.object(
            sys, "argv", ["consts.py", "https://likesffx.com"]
        ), contextlib.redirect_stdout(out):
            rc = consts.main()
        report = json.loads(out.getvalue())
        self.assertEqual(rc, 0)
        self.assertIn(ANON, report["supabase_jwt"])
        self.assertTrue(report["validado"][ANON[:12]])


if __name__ == "__main__":
    unittest.main()
