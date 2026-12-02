"""Google AdSense: one official loader and a disabled manual-unit helper.

The loader is the exact snippet supplied by the publisher account, with the
publisher id and URL unchanged. The only addition is an optional CSP nonce,
which Google's own CSP guide supports for the AdSense script tag.

No automatic ad units are requested here. ``manual_unit_html`` only renders a
unit when the caller provides a slot id from the AdSense dashboard; with no
slot it returns an empty string, so a half-configured page never leaves a hole.
"""

from __future__ import annotations

from .html import esc

#: Public publisher identifier. It is not a secret: it appears in the public
#: AdSense snippet and in the page source.
ADSENSE_CLIENT = "ca-pub-4628365603985976"
ADSENSE_HOST = "pagead2.googlesyndication.com"
ADSENSE_SCRIPT_URL = (
    "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"
    "?client=ca-pub-4628365603985976"
)

#: Hosts the AdSense loader and its ad frames need. Keep this list narrow: it is
#: only added to pages where the loader is actually present.
ADSENSE_CSP_SOURCES: tuple[str, ...] = (
    "https://pagead2.googlesyndication.com",
    "https://googleads.g.doubleclick.net",
    "https://tpc.googlesyndication.com",
)

#: Public surfaces that may carry the loader. Login, registration, account,
#: checkout, admin, vendor panel and the request portal are deliberately absent.
_ADSENSE_PATHS = frozenset(
    {
        "/galaxy",
        "/consulta",
        "/comunidad",
        "/explorar",
        "/perfiles",
        "/directorio",
        "/soporte",
        "/buscar",
        "/herramientas",
        "/v2",
    }
)


def allowed_path(path: str) -> bool:
    """True for public content paths where the loader may be emitted."""
    clean = (path or "").rstrip("/") or "/"
    if clean in _ADSENSE_PATHS:
        return True
    return clean.startswith("/u/") or clean.startswith("/v2/")


def script_tag(*, nonce: str = "") -> str:
    """Official AdSense loader, optionally carrying the response CSP nonce."""
    nonce_attr = f' nonce="{esc(nonce)}"' if nonce else ""
    return (
        f'<script{nonce_attr} async src="{ADSENSE_SCRIPT_URL}" '
        'crossorigin="anonymous"></script>'
    )


def manual_unit_html(
    slot: str,
    *,
    nonce: str = "",
    label: str = "Publicidad",
    format: str = "horizontal",
) -> str:
    """Render a manual AdSense unit, or nothing when no slot id is configured.

    ``format="horizontal"`` is a small in-flow footer unit, not an automatic
    placement. The caller decides where it goes; this helper never creates a
    pop-up, overlay or fixed element.
    """
    clean_slot = str(slot or "").strip()
    if not clean_slot:
        return ""
    nonce_attr = f' nonce="{esc(nonce)}"' if nonce else ""
    return (
        '<aside class="adslot adsense-slot" role="complementary" '
        f'aria-label="{esc(label)}">'
        f'<span class="slabel">{esc(label)}</span>'
        '<ins class="adsbygoogle" style="display:block" '
        f'data-ad-client="{ADSENSE_CLIENT}" '
        f'data-ad-slot="{esc(clean_slot)}" '
        f'data-ad-format="{esc(format)}" '
        'data-full-width-responsive="false"></ins>'
        f'<script{nonce_attr}>(adsbygoogle=window.adsbygoogle||[]).push({{}});</script>'
        "</aside>"
    )


__all__ = [
    "ADSENSE_CLIENT",
    "ADSENSE_CSP_SOURCES",
    "ADSENSE_HOST",
    "ADSENSE_SCRIPT_URL",
    "allowed_path",
    "manual_unit_html",
    "script_tag",
]
