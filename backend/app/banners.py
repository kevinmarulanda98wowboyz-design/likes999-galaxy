"""GRIID.online — discreet, non-intrusive sponsor slots (M72).

Why this module exists
----------------------
The public console can host advertising, but a gaming landing page loses its
audience the moment it looks like a pop-up farm. So every slot here obeys the
same contract:

* **In normal flow.** No ``position:fixed``, no overlay, no ``z-index`` above
  the content, no modal, no auto-open. A slot is a styled block that scrolls
  with the page. If it were removed, nothing else would move.
* **No network.** No external image, no CDN, no iframe, no third-party script.
  Icons are inline SVG. This keeps the page's CSP at ``default-src 'none'`` and
  keeps a sponsor from becoming a tracking beacon on a page that handles UIDs.
* **Labelled.** A paid slot carries the word *Patrocinado*; an empty slot says
  *Espacio disponible* instead of pretending to be a promotion.
* **Honest.** No slot claims a delivery, a discount that does not exist or a
  partnership that is not signed. Copy that cannot be verified does not ship.

Swap in a real advertiser by editing :data:`SLOTS` — no markup changes needed.
"""

from __future__ import annotations

from .html import esc

#: Inline icon set. Kept tiny and stroke-based so it inherits ``currentColor``
#: and adds no request. Each entry is a full ``<svg>`` string.
_ICON = {
    "shield": (
        '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" '
        'stroke="currentColor" stroke-width="2" aria-hidden="true">'
        '<path d="M12 3l7 3v6c0 4.4-3 7.6-7 9-4-1.4-7-4.6-7-9V6z"/></svg>'
    ),
    "bolt": (
        '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" '
        'stroke="currentColor" stroke-width="2" aria-hidden="true">'
        '<path d="M13 2L4 14h6l-1 8 9-12h-6z"/></svg>'
    ),
    "chat": (
        '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" '
        'stroke="currentColor" stroke-width="2" aria-hidden="true">'
        '<path d="M21 12a8 8 0 01-8 8H7l-4 3V12a8 8 0 018-8h2a8 8 0 018 8z"/></svg>'
    ),
    "book": (
        '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" '
        'stroke="currentColor" stroke-width="2" aria-hidden="true">'
        '<path d="M4 5a2 2 0 012-2h13v16H6a2 2 0 00-2 2z"/><path d="M8 7h7"/></svg>'
    ),
    "tiktok": (
        '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" '
        'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<path d="M13.6 3.5v10.4a3.6 3.6 0 1 1-3.2-3.58"/>'
        '<path d="M13.6 3.5c.4 2.7 2.1 4.4 4.9 4.7"/></svg>'
    ),
}

#: Slot definitions. ``paid`` controls the label: a paid slot is marked
#: *Patrocinado* (required by advertising disclosure rules); an unsponsored
#: house slot is marked *Espacio disponible* so it is never mistaken for an ad.
SLOTS: dict[str, dict] = {
    "top": {
        "paid": False,
        "icon": "bolt",
        "title": "Espacio publicitario disponible",
        "text": (
            "Banner no intrusivo para marcas de LATAM. Sin pop-ups, sin "
            "seguimiento y sin tapar el contenido."
        ),
        "href": "",
        "cta": "",
    },
    "mid": {
        "paid": False,
        "icon": "shield",
        "title": "Tu marca aqui, sin molestar",
        "text": (
            "Espacios reservados a partners verificados. Nunca cubrimos la "
            "tarjeta del jugador ni interrumpimos una consulta."
        ),
        "href": "",
        "cta": "",
    },
    "footer": {
        "paid": False,
        "icon": "chat",
        "title": "Espacio para partners en el pie",
        "text": (
            "Franja discreta al final de la pagina, fuera del recorrido de "
            "consulta. Nunca tapa contenido, no abre ventanas y no sigue al "
            "usuario."
        ),
        "href": "",
        "cta": "",
    },
}

#: Datos publicos del desarrollador. El unico perfil externo que el sitio
#: enlaza es la cuenta oficial declarada por el responsable del proyecto; no se
#: inventa ninguna otra ni se atribuye al producto una presencia que no tenga.
DEVELOPER = {
    "handle": "kevin999",
    "tiktok_user": "kevinff.98",
    "tiktok_url": "https://www.tiktok.com/@kevinff.98",
    "community": "TikTok de la comunidad y grupo de WhatsApp",
}

#: House links for the footer social bar. Todas son paginas internas de este
#: mismo sitio: la barra social no enlaza a terceros. El unico perfil externo
#: (el TikTok del desarrollador) vive en su propio bloque, ``chrome.footer``,
#: donde esta claro a quien pertenece.
SOCIAL_LINKS: tuple[tuple[str, str, str], ...] = (
    ("book", "Como funciona", "/portal"),
    ("chat", "Consulta publica", "/consulta"),
    ("shield", "Privacidad", "/privacidad"),
    ("bolt", "Soporte", "/soporte"),
)


