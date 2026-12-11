from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import yaml

VALID_STATES = ("observado", "congelado", "pendiente")


@dataclass(frozen=True)
class Route:
    path: str
    estado: str = "pendiente"


def load_routes(path: str | Path) -> list[Route]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    raw_routes = data.get("rutas")
    if not isinstance(raw_routes, list) or not raw_routes:
        raise ValueError("catalogo de rutas vacio")
    out: list[Route] = []
    for item in raw_routes:
        if not isinstance(item, dict):
            raise ValueError("entrada de ruta invalida")
        p = str(item.get("path", "")).strip()
        if not p.startswith("/"):
            raise ValueError(f"ruta invalida: {p!r}")
        est = str(item.get("estado", "pendiente")).strip().lower()
        out.append(Route(path=p, estado=est if est in VALID_STATES else "pendiente"))
    return out
