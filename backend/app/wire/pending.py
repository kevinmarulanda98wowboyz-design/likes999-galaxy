"""Cola de despachos pendientes y deduplicación diaria.

La cola guarda solicitudes cuya superficie está cerrada por ventana horaria. La
deduplicación usa la llave ``(uid, superficie, día UTC)``: un mismo UID no se
envía dos veces a la misma superficie el mismo día, ni por la ruta directa ni al
drenar la cola.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from .windows import WindowSchedule


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _day(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%d")


def _atomic_write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _load(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        data = {}
    return data if isinstance(data, dict) else {}


@dataclass(frozen=True)
class PendingItem:
    uid: str
    region: str
    surface: str
    operation_id: str = ""
    reason: str = "ventana_cerrada"
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "uid": self.uid,
            "region": self.region,
            "surface": self.surface,
            "operation_id": self.operation_id,
            "reason": self.reason,
            "created_at": self.created_at,
        }


class PendingQueue:
    def __init__(self, path: str | Path, *, clock=None) -> None:
        self.path = Path(path)
        self._clock = clock or _utcnow
        self._lock = threading.RLock()
        self._data: dict[str, Any] = _load(self.path)
        self._data.setdefault("items", [])

    def _items(self) -> list[dict[str, Any]]:
        items = self._data.get("items")
        return items if isinstance(items, list) else []

    def enqueue(
        self,
        uid: str,
        region: str,
        surface: str,
        *,
        operation_id: str = "",
        reason: str = "ventana_cerrada",
    ) -> dict[str, Any]:
        uid = str(uid or "").strip()
        region = str(region or "").strip().upper()
        surface = str(surface or "").strip()
        if not uid or not region or not surface:
            raise ValueError("uid, region y surface son obligatorios")
        with self._lock:
            for item in self._items():
                if (
                    str(item.get("uid", "")) == uid
                    and str(item.get("region", "")) == region
                    and str(item.get("surface", "")) == surface
                ):
                    return dict(item)
            item = PendingItem(
                uid=uid,
                region=region,
                surface=surface,
                operation_id=str(operation_id or ""),
                reason=str(reason or "ventana_cerrada"),
                created_at=self._clock().astimezone(dt.timezone.utc).isoformat(),
            ).to_dict()
            self._data.setdefault("items", []).append(item)
            _atomic_write(self.path, self._data)
            return dict(item)

    def items(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._items()]

    def pending_for(self, uid: str, surface: str | None = None) -> list[dict[str, Any]]:
        uid = str(uid or "").strip()
        target = str(surface or "").strip()
        return [
            item
            for item in self.items()
            if str(item.get("uid", "")) == uid
            and (not target or str(item.get("surface", "")) == target)
        ]

    def pop_ready(
        self,
        schedule: WindowSchedule,
        *,
        now: dt.datetime | None = None,
    ) -> list[dict[str, Any]]:
        moment = now or self._clock()
        with self._lock:
            ready: list[dict[str, Any]] = []
            kept: list[dict[str, Any]] = []
            for item in self._items():
                if schedule.is_open(str(item.get("surface", "")), moment):
                    ready.append(dict(item))
                else:
                    kept.append(item)
            if ready:
                self._data["items"] = kept
                _atomic_write(self.path, self._data)
            return ready

    def __len__(self) -> int:
        return len(self.items())


class DailyDedup:
    """Marca ``(uid, superficie, día)`` ya despachados.

    El día es UTC por defecto. Un llamador puede aportar ``day_fn`` cuando el
    proveedor reinicia su ciclo a otra hora (likesffx lo hace a las 13:00 BRT).
    """

    def __init__(
        self,
        path: str | Path,
        *,
        clock=None,
        day_fn: Callable[[dt.datetime], str] | None = None,
        keep_days: int = 3,
    ) -> None:
        self.path = Path(path)
        self._clock = clock or _utcnow
        self._day = day_fn or _day
        self.keep_days = max(1, int(keep_days))
        self._lock = threading.RLock()
        self._data: dict[str, Any] = _load(self.path)
        self._data.setdefault("seen", {})

    def _key(self, uid: str, surface: str, moment: dt.datetime) -> str:
        return f"{self._day(moment)}|{str(uid or '').strip()}|{str(surface or '').strip()}"

    def seen(
        self,
        uid: str,
        surface: str,
        *,
        now: dt.datetime | None = None,
    ) -> dict[str, Any] | None:
        moment = now or self._clock()
        with self._lock:
            entry = self._data.get("seen", {}).get(self._key(uid, surface, moment))
            return dict(entry) if isinstance(entry, dict) else None

    def mark(
        self,
        uid: str,
        surface: str,
        *,
        status: str = "",
        evidence_ref: str = "",
        now: dt.datetime | None = None,
    ) -> dict[str, Any]:
        moment = now or self._clock()
        key = self._key(uid, surface, moment)
        entry = {
            "uid": str(uid or "").strip(),
            "surface": str(surface or "").strip(),
            "day": self._day(moment),
            "status": str(status or ""),
            "evidence_ref": str(evidence_ref or ""),
            "at": moment.astimezone(dt.timezone.utc).isoformat(),
        }
        with self._lock:
            self._data.setdefault("seen", {})[key] = entry
            self._prune(moment)
            _atomic_write(self.path, self._data)
        return dict(entry)

    def _prune(self, moment: dt.datetime) -> None:
        cutoff = self._day(moment - dt.timedelta(days=self.keep_days))
        seen = self._data.get("seen", {})
        if not isinstance(seen, dict):
            self._data["seen"] = {}
            return
        self._data["seen"] = {
            key: value
            for key, value in seen.items()
            if str(key).split("|", 1)[0] >= cutoff
        }

    def items(self) -> Iterable[dict[str, Any]]:
        with self._lock:
            return [
                dict(value)
                for value in self._data.get("seen", {}).values()
                if isinstance(value, dict)
            ]


__all__ = ["DailyDedup", "PendingItem", "PendingQueue"]
