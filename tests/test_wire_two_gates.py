"""Las dos puertas de ADR-0007/0008: sonda vs cobro."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.app.wire.contracts import SurfaceContract
from backend.app.wire.gate import allow_charge, allow_dispatch
from backend.app.wire.quota import Quota


def _surface(**overrides) -> SurfaceContract:
    base = dict(
        name="superficie",
        provenance="pendiente",
        billing_enabled=False,
        evidence=(),
        limite_dia=3,
        region_soportada=("US",),
        host="superficie.example",
        url="https://superficie.example/api/send",
    )
    base.update(overrides)
    return SurfaceContract(**base)


class TwoGatesTests(unittest.TestCase):
    def _quota(self, root: Path) -> Quota:
        return Quota(root, today="2026-12-12")

    def test_probe_gate_does_not_require_evidence_or_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(
                _surface(), region="US", quota=self._quota(Path(tmp))
            )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "sonda")

    def test_probe_gate_requires_quota(self) -> None:
        decision = allow_dispatch(_surface(), region="US", quota=None)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "sin_quota")

    def test_probe_gate_requires_declared_daily_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(
                _surface(limite_dia=None), region="US", quota=self._quota(Path(tmp))
            )
        self.assertEqual(decision.reason, "sin_limite_declarado")

    def test_charge_gate_blocks_pending_even_with_positive_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_charge(
                _surface(evidence=("ev",)),
                region="US",
                quota=self._quota(Path(tmp)),
                delta=5,
            )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "procedencia_pendiente")

    def test_charge_gate_blocks_when_billing_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_charge(
                _surface(provenance="observado", billing_enabled=False, evidence=("ev",)),
                region="US",
                quota=self._quota(Path(tmp)),
                delta=5,
            )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "cobro_deshabilitado")

    def test_charge_gate_blocks_without_linked_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_charge(
                _surface(provenance="observado", billing_enabled=True),
                region="US",
                quota=self._quota(Path(tmp)),
                delta=5,
            )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "sin_evidencia")

    def test_charge_gate_blocks_zero_or_missing_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            quota = self._quota(Path(tmp))
            surface = _surface(
                provenance="observado", billing_enabled=True, evidence=("ev",)
            )
            self.assertEqual(
                allow_charge(surface, region="US", quota=quota, delta=0).reason,
                "sin_delta",
            )
            self.assertEqual(
                allow_charge(surface, region="US", quota=quota, delta=None).reason,
                "sin_delta",
            )

    def test_charge_gate_allows_observed_evidence_and_positive_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_charge(
                _surface(provenance="observado", billing_enabled=True, evidence=("ev",)),
                region="US",
                quota=self._quota(Path(tmp)),
                delta=1,
            )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "cobro")

    def test_charge_gate_blocks_when_quota_is_exhausted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            quota = self._quota(Path(tmp))
            surface = _surface(
                provenance="observado",
                billing_enabled=True,
                evidence=("ev",),
                limite_dia=1,
            )
            quota.consume(surface.name)
            decision = allow_charge(surface, region="US", quota=quota, delta=5)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "limite_dia_alcanzado")


if __name__ == "__main__":
    unittest.main()
