"""Pruebas offline de la puerta de cobro y confirmación (ADR-0007)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.app.wire.contracts import SurfaceContract
from backend.app.wire.gate import evaluate_charge_gate
from backend.app.wire.quota import Quota


class WireGateTests(unittest.TestCase):
    def test_blocks_pending_and_frozen_surfaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            q = Quota(Path(tmpdir), today="2026-12-11")
            pending = SurfaceContract("chat_comando_like", "pendiente", True, ("delta_1",), 20, ("US",))
            frozen = SurfaceContract("entrega_web_principal", "congelado", True, ("delta_1",), 20, ("US",))
            self.assertFalse(evaluate_charge_gate(pending, likes_before=10, likes_after=15, quota=q, region="US").allowed)
            self.assertFalse(evaluate_charge_gate(frozen, likes_before=10, likes_after=15, quota=q, region="US").allowed)

    def test_blocks_without_evidence_or_without_counter_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            q = Quota(Path(tmpdir), today="2026-12-11")
            no_ev = SurfaceContract("superficie_x", "observado", True, (), 20, ("US",))
            self.assertEqual(evaluate_charge_gate(no_ev, likes_before=10, likes_after=12, quota=q, region="US").reason, "sin_evidencia")

            with_ev = SurfaceContract("superficie_x", "observado", True, ("ev_01",), 20, ("US",))
            self.assertFalse(evaluate_charge_gate(with_ev, likes_before=10, likes_after=10, quota=q, region="US").allowed)
            self.assertFalse(evaluate_charge_gate(with_ev, likes_before=10, likes_after=None, quota=q, region="US").allowed)

    def test_evidence_on_disk_not_linked_in_contract_remains_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ev_dir = root / "docs/wire/evidence/hyperlikesff/2026-12-11"
            ev_dir.mkdir(parents=True)
            for fname in ("request.curl", "response.txt", "meta.yaml"):
                (ev_dir / fname).write_text("sample", encoding="utf-8")
            unlinked = SurfaceContract("hyperlikesff", "observado", True, (), 20, ("US",))
            q = Quota(root / "quota", today="2026-12-11")
            decision = evaluate_charge_gate(unlinked, likes_before=10, likes_after=15, quota=q, region="US")
            self.assertFalse(decision.allowed)
            self.assertEqual(decision.reason, "sin_evidencia")

    def test_blocks_missing_limit_reached_limit_and_unsupported_region(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            q = Quota(Path(tmpdir), today="2026-12-11")
            no_limit = SurfaceContract("superficie_sin_lim", "observado", True, ("ev_01",), None, ("US",))
            self.assertEqual(evaluate_charge_gate(no_limit, likes_before=10, likes_after=15, quota=q, region="US").reason, "sin_limite_declarado")

            valid = SurfaceContract("superficie_valida", "observado", True, ("ev_01",), 2, ("US", "BR"))
            self.assertEqual(evaluate_charge_gate(valid, likes_before=10, likes_after=15, quota=q, region="EU").reason, "region_no_soportada")

            q.consume("superficie_valida")
            q.consume("superficie_valida")
            self.assertEqual(evaluate_charge_gate(valid, likes_before=10, likes_after=15, quota=q, region="US").reason, "limite_dia_alcanzado")

    def test_allows_when_observed_with_evidence_and_positive_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            q = Quota(Path(tmpdir), today="2026-12-11")
            valid = SurfaceContract("superficie_valida", "observado", True, ("ev_01",), 5, ("US",))
            decision = evaluate_charge_gate(valid, likes_before=100, likes_after=105, quota=q, region="US")
            self.assertTrue(decision.allowed)
            self.assertEqual(decision.reason, "ok")


if __name__ == "__main__":
    unittest.main()
