"""Idempotencia de operaciones wire: un operationId se ejecuta una vez."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any


class IdempotencyStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            data = {}
        return data if isinstance(data, dict) else {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def get(self, key: str) -> dict | None:
        with self._lock:
            value = self._data.get(str(key or ""))
            return dict(value) if isinstance(value, dict) else None

    def put(self, key: str, value: dict) -> None:
        with self._lock:
            self._data[str(key)] = dict(value)
            self._save()

    def __contains__(self, key: str) -> bool:
        return self.get(key) is not None


__all__ = ["IdempotencyStore"]
