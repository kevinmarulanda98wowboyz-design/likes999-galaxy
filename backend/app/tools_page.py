"""GRIID.online — pagina de Herramientas propias (M85).

Espacio reservado para las herramientas y APKs que el equipo construya. Hoy no
hay ninguna descarga publicada, y la pagina lo dice en vez de simular una:
enseñar un boton de descarga que no lleva a ningun binario seria la misma clase
de mentira que este proyecto evita en el resto de superficies.

Lo que si es real hoy:

* el **estado** de cada herramienta (``disponible`` / ``en_desarrollo``),
  declarado aqui como fuente unica, no deducido por la vista;
* la lista de **canales oficiales** donde se anunciara cada publicacion, para
  que nadie tenga que descargar un APK de un sitio desconocido.

Misma disciplina que ``/planes``: pagina autocontenida, sin CDN, sin fuente
remota, sin imagen externa, y todo valor dinamico escapado con :func:`esc`.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import chrome
from .ads import ad_unit_html
from .html import esc


@dataclass(frozen=True)
class Tool:
    """Una herramienta del equipo.

    ``status`` es el estado real y manda sobre la interfaz: mientras sea
    ``en_desarrollo`` no se ofrece descarga. ``size_label`` es solo texto
    informativo y queda vacio mientras no haya binario que medir.
    """

    code: str
    name: str
    summary: str
    status: str = "en_desarrollo"
    platform: str = "Android"
    size_label: str = ""
    download_url: str = ""
    #: Nombre del trazo de :func:`app.chrome.icon` que ilustra la herramienta.
    icon: str = "bolt"

    @property
    def available(self) -> bool:
        """Solo hay descarga si el estado lo declara **y** hay URL real."""
        return self.status == "disponible" and bool(self.download_url)


#: Fuente unica de verdad del catalogo de herramientas. Anadir una entrada aqui
#: es todo lo que hace falta para que aparezca en la pagina; no se publica
#: ninguna descarga hasta que ``status`` pase a ``disponible`` con URL propia.
TOOLS: tuple[Tool, ...] = (
    Tool(
        code="companion",
        name="GRIID Companion",
        summary="Acompanante de escritorio para seguir tus solicitudes y tu cuota "
        "diaria sin abrir el navegador.",
        platform="Windows",
        icon="chart",
    ),
    Tool(
        code="android",
        name="APK GRIID.online",
        summary="Aplicacion Android para registrar y consultar solicitudes desde el "
        "movil, con la misma consola de UID.",
        platform="Android",
        icon="bolt",
    ),
    Tool(
        code="bot",
        name="Bot de comunidad",
        summary="Bot para el grupo de WhatsApp y el canal de TikTok, para avisar de "
        "cambios de estado y cuota disponible.",
        platform="Multiplataforma",
        icon="heart",
    ),
)

_BADGE_SOON = '<span class="badge warn">En desarrollo / Proximamente</span>'

_IC_LOCK = (
    '<svg class="ic" width="17" height="17" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="2" aria-hidden="true">'
    '<rect x="4" y="10" width="16" height="10" rx="2"/>'
    '<path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>'
)

#: Canales oficiales donde se anunciara cada publicacion. Existen hoy; no son
#: enlaces de descarga y por eso no se presentan como tales.
OFFICIAL_CHANNELS: tuple[tuple[str, str], ...] = (
    ("TikTok @kevinff.98", "https://www.tiktok.com/@kevinff.98"),
    ("Grupo de WhatsApp", ""),
)


def _tool_card(tool: Tool) -> str:
    """Una tarjeta de herramienta. Sin descarga mientras no haya binario."""
    if tool.available:
        action = (
            f'<a class="btn" href="{esc(tool.download_url)}" '
            'rel="noopener noreferrer">Descargar</a>'
        )
    else:
        action = (
            '<span class="btn off" role="button" aria-disabled="true" '
            'title="Sin publicacion todavia">Descarga no disponible</span>'
        )

    meta = f'<span class="dim2 small">{esc(tool.platform)}</span>'
    if tool.size_label:
        meta += f' <span class="dim2 small">· {esc(tool.size_label)}</span>'

    return (
        f'<article class="card tool"><div class="thead">{chrome.badge(tool.icon)}'
        f'<h2>{esc(tool.name)}</h2></div>'
        f"{_BADGE_SOON}"
        f'<p class="sub" style="margin:10px 0 4px">{esc(tool.summary)}</p>'
        f"<div class=\"tmeta\">{meta}</div>{action}</article>"
    )


def _lab_hero() -> str:
    """Tarjeta destacada del laboratorio de APKs propias.

    Es el reclamo de la pagina: dice que hay trabajo real en curso y que las
    descargas llegaran aqui, sin prometer una fecha que no se puede cumplir ni
    ofrecer un boton que no lleve a ningun sitio.
    """
    return (
        '<section class="showcase">'
        + chrome.render(
            "hero-banner-planes",
            alt="Jugador de Free Fire con equipamiento de alta gama",
            tag="En desarrollo",
        )
        + '<div><div class="labhead">'
        '<span class="labic" aria-hidden="true">'
        '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" '
        'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="M14.7 6.3a4.5 4.5 0 0 0-6 6L3 18v3h3l5.7-5.7'
        'a4.5 4.5 0 0 0 6-6l-2.6 2.6-2.4-.6-.6-2.4z"/></svg></span>'
        '<h2>Laboratorio de APKs Propias</h2>'
        '<span class="badge warn">En Desarrollo Activo</span>'
        "</div>"
        '<p class="labtxt">Estamos construyendo herramientas exclusivas para '
        "potenciar tu experiencia en Free Fire: consultas mas rapidas, avisos de "
        "tu cuota y control total desde el movil.</p>"
        '<p class="labcta">Proximamente descargas directas aqui. Sigue los '
        "canales oficiales para enterarte el primero.</p></div></section>"
    )


def _channels_block() -> str:
    items = ""
    for label, url in OFFICIAL_CHANNELS:
        if url:
            items += (
                f'<li><a href="{esc(url)}" rel="noopener noreferrer">{esc(label)}</a></li>'
            )
        else:
            items += f"<li>{esc(label)} <span class=\"dim2 small\">(canal privado)</span></li>"
    return (
        '<section class="panel"><h2>Canales oficiales</h2>'
        '<p class="dim small">Cada publicacion se anunciara unicamente por estos '
        "canales. Cualquier APK que llegue por otra via no es nuestro y no debe "
        "instalarse.</p>"
        f'<ul class="chan">{items}</ul></section>'
    )


def tools_page(*, nonce: str, user: dict | None = None) -> str:
    """Render de ``/herramientas``. ``nonce`` autoriza el script inline de la CSP."""
    cards = "".join(_tool_card(t) for t in TOOLS)

    return (
        chrome.head(
            "GRIID.online — Herramientas",
            body_attrs=' data-noir="herramientas"',
            description="Herramientas y aplicaciones propias de GRIID.online, en desarrollo.",
            include_adsense=True,
        )
        + chrome.header(active="herramientas", user=user)
        + '<main class="wrap">'
        + '<section class="hero">'
        '<div class="kicker">Laboratorio</div>'
        '<h1 class="title">NUESTRAS <em>HERRAMIENTAS</em></h1>'
        '<p class="sub">Aplicaciones propias del equipo GRIID.online. Estan en '
        "construccion: esta pagina es su espacio oficial y avisara aqui cuando haya "
        "algo descargable.</p>"
        "</section>"
        # Puente con el canal mayorista: quien busca automatizar ya tiene la API
        # hoy, aunque las APKs todavia no esten publicadas.
        '<section class="panel">'
        + chrome.banner_art("herramientas")
        + '<div class="galhead"><h2>¿Buscas automatizar ya?</h2>'
        '<span class="badge info">API disponible</span></div>'
        '<p class="dim small">Las APKs llegan pronto, pero la <strong>API mayorista'
        "</strong> ya responde hoy: conecta tu bot o tu tienda y revende cuota desde "
        "el primer dia.</p>"
        '<p style="margin-top:12px"><a class="btn sec" href="/vendedores">Ver la API '
        "mayorista</a></p></section>"
        + '<div class="notice">' + _IC_LOCK + "<div>"
        "<strong>En desarrollo / Proximamente.</strong> Todavia no hay ningun "
        "archivo publicado. No descargues estas herramientas desde enlaces que no "
        "sean los canales oficiales de abajo: un APK ajeno puede comprometer tu "
        "cuenta."
        "</div></div>"
        + _lab_hero()
        + f'<div class="grid grid-cards">{cards}</div>'
        + _channels_block()
        + ad_unit_html(nonce=nonce)
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = ["Tool", "TOOLS", "tools_page"]
