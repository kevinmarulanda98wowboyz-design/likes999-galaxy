"""Endpoints de proveedores resueltos desde ``contracts/mirror.surfaces.yaml``.

ADR-0007 exige que host y URL salgan del contrato, no de constantes duplicadas
en cada proveedor. Si el contrato falta, la resolución devuelve cadena vacía y
el proveedor falla cerrado.
"""
from __future__ import annotations

import urllib.parse
from pathlib import Path

from ..wire.contracts import load_surface_contracts


def _repo_root() -> Path:
    module = Path(__file__).resolve()
    for parent in module.parents:
        if (parent / "contracts" / "mirror.surfaces.yaml").exists():
            return parent
    return module.parents[3]


def surface_url(name: str) -> str:
    path = _repo_root() / "contracts" / "mirror.surfaces.yaml"
    try:
        for surface in load_surface_contracts(path):
            if surface.name == name:
                return surface.url
    except Exception:
        return ""
    return ""


def surface_origin(name: str) -> str:
    parsed = urllib.parse.urlparse(surface_url(name))
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return ""


__all__ = ["surface_origin", "surface_url"]
