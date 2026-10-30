"""LIKES999 GALAXY — Adsterra units, fail-closed (M76).

Why this module exists
----------------------
``app/banners.py`` renders *house* slots that are fully self-contained: inline
SVG, no request, no third-party script, CSP ``default-src 'none'``. Those slots
cannot carry a real advertiser's creative, because a real ad network needs to run
its own script and load its own images.

This module adds that second kind of slot without weakening the default posture:

* **Off unless fully configured.** A unit renders only when ``ads_enabled`` is
  true *and* both the invoke URL and the container id are set. Any missing piece
  renders nothing at all: a half-configured ad must not draw an empty frame.
* **CSP is widened for exactly one host.** :func:`ad_origins` returns the
  minimal extra ``script-src``/``connect-src``/``img-src``/``frame-src`` entries
  for the configured ad host — and an empty string when ads are off. The policy
  stays ``default-src 'none'`` for every other host.
* **Labelled.** Every unit carries the word *Publicidad*, so it is never mistaken
  for part of the product.
* **In normal flow.** Like the house slots, a unit scrolls with the page: no
  ``position:fixed``, no overlay, no auto-open, no pop-under.

The trade-off is real and deliberate: enabling ads lets a third party run code on
a page that handles player UIDs. That is why the switch is opt-in and documented,
not a default.
"""

from __future__ import annotations

from urllib.parse import urlparse

from .config import settings
from .html import esc

#: Adsterra serve domains we are willing to name in the CSP. The configured
#: invoke URL's host must end with one of these; a URL pointing anywhere else is
#: refused rather than trusted blindly.
_ALLOWED_AD_SUFFIXES: tuple[str, ...] = (
    "profitableratecpm.com",
    "highperformanceformat.com",
    "highperformanceformats.com",
    "adsterra.com",
)


def _invoke_url() -> str:
    return str(settings.ads_adsterra_invoke_url or "").strip()


def ad_host() -> str:
    """Host of the configured invoke URL, or ``""`` if it is unusable.

    Only ``https`` URLs whose host matches a known Adsterra domain are accepted.
    An unexpected host is treated as "not configured": a typo or a hostile value
    must not silently become an allowed CSP source.
    """
    raw = _invoke_url()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.hostname:
        return ""
    host = parsed.hostname.lower()
    if not any(host == s or host.endswith("." + s) for s in _ALLOWED_AD_SUFFIXES):
        return ""
    return host


def ads_ready() -> bool:
    """True only when ads are switched on *and* fully configured."""
    if not settings.ads_enabled:
        return False
    if not str(settings.ads_adsterra_container or "").strip():
        return False
    return bool(ad_host())


def ad_origins() -> dict[str, str]:
    """Per-directive source lists, for the CSP builder."""
    host = ad_host()
    if not settings.ads_enabled or not host:
        return {}
    origin = f"https://{host}"
    return {
        "script-src": origin,
        "connect-src": origin,
        "img-src": origin,
        "frame-src": origin,
    }


def ad_unit_html(*, nonce: str = "", label: str = "Publicidad") -> str:
    """Render one Adsterra unit, or ``""`` when ads are not ready.

    The markup is a labelled ``<aside>`` in normal flow: a container the network
    fills, plus the invoke script. Nothing is rendered while the feature is off,
    so no ad container, script or remote origin reaches the page.
    """
    if not ads_ready():
        return ""
    container = str(settings.ads_adsterra_container).strip()
    url = _invoke_url()
    # ``container`` is an HTML id and ``url`` a script src: both are escaped, and
    # the URL was already restricted to a known https host by ``ad_host``.
    nonce_attr = f' nonce="{esc(nonce)}"' if nonce else ""
    return (
        '<aside class="adslot" role="complementary" '
        f'aria-label="{esc(label)}">'
        f'<span class="slabel">{esc(label)}</span>'
        f'<div id="container-{esc(container)}"></div>'
        f'<script async data-cfasync="false"{nonce_attr} src="{esc(url)}"></script>'
        "</aside>"
    )


__all__ = [
    "ad_host",
    "ads_ready",
    "ad_origins",
    "ad_unit_html",
]
