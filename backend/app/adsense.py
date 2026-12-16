"""Google AdSense: one official loader and a disabled manual-unit helper.

The loader is the exact snippet supplied by the publisher account, with the
publisher id and URL unchanged. The only addition is an optional CSP nonce,
which Google's own CSP guide supports for the AdSense script tag.

No automatic ad units are requested here. ``manual_unit_html`` only renders a
unit when the caller provides a slot id from the AdSense dashboard; with no
slot it returns an empty string, so a half-configured page never leaves a hole.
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

#: Hosts the AdSense loader and its ad frames need. Keep this list narrow: it is
#: only added to responses that can host a manual unit (legacy ad pages and the
#: /v2 shell; the unit itself is mounted only on the public video feed).
ADSENSE_CSP_SOURCES: tuple[str, ...] = (
    "https://pagead2.googlesyndication.com",
    "https://googleads.g.doubleclick.net",
    "https://tpc.googlesyndication.com",
    # Ad Traffic Quality (SODAR) beacons and helper scripts. Blocking these
    # produces a real CSP violation on every ad page and degrades invalid-
    # traffic checks, so they are part of the AdSense surface, not extras.
    "https://ep1.adtrafficquality.google",
    "https://ep2.adtrafficquality.google",
    "https://www.google.com",
    "https://www.gstatic.com",
)

#: Public paths that carry the server-rendered AdSense loader. The React video
#: feed loads its own manual unit in the client; its CSP is widened separately
#: in :mod:`app.v2_surface`. Profiles, search, tools and support stay without
#: the loader and without advertising hosts in their CSP.
_ADSENSE_PATHS = frozenset(
    {
        "/galaxy",
        "/galaxy/solicitud",
        "/consulta",
        "/comunidad",
        "/directorio",
    }
)


def allowed_path(path: str) -> bool:
    """True only for the five public paths that carry a manual placement."""
    clean = (path or "").rstrip("/") or "/"
    return clean in _ADSENSE_PATHS


#: Named manual placements. Each one is independently switched by its own
#: environment variable, so enabling a footer never turns on the top unit.
#: A missing or malformed id renders nothing: an unconfigured unit must not
#: leave a labelled empty box on a production page.
NAMED_SLOTS: dict[str, str] = {
    "griid_galaxy_top": "LIKES999_ADSENSE_SLOT_GALAXY_TOP",
    "griid_galaxy_result": "LIKES999_ADSENSE_SLOT_GALAXY_RESULT",
    "griid_comunidad_footer": "LIKES999_ADSENSE_SLOT_COMUNIDAD_FOOTER",
    "griid_consulta_footer": "LIKES999_ADSENSE_SLOT_CONSULTA_FOOTER",
    "griid_directorio_footer": "LIKES999_ADSENSE_SLOT_DIRECTORIO_FOOTER",
    # Un solo bloque pequeno 120x50 para el pie de las paginas publicas.
    # Es independiente de los anteriores para no reutilizar un id con otro
    # tamano ni encender ubicaciones que el operador no haya aprobado.
    "griid_footer": "LIKES999_ADSENSE_SLOT_FOOTER",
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

    The value is read at render time, not cached at import time, so a test or
    an operator can change one placement without touching the others.
    """
    env_name = NAMED_SLOTS.get(str(name or ""))
    if env_name is None:
        return ""
    raw = os.environ.get(env_name, "").strip()
    return raw if _SLOT_ID_RE.fullmatch(raw) else ""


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


def footer_unit_html(*, nonce: str = "", label: str = "Publicidad") -> str:
    """Small 120x50 manual unit for the public footer.

    It uses the exact size supplied by the publisher. The inline push script is
    authorised by the response nonce; the loader itself is emitted by the page
    head only on AdSense-enabled paths.
    """
    slot = slot_id("griid_footer")
    if not slot:
        return ""
    nonce_attr = f' nonce="{esc(nonce)}"' if nonce else ""
    return (
        '<aside class="footad" role="complementary" '
        f'aria-label="{esc(label)}">'
        f'<span class="footad-label">{esc(label)}</span>'
        '<ins class="adsbygoogle" '
        'style="display:inline-block;width:120px;height:50px" '
        f'data-ad-client="{ADSENSE_CLIENT}" '
        f'data-ad-slot="{esc(slot)}"></ins>'
        f'<script{nonce_attr}>(adsbygoogle=window.adsbygoogle||[]).push({{}});</script>'
        "</aside>"
    )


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
    "NAMED_SLOTS",
    "allowed_path",
    "footer_unit_html",
    "manual_unit_html",
    "script_tag",
    "slot_html",
    "slot_id",
]
