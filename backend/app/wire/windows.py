"""Ventanas horarias de las superficies de transporte.

Cada superficie declara una o varias franjas. Una superficie sin entrada en
``config/wire_windows.yaml`` se considera abierta todo el día para no romper el
comportamiento anterior. Las franjas se evalúan en la zona indicada y se
convierten a UTC al calcular la próxima apertura.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _repo_root() -> Path:
    module = Path(__file__).resolve()
    for parent in module.parents:
        if (parent / "config" / "providers.yaml").exists() or (parent / ".git").exists():
            return parent
    return module.parents[3]


REPO_ROOT = _repo_root()
DEFAULT_CONFIG = REPO_ROOT / "config" / "wire_windows.yaml"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _parse_time(value: object, default: dt.time) -> dt.time:
    text = str(value or "").strip()
    if not text:
        return default
    try:
        hour, minute = text.split(":", 1)
        return dt.time(int(hour), int(minute))
    except (TypeError, ValueError):
        return default


def _parse_days(value: object) -> tuple[int, ...]:
    if value is None:
        return tuple(range(7))
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return tuple(range(7))
        return tuple(int(part) for part in text.split(",") if part.strip().isdigit())
    if isinstance(value, (list, tuple)):
        days = []
        for item in value:
            try:
                day = int(item)
            except (TypeError, ValueError):
                continue
            if 0 <= day <= 6:
                days.append(day)
        return tuple(sorted(set(days)))
    return tuple(range(7))


def _zone(name: str) -> dt.tzinfo:
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return dt.timezone.utc


@dataclass(frozen=True)
class Window:
    start: dt.time = dt.time(0, 0)
    end: dt.time = dt.time(23, 59, 59)
    days: tuple[int, ...] = tuple(range(7))

    def _inside_same_day(self, moment: dt.datetime) -> bool:
        current = moment.time()
        if self.start == self.end:
            return True
        if self.start < self.end:
            return self.start <= current < self.end
        # Franja nocturna: empieza hoy y termina mañana.
        return current >= self.start

    def _inside_next_day(self, moment: dt.datetime) -> bool:
        if self.start < self.end or self.start == self.end:
            return False
        return moment.time() < self.end

    def is_open(self, moment: dt.datetime) -> bool:
        if moment.weekday() in self.days and self._inside_same_day(moment):
            return True
        previous = (moment.weekday() - 1) % 7
        return previous in self.days and self._inside_next_day(moment)

    def next_open(self, moment: dt.datetime) -> dt.datetime | None:
        if self.is_open(moment):
            return moment
        base = moment.replace(second=0, microsecond=0)
        for offset in range(0, 8):
            day = (base + dt.timedelta(days=offset)).date()
            if day.weekday() not in self.days:
                continue
            candidate = dt.datetime.combine(day, self.start, tzinfo=moment.tzinfo)
            if candidate > moment:
                return candidate
        return None


@dataclass(frozen=True)
class SurfaceWindow:
    name: str
    timezone: str = "UTC"
    closed: bool = False
    windows: tuple[Window, ...] = field(default_factory=lambda: (Window(),))

    def _local(self, moment: dt.datetime) -> dt.datetime:
        return moment.astimezone(_zone(self.timezone))

    def is_open(self, moment: dt.datetime | None = None) -> bool:
        if self.closed:
            return False
        local = self._local(moment or _utcnow())
        return any(window.is_open(local) for window in self.windows)

    def next_open(self, moment: dt.datetime | None = None) -> dt.datetime | None:
        if self.closed:
            return None
        local = self._local(moment or _utcnow())
        if self.is_open(local):
            return local.astimezone(dt.timezone.utc)
        candidates = [
            candidate
            for window in self.windows
            if (candidate := window.next_open(local)) is not None
        ]
        if not candidates:
            return None
        return min(candidates).astimezone(dt.timezone.utc)


class WindowSchedule:
    """Catálogo de ventanas por superficie."""

    def __init__(self, windows: dict[str, SurfaceWindow] | None = None) -> None:
        self._windows = dict(windows or {})

    @classmethod
    def from_path(cls, path: str | Path | None = None) -> "WindowSchedule":
        config_path = Path(path or DEFAULT_CONFIG)
        if not config_path.exists():
            return cls()
        try:
            import yaml  # type: ignore[import-not-found]

            data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except Exception:
            return cls()
        if not isinstance(data, dict):
            return cls()
        default = data.get("por_defecto") if isinstance(data.get("por_defecto"), dict) else {}
        raw_items = data.get("ventanas") if isinstance(data.get("ventanas"), dict) else {}
        out: dict[str, SurfaceWindow] = {}
        for name, item in raw_items.items():
            if not isinstance(item, dict):
                continue
            zone = str(item.get("zona") or default.get("zona") or "UTC")
            closed = bool(item.get("cerrada", False))
            raw_ranges = item.get("franjas")
            if not isinstance(raw_ranges, list) or not raw_ranges:
                raw_ranges = [item]
            windows: list[Window] = []
            for raw in raw_ranges:
                if not isinstance(raw, dict):
                    continue
                windows.append(
                    Window(
                        start=_parse_time(raw.get("inicio"), dt.time(0, 0)),
                        end=_parse_time(raw.get("fin"), dt.time(23, 59, 59)),
                        days=_parse_days(raw.get("dias")),
                    )
                )
            out[str(name)] = SurfaceWindow(
                name=str(name),
                timezone=zone,
                closed=closed,
                windows=tuple(windows or [Window()]),
            )
        return cls(out)

    def get(self, name: str) -> SurfaceWindow:
        return self._windows.get(str(name or ""), SurfaceWindow(name=str(name or "")))

    def is_open(self, name: str, moment: dt.datetime | None = None) -> bool:
        return self.get(name).is_open(moment)

    def next_open(self, name: str, moment: dt.datetime | None = None) -> dt.datetime | None:
        return self.get(name).next_open(moment)

    def open_names(self, names: Iterable[str], moment: dt.datetime | None = None) -> list[str]:
        return [name for name in names if self.is_open(name, moment)]

    def soonest(self, names: Iterable[str], moment: dt.datetime | None = None) -> tuple[str, dt.datetime] | None:
        candidates: list[tuple[str, dt.datetime]] = []
        for name in names:
            moment_open = self.next_open(name, moment)
            if moment_open is not None:
                candidates.append((name, moment_open))
        if not candidates:
            return None
        return min(candidates, key=lambda pair: pair[1])


__all__ = [
    "DEFAULT_CONFIG",
    "SurfaceWindow",
    "Window",
    "WindowSchedule",
]
