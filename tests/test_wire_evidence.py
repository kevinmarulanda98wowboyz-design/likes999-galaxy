"""Pruebas de backend/app/wire/evidence.py y tools/wire_promote.py."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.app.wire.contracts import load_surface_contracts
from backend.app.wire.evidence import EvidenceError, record
from tools import wire_promote

CONTRACT = """version: 1
superficies:
  - name: hyperlikesff
    host: hyperlikesff.com
    url: /api/v1/like
    method: GET
    procedencia: pendiente
    habilitado_cobro: false
    evidencia: []
    sha256: []
    limite_dia: 25
    region_soportada: [US, NA, SAC, BR]
  - name: likesffx
    host: likesffx.com
    url: /api/likes/send
    method: POST
    procedencia: pendiente
    habilitado_cobro: false
    evidencia: []
    sha256: []
    limite_dia: 1
    region_soportada: []
"""


def _evidence(root: Path, meta: str) -> Path:
    ev = root / "docs/wire/evidence/hyperlikesff/2026-12-11"
    ev.mkdir(parents=True)
    (ev / "request.curl").write_text(
        'curl -s "https://hyperlikesff.com/api/v1/like?key=<TOKEN_REDACTADO>"\n',
        encoding="utf-8",
    )
    (ev / "response.txt").write_text(
        'HTTP 200\n{"ok":true,"likes_antes":100,"likes_despues":320}\n',
        encoding="utf-8",
    )
    (ev / "meta.yaml").write_text(meta, encoding="utf-8")
    return ev


class WireEvidenceTests(unittest.TestCase):
    def test_record_capture_writes_the_three_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "docs/wire/evidence"
            target = record(
                root,
                "hyperlikesff",
                request='curl -s "https://hyperlikesff.com/api/v1/like?key=<TOKEN_REDACTADO>"\n',
                status=200,
                response='{"ok":true,"likes_antes":100,"likes_despues":320}\n',
                region="US",
                delta=220,
            )
            self.assertTrue((target / "request.curl").is_file())
            self.assertTrue((target / "response.txt").is_file())
            self.assertTrue((target / "meta.yaml").is_file())
            self.assertIn("delta: 220", (target / "meta.yaml").read_text(encoding="utf-8"))

    def test_capture_then_promote_closes_the_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contract = root / "mirror.surfaces.yaml"
            contract.write_text(CONTRACT, encoding="utf-8")
            ev = record(
                root / "evidence",
                "hyperlikesff",
                request="curl https://hyperlikesff.com/api/v1/like?key=<TOKEN_REDACTADO>\n",
                status=200,
                response='{"likes_antes":100,"likes_despues":320}\n',
                delta=220,
            )
            result = record(contract, "hyperlikesff", ev)
            self.assertTrue(result.promoted)
            self.assertIn("procedencia: observado", contract.read_text(encoding="utf-8"))

    def test_record_promotes_and_links_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contract = root / "mirror.surfaces.yaml"
            contract.write_text(CONTRACT, encoding="utf-8")
            ev = _evidence(
                root,
                "status: observado\nhttp_status_check: 200\nhttp_status_like: 200\ndelta: 220\n",
            )
            result = record(contract, "hyperlikesff", ev)
            self.assertTrue(result.promoted)
            surfaces = {s.name: s for s in load_surface_contracts(contract)}
            self.assertEqual(surfaces["hyperlikesff"].provenance, "observado")
            self.assertTrue(surfaces["hyperlikesff"].billing_enabled)
            self.assertEqual(len(surfaces["hyperlikesff"].evidence), 3)
            self.assertEqual(len(surfaces["hyperlikesff"].sha256), 3)
            self.assertEqual(surfaces["likesffx"].provenance, "pendiente")

    def test_record_rejects_without_2xx_or_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contract = root / "mirror.surfaces.yaml"
            contract.write_text(CONTRACT, encoding="utf-8")
            ev = _evidence(
                root,
                "status: sin_key\nhttp_status_check: null\nhttp_status_like: null\ndelta: null\n",
            )
            with self.assertRaises(EvidenceError):
                record(contract, "hyperlikesff", ev)
            self.assertIn("procedencia: pendiente", contract.read_text(encoding="utf-8"))

    def test_dry_run_does_not_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contract = root / "mirror.surfaces.yaml"
            contract.write_text(CONTRACT, encoding="utf-8")
            ev = _evidence(
                root,
                "status: observado\nhttp_status_check: 200\nhttp_status_like: 200\ndelta: 220\n",
            )
            result = record(contract, "hyperlikesff", ev, dry_run=True)
            self.assertFalse(result.promoted)
            self.assertIn("procedencia: pendiente", contract.read_text(encoding="utf-8"))

    def test_promote_tool_delegates_to_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contract = root / "mirror.surfaces.yaml"
            contract.write_text(CONTRACT, encoding="utf-8")
            ev = _evidence(
                root,
                "status: observado\nhttp_status_check: 200\nhttp_status_like: 200\ndelta: 220\n",
            )
            result = wire_promote.promote(contract, "hyperlikesff", ev)
            self.assertEqual(result["surface"], "hyperlikesff")
            self.assertEqual(len(result["evidence"]), 3)
            self.assertIn("procedencia: observado", contract.read_text(encoding="utf-8"))

    def test_promote_tool_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contract = root / "mirror.surfaces.yaml"
            contract.write_text(CONTRACT, encoding="utf-8")
            ev = _evidence(
                root,
                "status: sin_key\nhttp_status_check: null\nhttp_status_like: null\ndelta: null\n",
            )
            with self.assertRaises(SystemExit):
                wire_promote.promote(contract, "hyperlikesff", ev)


if __name__ == "__main__":
    unittest.main()
