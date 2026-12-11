"""Pruebas offline de la puerta de cobro y confirmación (ADR-0007)."""

from __future__ import annotations

import unittest

from backend.app.wire.contracts import SurfaceContract
from backend.app.wire.gate import evaluate_charge_gate


class WireGateTests(unittest.TestCase):
    def test_blocks_pending_and_frozen_surfaces(self) -> None:
        pending = SurfaceContract(
            name="chat_comando_like",
            provenance="pendiente",
            billing_enabled=True,
            evidence=("delta_1",),
        )
        frozen = SurfaceContract(
            name="entrega_web_principal",
            provenance="congelado",
            billing_enabled=True,
            evidence=("delta_1",),
        )
        self.assertFalse(evaluate_charge_gate(pending, likes_before=10, likes_after=15).allowed)
        self.assertFalse(evaluate_charge_gate(frozen, likes_before=10, likes_after=15).allowed)

    def test_blocks_without_evidence_or_without_counter_delta(self) -> None:
        no_ev = SurfaceContract(
            name="superficie_x",
            provenance="observado",
            billing_enabled=True,
            evidence=(),
        )
        self.assertEqual(evaluate_charge_gate(no_ev, likes_before=10, likes_after=12).reason, "sin_evidencia")

        with_ev = SurfaceContract(
            name="superficie_x",
            provenance="observado",
            billing_enabled=True,
            evidence=("ev_01",),
        )
        self.assertFalse(evaluate_charge_gate(with_ev, likes_before=10, likes_after=10).allowed)
        self.assertFalse(evaluate_charge_gate(with_ev, likes_before=10, likes_after=None).allowed)

    def test_allows_when_observed_with_evidence_and_positive_delta(self) -> None:
        valid = SurfaceContract(
            name="superficie_valida",
            provenance="observado",
            billing_enabled=True,
            evidence=("ev_01",),
        )
        decision = evaluate_charge_gate(valid, likes_before=100, likes_after=105)
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "ok")


if __name__ == "__main__":
    unittest.main()
