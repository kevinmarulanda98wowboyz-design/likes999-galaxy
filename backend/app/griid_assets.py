"""Rutas y helpers de la biblioteca visual GRIID Noir.

Los assets viven en ``static/design/noir`` y son SVG originales. Este modulo
solo construye URLs versionadas; no lee ficheros ni altera datos de negocio.
"""

from __future__ import annotations

from .config import settings
from .html import esc

NOIR_BASE = "/static/design/noir"
V2_BASE = f"{NOIR_BASE}/v2"

#: Retratos 512x512 del paquete v2. Son arte de personajes, no identidades
#: reales: se ofrecen como avatar elegible y nunca sustituyen datos de usuario.
V2_AVATARS: tuple[str, ...] = tuple(
    f"avatars/avatar-{index:02d}.webp" for index in range(1, 17)
)

#: Banner v2 por superficie. Las rutas sin banner propio conservan el v1.
V2_BANNERS: dict[str, str] = {
    "home": "banners/banner-home.svg",
    "comunidad": "banners/banner-community.svg",
    "explorar": "banners/banner-explore.svg",
    "misiones": "banners/banner-missions.svg",
    "recompensas": "banners/banner-rewards.svg",
    "planes": "banners/banner-plans.svg",
    "notificaciones": "banners/banner-notifications.svg",
    "torneos": "banners/banner-tournaments.svg",
    "servicios": "banners/banner-marketplace.svg",
    "vendedores": "banners/banner-marketplace.svg",
    "soporte": "banners/banner-support.svg",
    "creador": "banners/banner-creator.svg",
    "eventos": "banners/banner-events.svg",
}

V2_COVERS: tuple[str, ...] = tuple(
    f"covers/cover-{name}.svg"
    for name in (
        "home",
        "community",
        "creator",
        "events",
        "explore",
        "missions",
        "plans",
        "rewards",
    )
)


def noir_url(path: str) -> str:
    """URL publica de un asset Noir, con la revision del despliegue."""
    clean = path.lstrip("/")
    return f"{NOIR_BASE}/{clean}?v={esc(settings.revision)}"


def v2_url(path: str) -> str:
    """URL publica de un asset del paquete visual v2."""
    clean = path.lstrip("/")
    return f"{V2_BASE}/{clean}?v={esc(settings.revision)}"


def _img(
    url: str,
    *,
    alt: str,
    cls: str,
    width: int | None,
    height: int | None,
    loading: str,
) -> str:
    attrs = [
        f'src="{url}"',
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
    return _img(
        noir_url(path),
        alt=alt,
        cls=cls,
        width=width,
        height=height,
        loading=loading,
    )


def v2_img(
    path: str,
    *,
    alt: str = "",
    cls: str = "",
    width: int | None = None,
    height: int | None = None,
    loading: str = "lazy",
) -> str:
    """``<img>`` de la biblioteca v2, versionado con la revisión desplegada."""
    return _img(
        v2_url(path),
        alt=alt,
        cls=cls,
        width=width,
        height=height,
        loading=loading,
    )


__all__ = [
    "NOIR_BASE",
    "V2_BASE",
    "V2_AVATARS",
    "V2_BANNERS",
    "V2_COVERS",
    "noir_url",
    "noir_img",
    "v2_url",
    "v2_img",
]