def slot_html(key: str, *, class_extra: str = "") -> str:
    """Render one sponsor slot.

    An unknown key renders nothing: a typo must not produce a half-drawn box on
    a production page. The returned markup is escaped by construction.
    """
    slot = SLOTS.get(key)
    if slot is None:
        return ""
    label = "Patrocinado" if slot.get("paid") else "Espacio disponible"
    icon = _ICON.get(str(slot.get("icon", "")), "")
    title = esc(slot.get("title", ""))
    text = esc(slot.get("text", ""))
    href = str(slot.get("href", "") or "")
    cta = esc(slot.get("cta", ""))

    body = (
        f'<p class="stitle">{icon}<span>{title}</span></p>'
        f'<p class="stext">{text}</p>'
    )
    # A link is only rendered when the advertiser actually supplied one. An
    # empty href would create a dead, focusable control.
    if href and cta:
        body += f'<p class="scta"><a href="{esc(href)}">{cta}</a></p>'

    extra = f" {esc(class_extra)}" if class_extra else ""
    return (
        f'<aside class="slot{extra}" role="complementary" '
        f'aria-label="{esc(label)}">'
        f'<span class="slabel">{esc(label)}</span>{body}</aside>'
    )


def social_bar_html() -> str:
    """The footer social/navigation bar (a *barra social*, not an ad)."""
    def link(icon: str, label: str, href: str) -> str:
        external = href.startswith(("http://", "https://"))
        attrs = ' target="_blank" rel="noopener noreferrer"' if external else ""
        return (
            f'<a href="{esc(href)}"{attrs}>{_ICON.get(icon, "")}'
            f"<span>{esc(label)}</span></a>"
        )

    links = "".join(link(icon, label, href) for icon, label, href in SOCIAL_LINKS)
    return f'<nav class="social" aria-label="Enlaces del sitio">{links}</nav>'


#: Banner oficial de la casa: no es un slot de patrocinio, es la tarjeta de
#: presentacion de GRIID con la estetica Dark & Gold y acentos purpura. Se
#: dibuja entero (SVG en linea + CSS del armazon), asi que no anade ninguna
#: peticion y la CSP sigue en ``default-src 'none'``.
OFFICIAL_BANNER_TITLE = "GRIID.online — la casa de la comunidad Free Fire"
OFFICIAL_BANNER_TEXT = (
    "Rankings por hechos, no por pagos. Sube clips, completa misiones y entra "
    "al Salon de la Fama. Todo lo que se ve aqui se puede comprobar."
)


def official_banner(*, class_extra: str = "") -> str:
    """Banner oficial Dark & Gold de la portada.

    Deliberadamente **no** dice *Patrocinado*: es contenido de la casa, y
    etiquetarlo como anuncio seria mentir en la direccion contraria. Los slots
    de pago siguen siendo :func:`slot_html` y las unidades de red, ``app.ads``.
    """
    extra = f" {esc(class_extra)}" if class_extra else ""
    return (
        f'<aside class="official-banner aaa-hud aaa-scan{extra}" role="complementary" '
        'aria-label="Banner oficial de GRIID.online">'
        '<span class="ob-crest" aria-hidden="true">'
        '<svg viewBox="0 0 48 48" width="40" height="40">'
        "<defs>"
        '<linearGradient id="obGold" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#FFF1B1"/>'
        '<stop offset=".5" stop-color="#FFC94D"/>'
        '<stop offset="1" stop-color="#B8860B"/>'
        "</linearGradient>"
        "</defs>"
        '<path d="M8 34 13 12l9 9 6-14 6 14 9-9 5 22Z" fill="url(#obGold)" '
        'stroke="#7a5a12" stroke-width="1.1" stroke-linejoin="round"/>'
        '<rect x="8" y="34" width="32" height="6" rx="2" fill="#6C4BD6"/>'
        "</svg></span>"
        '<div class="ob-copy">'
        '<span class="ob-kicker">Comunidad oficial</span>'
        f'<strong class="ob-title">{esc(OFFICIAL_BANNER_TITLE)}</strong>'
        f'<span class="ob-text">{esc(OFFICIAL_BANNER_TEXT)}</span>'
        "</div>"
        '<a class="ob-cta" href="/planes">Ver planes</a>'
        "</aside>"
    )


__all__ = [
    "DEVELOPER",
    "OFFICIAL_BANNER_TEXT",
    "OFFICIAL_BANNER_TITLE",
    "SLOTS",
    "SOCIAL_LINKS",
    "official_banner",
    "slot_html",
    "social_bar_html",
]
