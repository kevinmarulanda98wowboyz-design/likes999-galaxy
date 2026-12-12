"""Router de transporte para superficies no oficiales (ADR-0007).

Ordena adaptadores por coste ascendente y fidelidad descendente, descarta los
que no pueden atender el UID/región y solo pasa al siguiente ante un error
reintentable. No hay fallback silencioso a ``simulated``.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


@dataclass(frozen=True)
class AdapterResult:
    """Resultado de un adaptador. ``reported`` no es una medición."""

    reported: int | None = None
    measured: int | None = None
    evidence_ref: str = ""
    status: str = "ok"
    error_code: str = ""
    retryable: bool = False
    http_status: int | None = None
    raw: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "reported": self.reported,
            "measured": self.measured,
            "evidence_ref": self.evidence_ref,
            "status": self.status,
            "error_code": self.error_code,
            "retryable": self.retryable,
            "http_status": self.http_status,
        }


class TransportAdapter(Protocol):
    name: str
    cost: int
    regions: tuple[str, ...]
    limite_dia: int

    def health(self) -> bool: ...

    def send(self, uid: str, region: str, *, operation_id: str = "") -> AdapterResult: ...


class RouterState:
    """Estado JSON del router: salud, cupo, cooldown y fidelidad.

    No guarda tokens. Cada envío deja ``reported`` y ``measured`` para calcular
    ``fidelidad = measured / reported``.
    """

    def __init__(self, path: str | Path, *, clock: Callable[[], dt.datetime] | None = None) -> None:
        self.path = Path(path)
        self._clock = clock or _utcnow
        self._lock = threading.RLock()
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("adapters", {})
        return data

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def _adapter(self, name: str) -> dict[str, Any]:
        adapters = self._data.setdefault("adapters", {})
        entry = adapters.setdefault(name, {})
        entry.setdefault("healthy", True)
        entry.setdefault("used", {})
        entry.setdefault("cooldowns", {})
        entry.setdefault("fidelity", 0.0)
        entry.setdefault("history", [])
        return entry

    def used_today(self, name: str, now: dt.datetime | None = None) -> int:
        day = (now or self._clock()).astimezone(dt.timezone.utc).strftime("%Y-%m-%d")
        with self._lock:
            return int(self._adapter(name)["used"].get(day, 0))

    def consume(self, name: str, now: dt.datetime | None = None) -> int:
        day = (now or self._clock()).astimezone(dt.timezone.utc).strftime("%Y-%m-%d")
        with self._lock:
            entry = self._adapter(name)
            entry["used"][day] = int(entry["used"].get(day, 0)) + 1
            self._save()
            return int(entry["used"][day])

    def healthy(self, name: str) -> bool:
        with self._lock:
            return bool(self._adapter(name).get("healthy", True))

    def mark_unhealthy(self, name: str) -> None:
        with self._lock:
            self._adapter(name)["healthy"] = False
            self._save()

    def mark_healthy(self, name: str) -> None:
        with self._lock:
            self._adapter(name)["healthy"] = True
            self._save()

    def cooldown_active(self, name: str, uid: str, now: dt.datetime | None = None) -> bool:
        with self._lock:
            until = str(self._adapter(name).get("cooldowns", {}).get(uid, "") or "")
        if not until:
            return False
        try:
            moment = dt.datetime.fromisoformat(until)
        except ValueError:
            return False
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=dt.timezone.utc)
        return moment > (now or self._clock()).astimezone(dt.timezone.utc)

    def set_cooldown(
        self, name: str, uid: str, seconds: int, now: dt.datetime | None = None
    ) -> None:
        if int(seconds) <= 0:
            return
        until = (now or self._clock()).astimezone(dt.timezone.utc) + dt.timedelta(seconds=int(seconds))
        with self._lock:
            self._adapter(name)["cooldowns"][uid] = until.isoformat()
            self._save()

    def fidelity(self, name: str) -> float:
        with self._lock:
            return float(self._adapter(name).get("fidelity", 0.0) or 0.0)

    def record(
        self,
        name: str,
        uid: str,
        region: str,
        reported: int | None,
        measured: int | None,
        evidence_ref: str = "",
        now: dt.datetime | None = None,
    ) -> float | None:
        fidelity = None
        if isinstance(reported, int) and isinstance(measured, int) and reported > 0:
            fidelity = max(0.0, measured / reported)
        with self._lock:
            entry = self._adapter(name)
            if fidelity is not None:
                entry["fidelity"] = fidelity
            entry["history"].append(
                {
                    "uid": uid,
                    "region": region,
                    "reported": reported,
                    "measured": measured,
                    "fidelity": fidelity,
                    "evidence_ref": evidence_ref,
                    "at": (now or self._clock()).astimezone(dt.timezone.utc).isoformat(),
                }
            )
            entry["history"] = entry["history"][-50:]
            self._save()
        return fidelity


class WireRouter:
    """Router fail-closed sobre adaptadores reales.

    ``allow_simulated`` existe solo para tests explícitos: por defecto un
    adaptador llamado ``simulated`` se filtra y nunca recibe un envío.
    """

    def __init__(
        self,
        adapters: list[TransportAdapter],
        state: RouterState,
        *,
        cooldown_seconds: int = 24 * 60 * 60,
        allow_simulated: bool = False,
        clock: Callable[[], dt.datetime] | None = None,
    ) -> None:
        self.adapters = [
            adapter for adapter in adapters if allow_simulated or adapter.name != "simulated"
        ]
        self.state = state
        self.cooldown_seconds = max(0, int(cooldown_seconds))
        self._clock = clock or _utcnow

    def discard_reason(self, adapter: TransportAdapter, uid: str, region: str) -> str:
        tier = str(getattr(adapter, "tier", "") or "").upper()
        if tier == "C":
            return "tier_c"
        if getattr(adapter, "authorized", True) is False:
            return "no_autorizado"
        if tier in ("A", "B") and not str(
            getattr(adapter, "authorization_reference", "") or ""
        ).strip():
            return "sin_referencia"
        try:
            healthy = bool(adapter.health())
        except Exception:
            healthy = False
        if not healthy or not self.state.healthy(adapter.name):
            return "salud"
        limit = int(getattr(adapter, "limite_dia", 0) or 0)
        if limit <= 0:
            return "sin_limite"
        if self.state.used_today(adapter.name, self._clock()) >= limit:
            return "limite_dia"
        regions = tuple(getattr(adapter, "regions", ()) or ())
        if regions and region.strip().upper() not in [str(r).upper() for r in regions]:
            return "region"
        if self.state.cooldown_active(adapter.name, uid, self._clock()):
            return "cooldown_uid"
        return ""

    def ordered(
        self,
        uid: str,
        region: str,
        *,
        only: str | None = None,
    ) -> tuple[list[TransportAdapter], dict[str, str]]:
        available: list[TransportAdapter] = []
        discarded: dict[str, str] = {}
        target = str(only or "").strip()
        for adapter in self.adapters:
            if target and adapter.name != target:
                continue
            reason = self.discard_reason(adapter, uid, region)
            if reason:
                discarded[adapter.name] = reason
            else:
                available.append(adapter)
        available.sort(key=lambda a: (int(a.cost), -self.state.fidelity(a.name)))
        return available, discarded

    def send(
        self,
        uid: str,
        region: str,
        *,
        operation_id: str = "",
        only: str | None = None,
        turnstile: str = "",
    ) -> dict:
        uid = str(uid or "").strip()
        region = str(region or "").strip().upper()
        op_id = str(operation_id or "").strip() or f"wire-{uuid.uuid4().hex}"
        if not uid or not region:
            return {
                "status": "entrada_invalida",
                "reported": None,
                "evidence_ref": "",
                "error_code": "uid_region_requeridos",
                "operation_id": op_id,
                "attempts": [],
                "discarded": {},
            }

        available, discarded = self.ordered(uid, region, only=only)
        attempts: list[dict] = []
        if not available:
            return {
                "status": "sin_adaptador",
                "reported": None,
                "evidence_ref": "",
                "error_code": "sin_adaptador",
                "http_status": None,
                "operation_id": op_id,
                "attempts": attempts,
                "discarded": discarded,
            }

        for adapter in available:
            try:
                kwargs = {"operation_id": op_id}
                if turnstile and getattr(adapter, "accepts_turnstile", False):
                    kwargs["turnstile"] = turnstile
                result = adapter.send(uid, region, **kwargs)
            except Exception as exc:  # un adaptador roto no tumba el router
                result = AdapterResult(
                    status="retryable",
                    retryable=True,
                    error_code=f"excepcion:{type(exc).__name__}",
                )
            attempts.append(
                {
                    "adapter": adapter.name,
                    "status": result.status,
                    "error_code": result.error_code,
                    "http_status": result.http_status,
                }
            )
            if result.retryable:
                self.state.mark_unhealthy(adapter.name)
                continue
            self.state.consume(adapter.name, self._clock())
            fidelity = self.state.record(
                adapter.name,
                uid,
                region,
                result.reported,
                result.measured,
                result.evidence_ref,
                self._clock(),
            )
            if result.status == "ok":
                self.state.mark_healthy(adapter.name)
                self.state.set_cooldown(adapter.name, uid, self.cooldown_seconds, self._clock())
            return {
                "status": result.status or "ok",
                "reported": result.reported,
                "measured": result.measured,
                "evidence_ref": result.evidence_ref,
                "error_code": result.error_code,
                "http_status": result.http_status,
                "retryable": result.retryable,
                "adapter": adapter.name,
                "fidelity": fidelity if fidelity is not None else self.state.fidelity(adapter.name),
                "operation_id": op_id,
                "attempts": attempts,
                "discarded": discarded,
            }

        return {
            "status": "sin_adaptador_disponible",
            "reported": None,
            "evidence_ref": "",
            "error_code": "todos_reintentables",
            "http_status": None,
            "operation_id": op_id,
            "attempts": attempts,
            "discarded": discarded,
        }


__all__ = [
    "AdapterResult",
    "RouterState",
    "TransportAdapter",
    "WireRouter",
]
