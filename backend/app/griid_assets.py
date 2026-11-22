"""Rutas y helpers de la biblioteca visual GRIID Noir.

Los assets viven en ``static/design/noir`` y son SVG originales. Este modulo
solo construye URLs versionadas; no lee ficheros ni altera datos de negocio.
"""

from __future__ import annotations

from .config import settings
from .html import esc

NOIR_BASE = "/static/design/noir"


def noir_url(path: str) -> str:
    """URL publica de un asset Noir, con la revision del despliegue."""
    clean = path.lstrip("/")
    return f"{NOIR_BASE}/{clean}?v={esc(settings.revision)}"


def noir_img(
    path: str,
    *,
    alt: str = "",
    cls: str = "",
    width: int | None = None,
    height: int | None = None,
    loading: str = "lazy",
) -> str:
    """``<img>`` decorativo o informativo de la biblioteca Noir."""
    attrs = [
        f'src="{noir_url(path)}"',
        f'alt="{esc(alt)}"',
        f'loading="{esc(loading)}"',
        'decoding="async"',
    ]
    if cls:
        attrs.append(f'class="{esc(cls)}"')
    if width:
        attrs.append(f'width="{int(width)}"')
    if height:
        attrs.append(f'height="{int(height)}"')
    if not alt:
        attrs.append('aria-hidden="true"')
    return "<img " + " ".join(attrs) + ">"


__all__ = ["NOIR_BASE", "noir_url", "noir_img"]
