"""Pruebas offline para catálogo de rutas y cuota diaria (ADR-0007)."""
from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from backend.app.wire.quota import Quota
from backend.app.wire.routes import load_routes

class WireRoutesAndQuotaTests(unittest.TestCase):
    def test_routes_validation_and_invalid_state_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p_empty = Path(tmpdir) / "empty.yaml"
            p_empty.write_text("rutas: []\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_routes(p_empty)

            p_bad = Path(tmpdir) / "bad.yaml"
            p_bad.write_text("rutas:\n  - { path: GetMailList, estado: pendiente }\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_routes(p_bad)

            p_ok = Path(tmpdir) / "ok.yaml"
            p_ok.write_text("rutas:\n  - { path: /GetMailList, estado: inventado }\n  - { path: /ClaimMail, estado: congelado }\n", encoding="utf-8")
            routes = load_routes(p_ok)
            self.assertEqual(len(routes), 2)
            self.assertEqual(routes[0].estado, "pendiente")
            self.assertEqual(routes[1].estado, "congelado")

    def test_quota_consume_remaining_and_day_rollover(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            q1 = Quota(root, today="2026-12-11")
            self.assertEqual(q1.remaining("surf_a", 3), 3)
            self.assertEqual(q1.consume("surf_a"), 1)
            self.assertEqual(q1.remaining("surf_a", 3), 2)

            q2 = Quota(root, today="2026-12-12")
            self.assertEqual(q2.used("surf_a"), 0)
            self.assertEqual(q2.remaining("surf_a", 3), 3)

if __name__ == "__main__":
    unittest.main()
