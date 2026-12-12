"""Pruebas de integración del pipeline wire: puertas, cola y deduplicación."""
from __future__ import annotations

import datetime as dt
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from backend.app.wire.pipeline import WirePipeline
from backend.app.wire.quota import Quota
from backend.app.wire.router import AdapterResult, RouterState, WireRouter
from backend.app.wire.windows import SurfaceWindow, Window, WindowSchedule

NOW = dt.datetime(2026, 12, 14, 12, 0, tzinfo=dt.timezone.utc)  # lunes
LATER = dt.datetime(2026, 12, 15, 12, 0, tzinfo=dt.timezone.utc)  # martes


class FakeAdapter:
    def __init__(
        self,
        name: str,
        *,
        result: AdapterResult | None = None,
        limit: int = 5,
        account: str = "",
    ) -> None:
        self.name = name
        self.cost = 1
        self.regions = ("US",)
        self.limite_dia = limit
        self.account = account
        self.tier = "B"
        self.authorized = True
        self.authorization_reference = "docs/wire/evidence/x/README.md"
        self.result = result or AdapterResult(
            status="ok", reported=10, measured=5, evidence_ref="ev", http_status=200
        )
        self.calls: list[tuple[str, str, str]] = []

    def health(self) -> bool:
        return True

    def send(self, uid: str, region: str, *, operation_id: str = "") -> AdapterResult:
        self.calls.append((uid, region, operation_id))
        return self.result


class FakeRegistry:
    def __init__(self, adapters: list[FakeAdapter]) -> None:
        self.adapters = adapters

    def ready_adapters(self) -> list[FakeAdapter]:
        return list(self.adapters)

    def get(self, name: str):
        for adapter in self.adapters:
            if adapter.name == name:
                return SimpleNamespace(adapter=adapter)
        return None


def _contract(
    path: Path,
    *,
    alpha_limit: int = 5,
    alpha_provenance: str = "pendiente",
    alpha_billing: bool = False,
    alpha_evidence: tuple[str, ...] = (),
) -> Path:
    evidence = "[" + ", ".join(alpha_evidence) + "]"
    path.write_text(
        "version: 1\n"
        "procedencia_por_defecto: pendiente\n"
        "superficies:\n"
        "  - nombre: alpha\n"
        f"    procedencia: {alpha_provenance}\n"
        f"    habilitado_cobro: {'true' if alpha_billing else 'false'}\n"
        "    host: alpha.example\n"
        "    metodo: POST\n"
        "    url: https://alpha.example/api/send\n"
        f"    evidencia: {evidence}\n"
        f"    limite_dia: {alpha_limit}\n"
        "    region_soportada: [US]\n"
        "  - nombre: beta\n"
        "    procedencia: pendiente\n"
        "    habilitado_cobro: false\n"
        "    host: beta.example\n"
        "    metodo: POST\n"
        "    url: https://beta.example/api/send\n"
        "    evidencia: []\n"
        "    limite_dia: 5\n"
        "    region_soportada: [US]\n",
        encoding="utf-8",
    )
    return path


