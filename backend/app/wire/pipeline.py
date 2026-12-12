"""Flujo principal de la capa ``wire``.

Une las piezas que antes vivían sueltas:

* ``KeyPool`` para credenciales públicas de superficie.
* ``allow_dispatch`` antes de ejecutar y ``allow_charge`` después de medir.
* ``evidence.record`` para dejar rastro de cada sonda.
* Los adaptadores Tier B del registro en un único router.
* Ventana horaria por superficie, cola cuando está cerrada y deduplicación
  ``(uid, superficie, día UTC)``.

El pipeline nunca inventa un ``ok``: el estado y el delta vienen del adaptador y
del medidor independiente. Si falta contrato, ventana o cupo, falla cerrado.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from .contracts import SurfaceContract, load_surface_contracts
from .evidence import EvidenceError, record
from .gate import ChargeDecision, allow_charge, allow_dispatch
from .pending import DailyDedup, PendingQueue
from .quota import Quota, quota_key
from .router import RouterState, TransportAdapter, WireRouter
from .windows import REPO_ROOT, WindowSchedule

DEFAULT_CONTRACT = REPO_ROOT / "contracts" / "mirror.surfaces.yaml"
STATE_ENV = "LIKES999_WIRE_STATE_DIR"
EVIDENCE_ENV = "LIKES999_WIRE_EVIDENCE_DIR"
TERMINAL_STATUSES = ("ok", "rejected", "no_confirmado")


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class RegistryLike(Protocol):
    def ready_adapters(self) -> list[TransportAdapter]: ...

    def get(self, name: str) -> Any: ...


@dataclass(frozen=True)
class SurfaceSelection:
    surface: SurfaceContract
    adapter: TransportAdapter
    open_now: bool
    next_open: dt.datetime | None = None


class WirePipeline:
    def __init__(
        self,
        registry: RegistryLike,
        *,
        contract_path: str | Path | None = None,
        windows: WindowSchedule | None = None,
        state_dir: str | Path | None = None,
        quota: Quota | None = None,
        quota_today: str | None = None,
        vault: Any | None = None,
        router: WireRouter | None = None,
        evidence_root: str | Path | None = None,
        clock=None,
        dedup_day_fn: Callable[[dt.datetime], str] | None = None,
        cooldown_seconds: int = 24 * 60 * 60,
    ) -> None:
        self.registry = registry
        self.contract_path = Path(contract_path or DEFAULT_CONTRACT)
        self.surfaces: dict[str, SurfaceContract] = {
            surface.name: surface for surface in load_surface_contracts(self.contract_path)
        }
        self.windows = windows or WindowSchedule.from_path()
        self._clock = clock or _utcnow
        root = Path(
            state_dir
            or os.environ.get(STATE_ENV)
            or str(Path(tempfile.gettempdir()) / "likes999-wire")
        )
        self.state_dir = root
        self.quota = quota or Quota(root / "quota", today=quota_today)
        self.vault = vault
        self.queue = PendingQueue(root / "pending.json", clock=self._clock)
        self.dedup = DailyDedup(
            root / "dedup.json", clock=self._clock, day_fn=dedup_day_fn
        )
        self.evidence_root = Path(
            evidence_root or os.environ.get(EVIDENCE_ENV) or (root / "evidence")
        )
        self.router = router or self._default_router(root, cooldown_seconds=cooldown_seconds)

    def _default_router(self, root: Path, *, cooldown_seconds: int) -> WireRouter:
        builder = getattr(self.registry, "router", None)
        if callable(builder):
            return builder(state_path=root / "router.json")
        return WireRouter(
            self.registry.ready_adapters(),
            RouterState(root / "router.json", clock=self._clock),
            cooldown_seconds=cooldown_seconds,
            clock=self._clock,
        )

    def surface(self, name: str) -> SurfaceContract | None:
        return self.surfaces.get(str(name or "").strip())

    def _adapter(self, name: str) -> TransportAdapter | None:
        entry = self.registry.get(name)
        adapter = getattr(entry, "adapter", None)
        if adapter is None:
            return None
        try:
            healthy = bool(adapter.health())
        except Exception:
            healthy = False
        return adapter if healthy else None

    def _surface_names(self) -> list[str]:
        names: list[str] = []
        for adapter in self.registry.ready_adapters():
            name = str(getattr(adapter, "name", "") or "").strip()
            if name and name in self.surfaces and name not in names:
                names.append(name)
        return names

    def select_surface(
        self,
        uid: str,
        region: str,
        *,
        requested: str = "",
        now: dt.datetime | None = None,
    ) -> tuple[SurfaceSelection | None, str]:
        moment = now or self._clock()
        target = str(requested or "").strip()
        if target:
            surface = self.surface(target)
            if surface is None:
                return None, "superficie_no_declarada"
            adapter = self._adapter(target)
            if adapter is None:
                return None, "sin_adaptador"
            window = self.windows.get(target)
            return (
                SurfaceSelection(
                    surface=surface,
                    adapter=adapter,
                    open_now=window.is_open(moment),
                    next_open=window.next_open(moment),
                ),
                "",
            )

        available, _discarded = self.router.ordered(uid, region)
        if not available:
            return None, "sin_adaptador"
        open_candidates: list[SurfaceSelection] = []
        closed_candidates: list[SurfaceSelection] = []
        for adapter in available:
            surface = self.surface(adapter.name)
            if surface is None:
                continue
            window = self.windows.get(adapter.name)
            selection = SurfaceSelection(
                surface=surface,
                adapter=adapter,
                open_now=window.is_open(moment),
                next_open=window.next_open(moment),
            )
            (open_candidates if selection.open_now else closed_candidates).append(selection)
        if open_candidates:
            return open_candidates[0], ""
        if closed_candidates:
            closed_candidates.sort(
                key=lambda item: item.next_open or dt.datetime.max.replace(tzinfo=dt.timezone.utc)
            )
            return closed_candidates[0], "ventana_cerrada"
        return None, "sin_superficie"

    def _redacted_request(self, surface: SurfaceContract, result: dict) -> str:
        method = surface.method or "GET"
        return (
            f"# {method} {surface.url}\n"
            f"# host: {surface.host}\n"
            f"# auth: {surface.auth}\n"
            f"# headers: apikey, authorization (valores redactados)\n"
            f"# operation_id: {result.get('operation_id', '')}\n"
        )

    def _capture_evidence(
        self,
        surface: SurfaceContract,
        result: dict,
        *,
        region: str,
    ) -> dict[str, Any]:
        http_status = result.get("http_status")
        if not isinstance(http_status, int):
            return {"status": "omitida", "reason": "sin_http_status"}
        measured = result.get("measured")
        delta = measured if isinstance(measured, int) and measured > 0 else None
        response = json.dumps(
            {
                "status": result.get("status"),
                "http_status": http_status,
                "measured": measured,
                "reported": result.get("reported"),
                "error_code": result.get("error_code", ""),
            },
            ensure_ascii=False,
        )
        try:
            target = record(
                self.evidence_root,
                surface.name,
                request=self._redacted_request(surface, result),
                status=http_status,
                response=response,
                region=region,
                delta=delta,
                operador="wire-pipeline",
            )
        except (EvidenceError, OSError, ValueError) as exc:
            return {"status": "error", "reason": type(exc).__name__}
        return {"status": "capturada", "directory": str(target)}

    def dispatch(
        self,
        uid: str,
        region: str,
        *,
        operation_id: str = "",
        mode: str = "probing",
        surface: str = "",
        now: dt.datetime | None = None,
        queue_if_closed: bool = True,
        turnstile: str = "",
    ) -> dict[str, Any]:
        uid = str(uid or "").strip()
        region = str(region or "").strip().upper()
        op_id = str(operation_id or "").strip()
        moment = now or self._clock()
        if not uid or not region:
            return {
                "status": "entrada_invalida",
                "error_code": "uid_region_requeridos",
                "operation_id": op_id,
            }

        selection, reason = self.select_surface(
            uid, region, requested=surface, now=moment
        )
        if selection is None:
            return {
                "status": "sin_adaptador" if reason in ("sin_adaptador", "sin_superficie") else reason,
                "error_code": reason,
                "operation_id": op_id,
                "attempts": [],
                "discarded": {},
            }

        surface_contract = selection.surface
        name = surface_contract.name
        account = str(getattr(selection.adapter, "account", "") or "").strip()
        duplicate = self.dedup.seen(uid, name, now=moment)
        if duplicate is not None:
            return {
                "status": "duplicado",
                "error_code": "dedup_uid_superficie_dia",
                "surface": name,
                "operation_id": op_id,
                "dedup": duplicate,
                "attempts": [],
                "discarded": {},
            }

        if not selection.open_now:
            queued = None
            if queue_if_closed:
                queued = self.queue.enqueue(
                    uid,
                    region,
                    name,
                    operation_id=op_id,
                    reason="ventana_cerrada",
                )
            return {
                "status": "en_cola",
                "error_code": "ventana_cerrada",
                "surface": name,
                "operation_id": op_id,
                "next_open": selection.next_open.isoformat()
                if selection.next_open
                else None,
                "queued": queued,
                "attempts": [],
                "discarded": {},
            }

        gate = allow_dispatch(
            surface_contract,
            region=region,
            quota=self.quota,
            vault=self.vault,
            account=account,
        )
        if not gate.allowed:
            return {
                "status": "bloqueado_por_puerta",
                "error_code": gate.reason,
                "surface": name,
                "operation_id": op_id,
                "gate": {"allowed": False, "reason": gate.reason},
                "attempts": [],
                "discarded": {},
            }

        result = self.router.send(
            uid, region, operation_id=op_id, only=name, turnstile=turnstile
        )
        status = str(result.get("status") or "")
        attempts = result.get("attempts") or []
        charge: ChargeDecision | None = None
        if status == "ok":
            measured = result.get("measured")
            delta = measured if isinstance(measured, int) else None
            charge = allow_charge(
                surface_contract,
                region=region,
                quota=self.quota,
                delta=delta,
                vault=self.vault,
                account=account,
            )
        if attempts:
            self.quota.consume(quota_key(name, account))
        evidence = self._capture_evidence(surface_contract, result, region=region)
        if status in TERMINAL_STATUSES:
            self.dedup.mark(
                uid,
                name,
                status=status,
                evidence_ref=str(result.get("evidence_ref") or ""),
                now=moment,
            )
        result.update(
            {
                "surface": name,
                "mode": str(mode or "probing"),
                "gate": {"allowed": True, "reason": gate.reason},
                "charge": (
                    {"allowed": charge.allowed, "reason": charge.reason}
                    if charge is not None
                    else None
                ),
                "evidence": evidence,
            }
        )
        return result

    def drain(
        self,
        *,
        now: dt.datetime | None = None,
        mode: str = "probing",
    ) -> list[dict[str, Any]]:
        moment = now or self._clock()
        out: list[dict[str, Any]] = []
        for item in self.queue.pop_ready(self.windows, now=moment):
            result = self.dispatch(
                str(item.get("uid", "")),
                str(item.get("region", "")),
                operation_id=str(item.get("operation_id", "")),
                mode=mode,
                surface=str(item.get("surface", "")),
                now=moment,
                queue_if_closed=False,
            )
            if result.get("status") in (
                "en_cola",
                "bloqueado_por_puerta",
                "sin_adaptador",
                "sin_adaptador_disponible",
            ):
                self.queue.enqueue(
                    str(item.get("uid", "")),
                    str(item.get("region", "")),
                    str(item.get("surface", "")),
                    operation_id=str(item.get("operation_id", "")),
                    reason=str(result.get("error_code") or "reintento"),
                )
            out.append(result)
        return out

    def status(self, *, now: dt.datetime | None = None) -> dict[str, Any]:
        moment = now or self._clock()
        names = self._surface_names()
        return {
            "surfaces": [
                {
                    "name": name,
                    "open": self.windows.is_open(name, moment),
                    "next_open": (
                        self.windows.next_open(name, moment).isoformat()
                        if self.windows.next_open(name, moment)
                        else None
                    ),
                }
                for name in names
            ],
            "pending": self.queue.items(),
            "state_dir": str(self.state_dir),
        }


__all__ = ["DEFAULT_CONTRACT", "SurfaceSelection", "WirePipeline"]
