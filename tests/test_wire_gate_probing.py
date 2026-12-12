"""Pruebas de las dos puertas de ADR-0008."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.app.wire.contracts import SurfaceContract
from backend.app.wire.gate import allow_charge, allow_dispatch
from backend.app.wire.quota import Quota


def _surface(**overrides):
    data = {
        "name": "hyperlikesff",
        "provenance": "pendiente",
        "billing_enabled": False,
        "evidence": (),
        "limite_dia": 10,
        "region_soportada": ("US",),
        "host": "hyperlikesff.com",
        "url": "/api/v1/like",
    }
    data.update(overrides)
    return SurfaceContract(**data)


class WireGateProbingTests(unittest.TestCase):
    def _quota(self, tmp: str) -> Quota:
        return Quota(Path(tmp), today="2026-12-11")

    def test_dispatch_allows_pending_without_evidence_or_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(_surface(), region="US", quota=self._quota(tmp))
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "sonda")

    def test_dispatch_does_not_require_observed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_dispatch(
                _surface(provenance="probing"), region="US", quota=self._quota(tmp)
            )
        self.assertTrue(decision.allowed)

    def test_dispatch_requires_endpoint(self) -> None:
        decision = allow_dispatch(_surface(host=""), region="US")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "sin_host_url")

    def test_dispatch_requires_quota(self) -> None:
        decision = allow_dispatch(_surface(), region="US")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "sin_quota")

    def test_dispatch_requires_region_and_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            quota = self._quota(tmp)
            self.assertEqual(
                allow_dispatch(_surface(), region="BR", quota=quota).reason,
                "region_no_soportada",
            )
            self.assertEqual(
                allow_dispatch(_surface(limite_dia=None), region="US", quota=quota).reason,
                "sin_limite_declarado",
            )

    def test_quota_is_per_account(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            quota = self._quota(tmp)
            quota.consume("hyperlikesff:cuenta-a")
            blocked = allow_dispatch(
                _surface(limite_dia=1), region="US", quota=quota, account="cuenta-a"
            )
            self.assertEqual(blocked.reason, "limite_dia_alcanzado")
            other = allow_dispatch(
                _surface(limite_dia=1), region="US", quota=quota, account="cuenta-b"
            )
            self.assertTrue(other.allowed)

    def test_charge_requires_observed_evidence_and_delta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            quota = self._quota(tmp)
            pending = _surface()
            self.assertEqual(
                allow_charge(pending, region="US", quota=quota, delta=5).reason,
                "procedencia_pendiente",
            )

            observed = _surface(provenance="observado", billing_enabled=True)
            self.assertEqual(
                allow_charge(observed, region="US", quota=quota, delta=5).reason,
                "sin_evidencia",
            )

            with_ev = _surface(
                provenance="observado", billing_enabled=True, evidence=("ev",)
            )
            self.assertEqual(
                allow_charge(with_ev, region="US", quota=quota, delta=0).reason,
                "sin_delta",
            )
            self.assertTrue(
                allow_charge(with_ev, region="US", quota=quota, delta=1).allowed
            )

    def test_charge_requires_billing_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_charge(
                _surface(provenance="observado", evidence=("ev",)),
                region="US",
                quota=self._quota(tmp),
                delta=5,
            )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "cobro_deshabilitado")

    def test_charge_accepts_before_after(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decision = allow_charge(
                _surface(provenance="observado", billing_enabled=True, evidence=("ev",)),
                region="US",
                quota=self._quota(tmp),
                likes_before=10,
                likes_after=11,
            )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "cobro")


if __name__ == "__main__":
    unittest.main()