class WirePipelineTests(unittest.TestCase):
    def _pipeline(self, **contract_kwargs):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        contract = _contract(root / "mirror.surfaces.yaml", **contract_kwargs)
        alpha = FakeAdapter("alpha")
        beta = FakeAdapter("beta")
        registry = FakeRegistry([alpha, beta])
        state = RouterState(root / "router.json", clock=lambda: NOW)
        router = WireRouter([alpha, beta], state, cooldown_seconds=0, clock=lambda: NOW)
        schedule = WindowSchedule(
            {
                "alpha": SurfaceWindow("alpha"),
                "beta": SurfaceWindow(
                    "beta", windows=(Window(days=(1,)),)
                ),  # solo martes
            }
        )
        pipeline = WirePipeline(
            registry,
            contract_path=contract,
            windows=schedule,
            state_dir=root / "state",
            quota=Quota(root / "quota", today="2026-12-14"),
            router=router,
            clock=lambda: NOW,
        )
        return pipeline, alpha, beta, root

    def test_dispatch_records_dedup_evidence_and_charge_preview(self) -> None:
        pipeline, alpha, _beta, root = self._pipeline()
        result = pipeline.dispatch("u1", "US", surface="alpha", operation_id="op-1")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["surface"], "alpha")
        self.assertEqual(result["gate"]["allowed"], True)
        self.assertEqual(result["charge"]["allowed"], False)
        self.assertEqual(result["charge"]["reason"], "procedencia_pendiente")
        self.assertEqual(result["evidence"]["status"], "capturada")
        self.assertTrue((Path(result["evidence"]["directory"]) / "meta.yaml").is_file())
        self.assertEqual(len(alpha.calls), 1)

        again = pipeline.dispatch("u1", "US", surface="alpha", operation_id="op-2")
        self.assertEqual(again["status"], "duplicado")
        self.assertEqual(again["error_code"], "dedup_uid_superficie_dia")
        self.assertEqual(len(alpha.calls), 1)

    def test_closed_surface_queues_and_drain_dispatches_later(self) -> None:
        pipeline, _alpha, beta, _root = self._pipeline()
        queued = pipeline.dispatch("u2", "US", surface="beta")
        self.assertEqual(queued["status"], "en_cola")
        self.assertEqual(queued["error_code"], "ventana_cerrada")
        self.assertEqual(len(pipeline.queue), 1)

        drained = pipeline.drain(now=LATER)
        self.assertEqual(len(drained), 1)
        self.assertEqual(drained[0]["status"], "ok")
        self.assertEqual(len(beta.calls), 1)
        self.assertEqual(len(pipeline.queue), 0)

    def test_quota_is_mandatory_and_blocks_when_exhausted(self) -> None:
        pipeline, alpha, _beta, _root = self._pipeline(alpha_limit=1)
        pipeline.quota.consume("alpha")
        blocked = pipeline.dispatch("u3", "US", surface="alpha")
        self.assertEqual(blocked["status"], "bloqueado_por_puerta")
        self.assertEqual(blocked["error_code"], "limite_dia_alcanzado")
        self.assertEqual(alpha.calls, [])

    def test_quota_is_per_adapter_account(self) -> None:
        pipeline, alpha, _beta, _root = self._pipeline(alpha_limit=1)
        alpha.account = "cuenta-a"
        pipeline.quota.consume("alpha:cuenta-a")
        blocked = pipeline.dispatch("u7", "US", surface="alpha")
        self.assertEqual(blocked["error_code"], "limite_dia_alcanzado")
        self.assertEqual(alpha.calls, [])

        alpha.account = "cuenta-b"
        allowed = pipeline.dispatch("u8", "US", surface="alpha")
        self.assertEqual(allowed["status"], "ok")
        self.assertEqual(len(alpha.calls), 1)

    def test_charge_only_after_observed_evidence_and_positive_delta(self) -> None:
        pipeline, _alpha, _beta, _root = self._pipeline(
            alpha_provenance="observado",
            alpha_billing=True,
            alpha_evidence=("docs/wire/evidence/alpha/2026-12-12/README.md",),
        )
        result = pipeline.dispatch("u4", "US", surface="alpha", mode="live")
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["charge"]["allowed"])
        self.assertEqual(result["charge"]["reason"], "cobro")

    def test_drain_requeues_when_gate_blocks(self) -> None:
        pipeline, alpha, beta, _root = self._pipeline(alpha_limit=1)
        pipeline.dispatch("u6", "US", surface="beta")  # beta abre el martes
        for _ in range(5):
            pipeline.quota.consume("beta")
        drained = pipeline.drain(now=LATER)
        self.assertEqual(len(drained), 1)
        self.assertEqual(drained[0]["status"], "bloqueado_por_puerta")
        self.assertEqual(len(pipeline.queue), 1)
        self.assertEqual(beta.calls, [])
        self.assertEqual(alpha.calls, [])

    def test_pending_surface_never_charges(self) -> None:
        pipeline, _alpha, _beta, _root = self._pipeline()
        result = pipeline.dispatch("u5", "US", surface="alpha", mode="live")
        self.assertEqual(result["status"], "ok")
        self.assertFalse(result["charge"]["allowed"])


if __name__ == "__main__":
    unittest.main()
