"""Google AdSense: one official loader and env-gated manual units.

The loader is the snippet supplied by the publisher account, with the publisher
id and URL unchanged. The only addition is the response CSP nonce, which
Google's own CSP guide supports for the AdSense script tag.

Nothing is requested automatically: ``slot_html`` renders a unit only when the
operator configured that placement's slot id. With no id it returns an empty
string, so a half-configured page never leaves a labelled hole. The five
placements are independent switches: enabling a footer cannot turn on the top
unit.

``ADSENSE_CLIENT`` is public (it appears in the page source), never a secret.
"""

from __future__ import annotations

import os
import re

from .html import esc

#: Public publisher identifier. It is not a secret: it appears in the public
#: AdSense snippet and in the page source.
ADSENSE_CLIENT = "ca-pub-4628365603985976"
ADSENSE_HOST = "pagead2.googlesyndication.com"
ADSENSE_SCRIPT_URL = (
    "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"
    "?client=ca-pub-4628365603985976"
)

#: Hosts AdSense needs, per directive. They are only added to the CSP of the
#: pages that carry the loader, and each directive gets only what it uses:
#: ``www.google.com`` is an ad frame, never a script source.
ADSENSE_CSP: dict[str, tuple[str, ...]] = {
    "script-src": (
        "https://pagead2.googlesyndication.com",
        "https://googleads.g.doubleclick.net",
        "https://tpc.googlesyndication.com",
        # Ad Traffic Quality (SODAR) beacons and helper scripts. Blocking these
        # degrades invalid-traffic checks, so they are part of the surface.
        "https://ep1.adtrafficquality.google",
        "https://ep2.adtrafficquality.google",
    ),
    "img-src": (
        "https://pagead2.googlesyndication.com",
        "https://googleads.g.doubleclick.net",
        "https://tpc.googlesyndication.com",
        "https://ep1.adtrafficquality.google",
        "https://ep2.adtrafficquality.google",
    ),
    "connect-src": (
        "https://pagead2.googlesyndication.com",
        "https://googleads.g.doubleclick.net",
        "https://ep1.adtrafficquality.google",
        "https://ep2.adtrafficquality.google",
    ),
    "frame-src": (
        "https://googleads.g.doubleclick.net",
        "https://tpc.googlesyndication.com",
        "https://www.google.com",
    ),
}

#: Union of every host above, for callers that need the whole surface.
ADSENSE_CSP_SOURCES: tuple[str, ...] = tuple(
    sorted({source for sources in ADSENSE_CSP.values() for source in sources})
)

#: Exactly the five manual placements. Every other surface — including the
#: React shell at ``/v2``, profiles, search, tools and support — stays without
#: the loader and without advertising hosts in its CSP.
_ADSENSE_PATHS = frozenset(
    {
        "/galaxy",
        "/galaxy/solicitud",
        "/consulta",
        "/comunidad",
        "/directorio",
    }
)


def ads_txt_line() -> str:
    """Authorized-sellers line, derived from the loader's publisher id.

    ``f08c47fec0942fa0`` is Google's public certification-authority id, not a
    secret. Deriving the publisher id from ``ADSENSE_CLIENT`` keeps the file and
    the loader from disagreeing after a publisher change.
    """
    return (
        f"google.com, {ADSENSE_CLIENT.removeprefix('ca-')}, DIRECT, "
        "f08c47fec0942fa0"
    )


def allowed_path(path: str) -> bool:
    """True only for the five public paths that carry a manual placement."""
    clean = (path or "").rstrip("/") or "/"
    return clean in _ADSENSE_PATHS


#: Named manual placements. Each one is independently switched by its own
#: environment variable, so enabling a footer never turns on the top unit.
NAMED_SLOTS: dict[str, str] = {
    "griid_galaxy_top": "LIKES999_ADSENSE_SLOT_GALAXY_TOP",
    "griid_galaxy_result": "LIKES999_ADSENSE_SLOT_GALAXY_RESULT",
    "griid_comunidad_footer": "LIKES999_ADSENSE_SLOT_COMUNIDAD_FOOTER",
    "griid_consulta_footer": "LIKES999_ADSENSE_SLOT_CONSULTA_FOOTER",
    "griid_directorio_footer": "LIKES999_ADSENSE_SLOT_DIRECTORIO_FOOTER",
}

_SLOT_FORMATS: dict[str, str] = {
    "griid_galaxy_top": "horizontal",
    "griid_galaxy_result": "rectangle",
    "griid_comunidad_footer": "horizontal",
    "griid_consulta_footer": "horizontal",
    "griid_directorio_footer": "horizontal",
}

_SLOT_ID_RE = re.compile(r"^\d{6,20}$")


def slot_id(name: str) -> str:
    """Return the configured numeric AdSense slot id for a named placement.

    Read at render time, not cached at import time, so a test or an operator
    can change one placement without touching the others.
    """
    env_name = NAMED_SLOTS.get(str(name or ""))
    if env_name is None:
        return ""
    raw = os.environ.get(env_name, "").strip()
    return raw if _SLOT_ID_RE.fullmatch(raw) else ""


def script_tag(*, nonce: str = "") -> str:
    """Official AdSense loader, optionally carrying the response CSP nonce."""
    nonce_attr = f' nonce="{esc(nonce)}"' if nonce else ""
    return (
        f'<script{nonce_attr} async src="{ADSENSE_SCRIPT_URL}" '
        'crossorigin="anonymous"></script>'
    )


def head_tags(*, nonce: str = "") -> str:
    """Site-verification meta plus the loader, emitted once per document."""
    return (
        f'<meta name="google-adsense-account" content="{ADSENSE_CLIENT}">'
        + script_tag(nonce=nonce)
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
        'data-full-width-responsive="true"></ins>'
        f"<script{nonce_attr}>(adsbygoogle=window.adsbygoogle||[]).push({{}});</script>"
        "</aside>"
    )


def slot_html(name: str, *, nonce: str = "") -> str:
    """Render one named manual placement, or nothing when it is not enabled."""
    slot = slot_id(name)
    if not slot:
        return ""
    return manual_unit_html(
        slot,
        nonce=nonce,
        label="Publicidad",
        format=_SLOT_FORMATS.get(name, "horizontal"),
    )


__all__ = [
    "ADSENSE_CLIENT",
    "ADSENSE_CSP",
    "ADSENSE_CSP_SOURCES",
    "ADSENSE_HOST",
    "ADSENSE_SCRIPT_URL",
    "NAMED_SLOTS",
    "ads_txt_line",
    "allowed_path",
    "head_tags",
    "manual_unit_html",
    "script_tag",
    "slot_html",
    "slot_id",
]
