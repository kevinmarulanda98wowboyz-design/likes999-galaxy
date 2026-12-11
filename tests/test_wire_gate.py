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
        pending = SurfaceContract("chat_comando_like", "pendiente", True, ("delta_1",), 20, ("US",))
        frozen = SurfaceContract("entrega_web_principal", "congelado", True, ("delta_1",), 20, ("US",))
        self.assertFalse(evaluate_charge_gate(pending, likes_before=10, likes_after=15, region="US").allowed)
        self.assertFalse(evaluate_charge_gate(frozen, likes_before=10, likes_after=15, region="US").allowed)

    def test_blocks_without_evidence_or_without_counter_delta(self) -> None:
        no_ev = SurfaceContract("superficie_x", "observado", True, (), 20, ("US",))
        self.assertEqual(evaluate_charge_gate(no_ev, likes_before=10, likes_after=12, region="US").reason, "sin_evidencia")

        with_ev = SurfaceContract("superficie_x", "observado", True, ("ev_01",), 20, ("US",))
        self.assertFalse(evaluate_charge_gate(with_ev, likes_before=10, likes_after=10, region="US").allowed)
        self.assertFalse(evaluate_charge_gate(with_ev, likes_before=10, likes_after=None, region="US").allowed)

    def test_blocks_missing_limit_reached_limit_and_unsupported_region(self) -> None:
        no_limit = SurfaceContract("superficie_sin_lim", "observado", True, ("ev_01",), None, ("US",))
        self.assertEqual(evaluate_charge_gate(no_limit, likes_before=10, likes_after=15, region="US").reason, "sin_limite_declarado")

        valid = SurfaceContract("superficie_valida", "observado", True, ("ev_01",), 2, ("US", "BR"))
        self.assertEqual(evaluate_charge_gate(valid, likes_before=10, likes_after=15, region="EU").reason, "region_no_soportada")

        with tempfile.TemporaryDirectory() as tmpdir:
            q = Quota(Path(tmpdir), today="2026-12-11")
            q.consume("superficie_valida")
            q.consume("superficie_valida")
            self.assertEqual(evaluate_charge_gate(valid, likes_before=10, likes_after=15, quota=q, region="US").reason, "limite_dia_alcanzado")

    def test_allows_when_observed_with_evidence_and_positive_delta(self) -> None:
        valid = SurfaceContract("superficie_valida", "observado", True, ("ev_01",), 5, ("US",))
        decision = evaluate_charge_gate(valid, likes_before=100, likes_after=105, region="US")
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "ok")

if __name__ == "__main__":
    unittest.main()
