"""Tests del router de transporte: orden, descarte, fallback y fidelidad."""

from __future__ import annotations

import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend.app.wire.router import AdapterResult, RouterState, WireRouter

NOW = dt.datetime(2026, 12, 11, 12, 0, tzinfo=dt.timezone.utc)


class FakeAdapter:
    def __init__(
        self,
        name: str,
        *,
        cost: int = 1,
        regions: tuple[str, ...] = (),
        limite_dia: int = 10,
        result: AdapterResult | None = None,
        health: bool = True,
    ) -> None:
        self.name = name
        self.cost = cost
        self.regions = regions
        self.limite_dia = limite_dia
        self.result = result or AdapterResult(reported=220, measured=100, evidence_ref=f"ev-{name}")
        self.health_value = health
        self.calls: list[tuple[str, str, str]] = []

    def health(self) -> bool:
        return self.health_value

    def send(self, uid: str, region: str, *, operation_id: str = "") -> AdapterResult:
        self.calls.append((uid, region, operation_id))
        return self.result


class WireRouterTests(unittest.TestCase):
    def _router(self, adapters, *, cooldown_seconds=3600, allow_simulated=False):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        state = RouterState(Path(self.tmp.name) / "state.json", clock=lambda: NOW)
        return WireRouter(
            adapters,
            state,
            cooldown_seconds=cooldown_seconds,
            allow_simulated=allow_simulated,
            clock=lambda: NOW,
        )

    def test_order_by_cost_asc_then_fidelity_desc(self) -> None:
        a = FakeAdapter("a", cost=2)
        b = FakeAdapter("b", cost=1)
        c = FakeAdapter("c", cost=1)
        router = self._router([a, b, c])
        router.state.record("a", "u", "US", 100, 90)
        router.state.record("b", "u", "US", 100, 50)
        router.state.record("c", "u", "US", 100, 90)
        ordered, discarded = router.ordered("u", "US")
        self.assertEqual([x.name for x in ordered], ["c", "b", "a"])
        self.assertEqual(discarded, {})

    def test_discards_limit_region_cooldown_and_health(self) -> None:
        limited = FakeAdapter("limited", limite_dia=1)
        wrong_region = FakeAdapter("wrong_region", regions=("BR",))
        cooled = FakeAdapter("cooled")
        sick = FakeAdapter("sick", health=False)
        router = self._router([limited, wrong_region, cooled, sick])
        router.state.consume("limited", NOW)
        router.state.set_cooldown("cooled", "u", 3600, NOW)
        ordered, discarded = router.ordered("u", "US")
        self.assertEqual([x.name for x in ordered], [])
        self.assertEqual(discarded["limited"], "limite_dia")
        self.assertEqual(discarded["wrong_region"], "region")
        self.assertEqual(discarded["cooled"], "cooldown_uid")
        self.assertEqual(discarded["sick"], "salud")

    def test_retryable_error_goes_to_next_and_marks_adapter(self) -> None:
        failing = FakeAdapter(
            "a",
            cost=1,
            result=AdapterResult(status="retryable", retryable=True, error_code="cloudflare_403", http_status=403),
        )
        good = FakeAdapter("b", cost=2, result=AdapterResult(reported=220, measured=100, evidence_ref="ev-b"))
        router = self._router([failing, good])
        result = router.send("u", "US")
        self.assertEqual(result["adapter"], "b")
        self.assertEqual(result["reported"], 220)
        self.assertFalse(router.state.healthy("a"))
        self.assertEqual(len(failing.calls), 1)
        self.assertEqual(len(good.calls), 1)
        self.assertEqual(result["attempts"][0]["error_code"], "cloudflare_403")

    def test_non_retryable_error_does_not_try_next(self) -> None:
        rejected = FakeAdapter(
            "a",
            cost=1,
            result=AdapterResult(status="rejected", retryable=False, error_code="uid_invalido", http_status=400),
        )
        good = FakeAdapter("b", cost=2)
        router = self._router([rejected, good])
        result = router.send("u", "US")
        self.assertEqual(result["adapter"], "a")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(good.calls, [])

    def test_no_silent_simulated_fallback(self) -> None:
        simulated = FakeAdapter("simulated", cost=0, result=AdapterResult(reported=999, measured=999, evidence_ref="sim"))
        router = self._router([simulated], allow_simulated=False)
        result = router.send("u", "US")
        self.assertEqual(result["status"], "sin_adaptador")
        self.assertEqual(simulated.calls, [])
        explicit = self._router([simulated], allow_simulated=True)
        result = explicit.send("u", "US")
        self.assertEqual(result["adapter"], "simulated")
        self.assertEqual(len(simulated.calls), 1)

    def test_fidelity_is_measured_over_reported_and_used(self) -> None:
        a = FakeAdapter("a", cost=1, result=AdapterResult(reported=220, measured=100, evidence_ref="ev-a"))
        b = FakeAdapter("b", cost=1, result=AdapterResult(reported=220, measured=200, evidence_ref="ev-b"))
        router = self._router([a, b])
        router.state.record("a", "u", "US", 220, 100)
        router.state.record("b", "u", "US", 220, 200)
        ordered, _ = router.ordered("u", "US")
        self.assertEqual([x.name for x in ordered], ["b", "a"])
        result = router.send("u", "US")
        self.assertEqual(result["adapter"], "b")
        self.assertAlmostEqual(result["fidelity"], 200 / 220)

    def test_cooldown_after_success_skips_same_adapter(self) -> None:
        a = FakeAdapter("a", cost=1)
        router = self._router([a])
        first = router.send("u", "US")
        self.assertEqual(first["adapter"], "a")
        second = router.send("u", "US")
        self.assertEqual(second["status"], "sin_adaptador")
        self.assertEqual(second["discarded"]["a"], "cooldown_uid")
        self.assertEqual(len(a.calls), 1)

    def test_invalid_input_fails_closed(self) -> None:
        a = FakeAdapter("a")
        router = self._router([a])
        result = router.send("", "US")
        self.assertEqual(result["status"], "entrada_invalida")
        self.assertEqual(a.calls, [])


if __name__ == "__main__":
    unittest.main()
