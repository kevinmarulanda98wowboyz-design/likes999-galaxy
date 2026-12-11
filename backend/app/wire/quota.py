from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path


class Quota:
    def __init__(self, root: str | Path, today: str | None = None) -> None:
        self.root = Path(root)
        self.today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _p(self, name: str) -> Path:
        return self.root / f"{self.today}__{name}.json"

    def used(self, name: str) -> int:
        try:
            data = json.loads(self._p(name).read_text(encoding="utf-8"))
            return int(data.get("used", 0))
        except (OSError, ValueError, TypeError):
            return 0

    def remaining(self, name: str, limit: int | None) -> int | None:
        if not limit:
            return None
        return max(0, int(limit) - self.used(name))

    def consume(self, name: str) -> int:
        self.root.mkdir(parents=True, exist_ok=True)
        n = self.used(name) + 1
        self._p(name).write_text(json.dumps({"used": n}), encoding="utf-8")
        return n
