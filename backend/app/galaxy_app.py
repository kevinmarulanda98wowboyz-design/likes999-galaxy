"""M83 — GRIID.online, consola movil de una sola pagina.

El boceto aprobado pide tres pantallas (Inicio, Planes, Perfil) dentro de **un
solo documento**: cambiar de pestana no recarga, solo alterna la clase
``.active`` de cada ``<section class="screen">``. Este modulo monta esa
maqueta y nada mas; la logica de datos sigue donde estaba
(``/api/public/scan`` para el perfil, ``/galaxy/solicitud`` para registrar la
peticion).

Tres reglas del proyecto que esta maqueta respeta y conviene tener a la vista:

* **El despacho real sigue apagado.** Ningun boton de esta pantalla promete
  likes. El anuncio premiado desbloquea *la consulta*, y la pantalla lo dice con
  esas palabras: se entrega el dato del perfil, no likes.
* **Los anuncios no interrumpen.** Los espacios son bloques en el flujo normal
  (nunca ``position:fixed``), y el video premiado solo aparece cuando el usuario
  lo pide con un boton.
* **La pasarela es una simulacion.** El modal de pago se rotula con el estado
  real del cobro (*Pasarela simulada* / *PayPal Sandbox*) y no llama a ninguna
  pasarela: ``checkout_enabled()`` sigue siendo la unica puerta a un cobro
  real, y hoy esta cerrada.
"""

from __future__ import annotations

from . import chrome
from .ads import ad_unit_html, ads_ready
from .banners import official_banner, slot_html, social_bar_html
from .config import settings
from .feed_page import _AVAILABLE_NOTICE, _UNAVAILABLE_NOTICE
from .galaxy_theme import CONSOLE_CSS
from .html import esc
from .plans import PLANS

#: Recursos graficos locales de la consola (``app/static/design``). Son ficheros
#: del propio despliegue: la CSP no necesita abrir ningun host remoto para
#: pintarlos, y el servidor los cachea por separado del HTML.
_ASSET_BASE = "/static/design"


def _asset(name: str) -> str:
    """Ruta de una imagen local del tema, con la marca de build.

    Delega en ``chrome.asset`` para que la portada y el resto de superficies
    compartan el mismo ``?v=``: si cada modulo montara su propia ruta, un render
    reexportado se quedaria cacheado solo en unas paginas y en otras no.
    """
    return chrome.asset(name)

#: Trazos de los iconos, en un solo sitio. Cada uno es el ``d`` de un ``<path>``
#: sobre un ``viewBox`` de 24x24, sin relleno: se hereda el color del contenedor.
_ICONS: dict[str, str] = {
    "home": "M3 10.5 12 3l9 7.5M5.5 9.5V21h13V9.5M10 21v-6h4v6",
    "user": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0",
    "heart": "M12 20s-7.5-4.6-7.5-9.4A4.1 4.1 0 0 1 12 8a4.1 4.1 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20Z",
    "clock": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7.5V12l3 2",
    "crown": "M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8Z",
    "gear": "M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4ZM19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2 2 2 0 1 1-4 0 1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 2.6 15a2 2 0 1 1 0-4 1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 9.5 4.1a2 2 0 1 1 4 0A1.7 1.7 0 0 0 16.4 5.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21.4 11a2 2 0 1 1 0 4Z",
    "help": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.6 9.4a2.5 2.5 0 0 1 4.9.6c0 1.7-2.5 2.5-2.5 2.5M12 16.5h.01",
    "shield": "M12 3l7.5 3v5.5c0 4.3-3 8.2-7.5 9.5-4.5-1.3-7.5-5.2-7.5-9.5V6L12 3Z",
    "logout": "M15 17l5-5-5-5M20 12H9M12 20H5V4h7",
    "check": "M4 12.5l5 5L20 6.5",
    "play": "M8 5.5v13l11-6.5-11-6.5Z",
    "bag": "M5 8h14l-1 12H6L5 8ZM9 8V6.5a3 3 0 0 1 6 0V8",
    "bell": "M18 9a6 6 0 1 0-12 0c0 5-2 6-2 6h16s-2-1-2-6M13.7 20a2 2 0 0 1-3.4 0",
    "cart": "M3 4h2l2.4 11h10.2l2-7H6M9 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2M17 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2",
    "spark": "M12 3l2 5.5L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.5 12 3Z",
    "chart": "M4 20V10M10 20V4M16 20v-7M22 20H2",
    "shieldstar": "M12 3l7.5 3v5.5c0 4.3-3 8.2-7.5 9.5-4.5-1.3-7.5-5.2-7.5-9.5V6L12 3Zm0 5l1.4 2.8 3.1.4-2.2 2.2.5 3.1-2.8-1.5-2.8 1.5.5-3.1-2.2-2.2 3.1-.4L12 8Z",
    "archive": "M3 7h18v3H3V7Zm1 3v10h16V10M9 13h6",
    "star": "M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9L12 3Z",
    "copy": "M9 9h10v10H9V9ZM5 15V5h10",
    "ball": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-18v18M3.5 9h17M3.5 15h17",
    "shirt": "M8 3l4 2 4-2 4 3-2.5 3-1.5-1v11H8V8L6.5 9 4 6l4-3Z",
    "shoe": "M3 16h18v3H3v-3Zm2-6c2 .5 3 2 5 2.5S14 12 16 13h5l-3-3-3-1-1-2H9l-2 2-2 1Z",
    "cap": "M3 15h18a9 9 0 0 0-9-6 9 9 0 0 0-9 6Zm4 0v2h10v-2",
    "paw": "M8 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm8 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM5.5 14a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6Zm13 0a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6ZM12 21c3 0 5-1.6 5-3.6S15 13 12 13s-5 2.4-5 4.4S9 21 12 21Z",
    "crosshair": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-13v8M8 12h8",
    "backpack": "M7 8a5 5 0 0 1 10 0v12H7V8Zm3 4h4M9 20v-4h6v4",
    "run": "M13 5a1.6 1.6 0 1 0 0-3.2A1.6 1.6 0 0 0 13 5Zm-1 3l-4 2 1 4-3 5M12 8l3 2 1 4 3 2M9 12h5",
    "moto": "M5 18a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm14 0a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm-14-3h4l3-6h5l2 6",
    "users": "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm7 0a3 3 0 1 0 0-6M2 20a7 7 0 0 1 14 0M17 20a6 6 0 0 0-2-4.5",
    "online": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0",
    "arrow": "M9 6l6 6-6 6",
    "discord": "M8 5c-2 0-4 3-4 7 0 3 1 5 3 5l1-2c-1 0-2-1-2-3 0-3 1-5 2-5s1 1 1 2h2c0-1 0-2 1-2s2 2 2 5c0 2-1 3-2 3l1 2c2 0 3-2 3-5 0-4-2-7-4-7-1 0-2 1-2 2h-2c0-1-1-2-2-2Z",
}


def _verified_seal(*, size: int = 15, label: str = "Cuenta oficial verificada") -> str:
    """Insignia de cuenta verificada: sello azul relleno estilo red social.

    Se dibuja aparte de ``_svg`` porque el set de iconos es de trazo y aqui hace
    falta una forma rellena con la marca en blanco, que es lo que hace legible
    el sello a 15 px. El color azul va en la clase ``gx-seal``, no en linea, para
    respetar la CSP y permitir ajustarlo desde el tema.
    """
    return (
        f'<svg class="gx-seal" viewBox="0 0 24 24" width="{int(size)}" '
        f'height="{int(size)}" role="img" aria-label="{esc(label)}" '
        f'title="{esc(label)}">'
        '<path d="M12 1.8l2.3 1.7 2.8-.2 1.1 2.6 2.4 1.5-.7 2.7.7 2.7'
        '-2.4 1.5-1.1 2.6-2.8-.2L12 22.2l-2.3-1.7-2.8.2-1.1-2.6-2.4-1.5'
        '.7-2.7-.7-2.7 2.4-1.5 1.1-2.6 2.8.2L12 1.8Z" fill="currentColor"/>'
        '<path d="M10.7 15.6l5.1-5.1-1.4-1.4-3.7 3.7-1.6-1.6-1.4 1.4 3 3Z" '
        'fill="#fff"/></svg>'
    )


def _svg(name: str, *, cls: str = "") -> str:
    """Un icono del juego, sin relleno, para heredar el color del contenedor."""
    d = _ICONS.get(name, "")
    c = f' class="{cls}"' if cls else ""
    return (
        f'<svg{c} viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true"><path d="{d}"/></svg>'
    )


# --------------------------------------------------------------------------- #
# Chrome de la aplicacion
# --------------------------------------------------------------------------- #
def _appbar(
    *,
    source_key: str,
    is_real_source: bool,
    source_ready: bool = True,
    credits: int | None = None,
    user: dict | None = None,
    unread: int = 0,
) -> str:
    """Barra superior de la consola: la misma pieza unica de toda la web.

    Solo aporta lo propio de la consola, el indicador de la fuente, que dice la
    verdad y tiene tres estados: dorado cuando hay una fuente real **y**
    conectada; gris cuando el unico catalogo es el de ejemplo; y aviso ambar
    cuando la fuente es real pero no tiene credenciales, porque entonces no
    devuelve ningun perfil. Decir "En linea" ahi seria anunciar un servicio que
    no responde.

    Con sesion, ``right`` lleva la campana de notificaciones con su contador de
    no leidas. Sin sesion no se pinta: no hay alertas que mostrar y una campana
    vacia que no lleva a ningun sitio es un boton que promete algo que no hay.
    """
    if is_real_source and source_ready:
        live = '<span class="live on"><span class="dot"></span>En linea</span>'
    elif is_real_source:
        live = '<span class="live warn"><span class="dot"></span>Sin conectar</span>'
    else:
        live = '<span class="live"><span class="dot"></span>Sin proveedor</span>'
    # ``menu=False``: la navegacion de la consola es su barra inferior. Poner
    # aqui los mismos destinos dejaria dos barras de navegacion diciendo lo
    # mismo, que es justo lo que se corrige.
    # La via de alta es la cinta deslizante del banner: repetirla aqui como
    # boton dejaba dos invitaciones al mismo sitio en el primer pantallazo.
    right = ""
    if user is not None:
        badge = (
            f'<span class="nbadge">{unread if unread < 100 else "99+"}</span>'
            if unread > 0
            else ""
        )
        right = (
            '<button type="button" class="nbell" id="btn-notif" '
            f'aria-label="Notificaciones{" (" + str(unread) + " sin leer)" if unread else ""}">'
            f"{_svg('bell')}{badge}</button>"
        )
    return chrome.header(
        active="inicio", credits=credits, live=live, right=right, menu=False, user=user
    )


def _tabbar() -> str:
    """Barra inferior fija: los cinco destinos de uso diario.

    "Comunidad" es el muro social (el feed) y tiene pantalla propia: antes el
    feed vivia dentro de Inicio, asi que Inicio era a la vez portada y muro, y
    Perfiles no tenia contenido propio. Ahora cada pestana es un sitio distinto:
    Inicio (portada y consulta), Comunidad (el feed), Perfiles (mi identidad y el
    resultado de la ultima consulta), Historial y Planes.
    """
    tabs = [
        ("inicio", "home", "Inicio"),
        ("comunidad", "users", "Comunidad"),
        ("perfiles", "user", "Perfiles"),
        ("historial", "clock", "Historial"),
        ("planes", "crown", "Planes"),
    ]
    out = []
    for key, icon, label in tabs:
        cur = "true" if key == "inicio" else "false"
        out.append(
            f'<button type="button" data-go="{key}" aria-current="{cur}">'
            f"{_svg(icon)}<span>{esc(label)}</span></button>"
        )
    return (
        '<nav class="tabbar" id="tabbar" aria-label="Navegacion inferior">'
        + "".join(out)
        + "</nav>"
    )


# --------------------------------------------------------------------------- #
# Pantallas
# --------------------------------------------------------------------------- #
def _gx_tile(href: str, title: str, sub: str, icon: str) -> str:
    """Una fila del centro Galaxy: icono fino, titulo y apoyo."""
    return (
        f'<a class="gxlink" href="{esc(href)}">'
        f'<span class="gxi" aria-hidden="true">{_svg(icon)}</span>'
        f'<span class="gxtx"><span class="gxlt">{esc(title)}</span>'
        f'<span class="gxls">{esc(sub)}</span></span>'
        f'<span class="gxgo" aria-hidden="true">{_svg("arrow")}</span></a>'
    )


def _galaxy_center(*, is_real: bool, provider_available: bool,
                   source_ready: bool = True) -> str:
    """Bloque "Centro de operaciones": cabecera, tres celdas y accesos directos.

    Cada cifra es un hecho que el backend conoce. El boceto anuncia recuentos
    ("5.830 usuarios", "49.921 likes hoy") para los que este despliegue no tiene
    fuente; inventarlos presentaria numeros fabricados como actividad real, que
    es justo lo que el proyecto rechaza.

    La celda "Fuente" distingue *real pero sin conectar* de *real y operativa*:
    una fuente real sin credenciales no es "Real" a secas, porque no devuelve
    ningun perfil.

    La rejilla no repite la consulta de UID: esa caja vive justo debajo, en la
    misma pantalla, asi que un acceso aqui seria un segundo camino al mismo
    sitio. Los tres accesos que quedan llevan a pantallas que no estan ya en la
    vista.
    """
    if is_real and source_ready:
        source_v = "Real"
    elif is_real:
        source_v = "Sin conectar"
    else:
        source_v = "Ejemplo"
    gate_v = "Activo" if provider_available else "Deshabilitado"
    gate_cls = "neon" if provider_available else ""
    return (
        '<section class="gxcard" aria-label="Centro de operaciones">'
        '<div class="gxhead"><span class="gxav" aria-hidden="true">'
        + _svg("spark") + "</span>"
        '<div><div class="gxt">Centro de operaciones</div>'
        '<div class="gxs">Tu cuenta y tus herramientas, en un solo lugar</div></div></div>'
        '<div class="gxstats">'
        f'<div class="gxstat"><span class="k">Fuente</span>'
        f'<span class="v gold">{esc(source_v)}</span></div>'
        f'<div class="gxstat"><span class="k">Envio real</span>'
        f'<span class="v {gate_cls}">{esc(gate_v)}</span></div>'
        '<div class="gxstat"><span class="k">Cooldown</span>'
        '<span class="v">24 h</span></div>'
        "</div>"
        '<div class="gxgrid">'
        + _gx_tile("/galaxy#enviar", "Registrar solicitud", "Apoya a tu equipo", "heart")
        + _gx_tile(
            "/vendedores", "Revende con la API", "Bots y tiendas, tu margen", "bag"
        )
        + _gx_tile("/planes", "Planes VIP", "Starter, Pro y Elite", "crown")
        + "</div></section>"
    )



def _about_art() -> str:
    """Ilustracion 3D de la seccion "Quienes somos": un telefono en perspectiva.

    Es SVG y no una imagen: bajo la CSP ``default-src 'none'`` de la consola no
    hay red que traer un PNG, y un SVG hereda la paleta y escala sin pixelarse.
    Los degradados difuminados (``feGaussianBlur``) y las luces superpuestas dan
    el volumen; el dedo que pulsa y el corazon que sube cuentan la accion sin
    texto. El brillo animado es decorativo y respeta ``prefers-reduced-motion``.
    """
    return (
        '<div class="aboutart" aria-hidden="true">'
        '<svg viewBox="0 0 320 240" role="presentation">'
        "<defs>"
        '<linearGradient id="ab-bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#2a1f4d"/><stop offset=".55" stop-color="#7a4bd0"/>'
        '<stop offset="1" stop-color="#e6c169"/></linearGradient>'
        '<linearGradient id="ab-glass" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#ffffff" stop-opacity=".28"/>'
        '<stop offset=".6" stop-color="#ffffff" stop-opacity=".05"/>'
        '<stop offset="1" stop-color="#000000" stop-opacity=".18"/></linearGradient>'
        '<linearGradient id="ab-screen" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#12101f"/><stop offset="1" stop-color="#241a3f"/></linearGradient>'
        '<linearGradient id="ab-gold" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#fff3cf"/><stop offset=".5" stop-color="#e6c169"/>'
        '<stop offset="1" stop-color="#a97e2c"/></linearGradient>'
        '<linearGradient id="ab-hand" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#ffe9c6"/><stop offset="1" stop-color="#d9a86f"/></linearGradient>'
        '<radialGradient id="ab-glow" cx=".5" cy=".5" r=".5">'
        '<stop offset="0" stop-color="#e6c169" stop-opacity=".55"/>'
        '<stop offset="1" stop-color="#e6c169" stop-opacity="0"/></radialGradient>'
        '<filter id="ab-soft" x="-30%" y="-30%" width="160%" height="160%">'
        '<feGaussianBlur stdDeviation="7"/></filter>'
        "<filter id=\"ab-softer\" x=\"-40%\" y=\"-40%\" width=\"180%\" height=\"180%\">"
        '<feGaussianBlur stdDeviation="16"/></filter>'
        "</defs>"
        # Halo difuminado tras el telefono: separa la pieza del fondo oscuro.
        '<ellipse cx="160" cy="126" rx="118" ry="96" fill="url(#ab-glow)" '
        'filter="url(#ab-softer)"/>'
        '<ellipse cx="160" cy="205" rx="86" ry="16" fill="#000" opacity=".45" '
        'filter="url(#ab-soft)"/>'
        # Telefono en perspectiva leve.
        '<g transform="rotate(-6 160 120)">'
        '<rect x="106" y="34" width="112" height="184" rx="24" fill="url(#ab-screen)" '
        'stroke="url(#ab-gold)" stroke-width="2.5"/>'
        '<rect x="113" y="41" width="98" height="170" rx="19" fill="url(#ab-bg)" '
        'opacity=".55"/>'
        # La escena dentro de la pantalla: tarjeta, avatar y corazon que sube.
        '<rect x="122" y="60" width="80" height="46" rx="10" fill="#0d0b18" '
        'stroke="#ffffff" stroke-opacity=".16"/>'
        '<circle cx="141" cy="83" r="13" fill="url(#ab-gold)"/>'
        '<path d="M141 76.5a4 4 0 0 1 6.6 3c0 3.4-6.6 7-6.6 7s-6.6-3.6-6.6-7a4 4 0 0 1 6.6-3Z" '
        'fill="#3a2410"/>'
        '<rect x="160" y="72" width="34" height="5" rx="2.5" fill="#ffffff" opacity=".55"/>'
        '<rect x="160" y="83" width="26" height="5" rx="2.5" fill="#ffffff" opacity=".3"/>'
        '<rect x="160" y="94" width="30" height="5" rx="2.5" fill="#ffffff" opacity=".18"/>'
        '<rect x="122" y="116" width="80" height="30" rx="9" fill="#0d0b18" '
        'stroke="#ffffff" stroke-opacity=".12"/>'
        '<rect x="130" y="124" width="40" height="6" rx="3" fill="url(#ab-gold)" opacity=".85"/>'
        '<rect x="130" y="135" width="26" height="5" rx="2.5" fill="#ffffff" opacity=".22"/>'
        '<rect x="122" y="154" width="80" height="30" rx="9" fill="#0d0b18" '
        'stroke="#ffffff" stroke-opacity=".12"/>'
        '<rect x="130" y="162" width="34" height="6" rx="3" fill="url(#ab-gold)" opacity=".7"/>'
        '<rect x="130" y="173" width="44" height="5" rx="2.5" fill="#ffffff" opacity=".18"/>'
        # Brillos del cristal: dan el aspecto 3D, no son un reflejo real.
        '<path d="M118 44 L196 44 L150 208 L118 208 Z" fill="url(#ab-glass)"/>'
        '<circle cx="160" cy="192" r="6" fill="none" stroke="url(#ab-gold)" stroke-width="2"/>'
        "</g>"
        # Manito: palma y dedo que pulsa el corazon, con degradado calido.
        '<g transform="rotate(-8 232 168)">'
        '<rect x="196" y="158" width="74" height="30" rx="15" fill="url(#ab-hand)"/>'
        '<rect x="252" y="146" width="22" height="16" rx="8" fill="url(#ab-hand)"/>'
        '<rect x="268" y="150" width="18" height="13" rx="6.5" fill="#ffe9c6"/>'
        '<circle cx="284" cy="157" r="9" fill="url(#ab-glow)"/>'
        "</g>"
        # Corazon que sube, con estela.
        '<g class="aboutheart" transform="translate(268 96)">'
        '<path d="M0 12a8 8 0 0 1 13.2 6c0 6.8-13.2 14-13.2 14S-13.2 24.8-13.2 18A8 8 0 0 1 0 12Z" '
        'fill="url(#ab-gold)"/>'
        "</g>"
        '<path d="M276 130c6-6 10-14 10-22" stroke="#e6c169" stroke-width="2" '
        'stroke-linecap="round" stroke-dasharray="3 7" opacity=".7" fill="none"/>'
        "</svg></div>"
    )


def _about() -> str:
    """Bloque "Quienes somos": que es la plataforma, que hace y como se usa.

    Sustituye a la antigua tira de accesos rapidos, que repetia destinos que ya
    estaban en la barra inferior. En su lugar va la explicacion que un visitante
    nuevo necesita: quien esta detras, que se ofrece, que NO se hace (sin
    contrasenas, sin entrega real mientras la puerta este cerrada) y los pasos
    para empezar. Cada afirmacion es un hecho del despliegue, no marketing.
    """
    return (
        '<section class="appcard about" aria-labelledby="about-t">'
        + _about_art()
        + '<div class="abouttx">'
        '<p class="kick">QUIENES SOMOS</p>'
        '<h2 id="about-t">La comunidad que sube tu nivel</h2>'
        "<p>GRIID.online nace de la comunidad de TikTok de "
        "<b>@kevinff.98</b> y de su grupo de WhatsApp, donde jugadores de Free "
        "Fire comparten UID, rangos y partidas a diario. Esta plataforma es esa "
        "comunidad ordenada en un solo sitio: una web propia, rapida y sin "
        "trucos, donde consultar un perfil o pedir apoyo deja de depender de un "
        "mensaje perdido en un chat.</p>"
        '<div class="aboutgrid">'
        '<article><h3>' + _svg("crosshair") + "Que hacemos</h3>"
        "<p>Consultamos el perfil publico de un UID y te devolvemos lo que la "
        "fuente responde de verdad: region, estadisticas y rangos de Battle "
        "Royale y Duelo de Escuadras. Registramos tu solicitud de likes y te "
        "damos un token privado para seguirla o retirarla cuando quieras.</p></article>"
        '<article><h3>' + _svg("crown") + "Que servicios tenemos</h3>"
        "<p>Consulta de perfiles, apoyo de likes con espera de 24 h por UID, "
        "planes VIP (Starter, Pro y Elite) con cuota diaria, y una API B2B para "
        "quien quiera revender desde su bot o su tienda. Todo bajo la misma "
        "cuenta y el mismo panel.</p></article>"
        '<article><h3>' + _svg("shield") + "Que no hacemos</h3>"
        "<p>No pedimos tu contrasena ni codigos de Free Fire, y no mostramos una "
        "entrega como confirmada sin un contador antes y despues. Mientras no "
        "haya un proveedor autorizado, el envio real esta desactivado y se dice "
        "en cada pantalla.</p></article>"
        '<article><h3>' + _svg("spark") + "Como funciona</h3>"
        "<p>Escribes tu UID y tu region, aceptas el consentimiento y recibes un "
        "token. Con el consultas el estado en cualquier momento. Si cambias de "
        "idea, retiras el consentimiento y tus datos se borran de todas las "
        "tablas donde aparezcan.</p></article>"
        "</div>"
        '<div class="aboutacts">'
        '<a class="abtn" href="/consulta">Consultar un UID</a>'
        '<a class="abtn ghost" href="/planes">Ver planes</a>'
        '<a class="abtn ghost" href="/portal/consulta">Consultar mi solicitud</a>'
        "</div></div></section>"
    )


def _like_boost() -> str:
    """Limite del Like Boost: declarado y no operativo, sin boton de envio."""
    return (
        '<div class="appcard"><h2>Like Boost</h2>'
        '<p class="lead">'
        '<span class="badge warn">No operativo</span> '
        "El despacho real esta deshabilitado. Para activarlo hace falta un proveedor "
        "autorizado, con documentacion publica, autorizacion registrada, regiones y "
        "limites confirmados y una forma de verificar el contador antes/despues.</p></div>"
    )


def _weekly_pass_widget(summary: dict | None) -> str:
    """Mini-widget del ranking semanal del Pase Epico.

    Dice el estado real de la semana: cuantos clips compiten, cuantos likes
    legitimos suman y quien va primero. Sin votos, lo declara en vez de mostrar
    un ganador inventado. Si el backend no entrego resumen, el widget explica la
    regla sin cifras: nunca pinta un cero que parezca un dato medido.
    """
    if not summary:
        return (
            '<div class="appcard" id="weekly-pass">'
            '<h2>Pase Epico semanal</h2>'
            '<p class="lead">El clip con mas Me gusta de la semana gana un pase '
            "que quita el tope diario de envios. El cierre es el domingo a "
            "medianoche.</p></div>"
        )
    clips = int(summary.get("clips") or 0)
    likes = int(summary.get("likes") or 0)
    leader = summary.get("leader") or None
    ends = summary.get("ends_at")
    if leader:
        state = (
            '<p class="lead">Va primero '
            f'<b class="gold">{esc(str(leader.get("name") or "Jugador"))}</b> '
            f'con <b class="gold">{int(leader.get("likes") or 0)}</b> Me gusta.</p>'
        )
    elif clips:
        state = (
            '<p class="lead">Ya compiten '
            f'<b class="gold">{clips}</b> clips, pero nadie ha votado todavia. '
            "El primer Me gusta pone a alguien en cabeza.</p>"
        )
    else:
        state = (
            '<p class="lead">Todavia no hay clips esta semana. Sube el tuyo y '
            "abre el ranking.</p>"
        )
    when = ""
    if ends is not None:
        when = (
            '<p class="lead">Cierra el '
            f'<b>{esc(ends.strftime("%d/%m/%Y"))}</b> a medianoche (UTC).</p>'
        )
    return (
        '<div class="appcard" id="weekly-pass">'
        '<h2>Pase Epico semanal</h2>'
        f"{state}"
        f'<div class="tiles">'
        f'<div class="tile"><div class="k">Clips en juego</div>'
        f'<div class="v gold">{clips}</div></div>'
        f'<div class="tile"><div class="k">Me gusta legitimos</div>'
        f'<div class="v">{likes}</div></div>'
        "</div>"
        f"{when}"
        '<a class="abtn ghost wide" href="#comunidad">Ver los clips</a>'
        "</div>"
    )


def _official_feed(posts: list[dict] | None) -> str:
    """Anuncios oficiales de la portada: solo cuentas verificadas de GRIID.

    La portada no es el muro. Aqui van los comunicados del equipo (reglas,
    torneos, el video de bienvenida); lo que publica cualquier jugador vive en
    Comunidad. Si no hay ningun comunicado, la tarjeta lo dice y ofrece el muro,
    en lugar de rellenar el hueco con publicaciones de jugadores.
    """
    if posts:
        items = "".join(
            '<article class="feedrow off">'
            '<span class="fav" aria-hidden="true">' + _svg("spark") + "</span>"
            '<span class="ftx">'
            '<span class="fn">'
            + esc((p.get("author") or {}).get("display_name") or "GRIID")
            + _verified_seal()
            + "</span>"
            f'<span class="fb">{esc((p.get("body") or "")[:140])}</span>'
            "</span></article>"
            for p in posts[:6]
        )
        return (
            '<div class="appcard glow" id="official-home">'
            '<h2>Anuncios oficiales</h2>'
            '<p class="lead">Reglas, torneos y avisos del equipo de GRIID.</p>'
            f"{items}</div>"
        )
    return (
        '<div class="appcard" id="official-home">'
        '<h2>Anuncios oficiales</h2>'
        '<p class="lead">El equipo publica aqui las reglas, los torneos y los '
        "avisos. Todavia no hay ningun comunicado: no lo rellenamos con "
        "publicaciones de jugadores.</p>"
        '<a class="abtn ghost" href="#comunidad">Ver el muro de la comunidad</a>'
        "</div>"
    )


def _screen_inicio(*, allowed_regions: list[str], is_real_source: bool,
                   provider_available: bool, source_ready: bool = True,
                   signed_in: bool = False,
                   official_posts: list[dict] | None = None,
                   weekly: dict | None = None,
                   hall: dict | None = None) -> str:
    if is_real_source and source_ready:
        note = "La fuente activa devuelve el perfil real del UID."
    elif is_real_source:
        note = ("La fuente real esta seleccionada pero sin conectar: no hay "
                "credenciales configuradas, asi que ninguna consulta devolvera un "
                "perfil. No se muestran datos de ejemplo.")
    else:
        note = ("La fuente activa es de demostracion: el perfil que veas es de ejemplo, "
                "no el real de ese UID.")
    notice_block = _AVAILABLE_NOTICE if provider_available else _UNAVAILABLE_NOTICE
    # Banner oficial de la casa + Salon de la Fama + guia de marcos. Vivia en la
    # antigua portada; al servir la consola en la raiz hay que traerlo aqui o se
    # perderia, y es pieza de la casa: el TOP 3 de cada categoria con su marco.
    hall_block = ""
    if hall is not None:
        from . import hall_of_fame as hof_mod
        from . import hall_of_fame_page as hof

        hall_block = (
            official_banner()
            + hof.hall_of_fame_card(
                categories=list(hof_mod.CATEGORIES),
                podiums=hall,
            )
            + hof.frames_guide()
        )
    return (
        '<section class="screen active" id="scr-inicio" aria-label="Inicio">'
        '<div class="wrap-app">'
        + _hero()
        + notice_block
        + _saldo()
        + _about()
        + _galaxy_center(
            is_real=is_real_source,
            provider_available=provider_available,
            source_ready=source_ready,
        )
        + _community()
        + _official_feed(official_posts)
        + _weekly_pass_widget(weekly)
        + '<div class="appcard glow">'
        '<h2>Consultar un UID</h2>'
        '<form id="uidform" class="field-app" autocomplete="off">'
        '<label class="sr" for="uid">UID del jugador</label>'
        '<input id="uid" name="uid" type="text" inputmode="numeric" pattern="[0-9]*" '
        'maxlength="20" placeholder="ID del jugador" aria-label="UID del jugador">'
        '<button class="abtn" id="go" type="submit">Ver</button>'
        "</form>"
        f'<p class="lead">{esc(note)}</p>'
        "</div>"
        + hall_block
        + slot_html("top")
        + '<div class="appcard">'
        '<div class="tiles">'
        '<div class="tile"><div class="k">Consultas hoy</div>'
        '<div class="v gold count" id="c-queries">0</div></div>'
        '<div class="tile"><div class="k">Anuncios vistos</div>'
        '<div class="v count" id="c-ads">0</div></div>'
        "</div></div>"
        '<div id="msg" class="banner" style="display:none" '
        'role="status" aria-live="polite"></div>'
        "</div></section>"
    )


def _hero() -> str:
    """Portada del boceto: imagen a sangre, copy encima y la cinta BOOYAH."""
    return (
        '<article class="hero">'
        f'<img src="{_asset("hero-banner-main")}" alt="Jugador de Free Fire en accion">'
        '<span class="veil"></span>'
        '<span class="tag-ff">FREE F<span>I</span>RE</span>'
        '<span class="booyah">BOOYAH!</span>'
        '<div class="copy">'
        '<p class="kick">BIENVENIDO</p>'
        "<h1>GRIID<span>.online</span></h1>"
        '<p class="sub">TU COMUNIDAD FREE FIRE</p>'
        '<p class="txt">Eleva tu nivel en Free Fire: recompensas instantaneas y '
        "likes automatizados, directo a tu UID.</p>"
        '<span class="pill">' + _svg("crown") + "Recompensas instantaneas</span>"
        '<span class="pill">' + _svg("heart") + "Likes automatizados</span>"
        "</div></article>"
    )


def _regbar() -> str:
    """Cinta de registro para quien no ha iniciado sesion.

    Corre de derecha a izquierda dentro del flujo normal: no tapa contenido ni
    se fija a la pantalla. El contenido va duplicado porque la animacion
    desplaza la mitad del ancho, de modo que el bucle no deja un hueco en
    blanco. Es un enlace real a /cuenta, donde vive el alta, no un adorno.
    """
    item = (
        '<span class="it">' + _svg("bolt") + "Registrate y gana "
        "<b>20 creditos</b> de bienvenida"
        '<span class="sep">◆</span>Tu primer envio gratis'
        '<span class="sep">◆</span>Sin tarjeta, sin contrasena de Free Fire'
        '<span class="sep">◆</span></span>'
    )
    return (
        # El alta vive en ``GET /cuenta``; ``/cuenta/registro`` es solo el POST.
        # Enlazar al POST daria un 405: el enlace apunta a la pagina real.
        '<div class="regbar"><a href="/cuenta" '
        'aria-label="Registrate y gana 20 creditos de bienvenida">'
        '<span class="track">' + item + item + "</span></a></div>"
    )


def _quick(href: str, icon: str, label: str, *, hot: bool = False) -> str:
    cls = "hot" if hot else ""
    c = f' class="{cls}"' if cls else ""
    return f'<a href="{esc(href)}"{c}>{_svg(icon)}<span class="lb">{label}</span></a>'


def _saldo() -> str:
    """Saldo del boceto. Cero real: no se inventa un importe."""
    return (
        '<section class="saldo" aria-labelledby="saldo-title">'
        '<span class="wedge"></span>'
        '<div class="l">'
        '<span class="ic">' + _svg("crown") + "</span>"
        "<div><p class=\"k\" id=\"saldo-title\">Tu saldo</p>"
        '<p class="v"><span>$</span> 0.00</p></div>'
        "</div>"
        '<a class="getcoins" id="btn-recharge" href="/cuenta">'
        + _svg("crown") + "<span>Conseguir monedas</span></a>"
        "</section>"
    )


def _community() -> str:
    """Tira de comunidad. Enlaza al portal publico, no a un Discord inventado."""
    return (
        '<a class="comm" href="/portal">'
        '<span class="wedge"></span>'
        '<span class="l">'
        '<span class="ic">' + _svg("users") + "</span>"
        '<span><span class="t">Unete a nuestra comunidad</span>'
        '<span class="s">Participa, gana y se parte de algo grande.</span></span>'
        "</span>"
        '<span class="arw">' + _svg("arrow") + "</span>"
        "</a>"
    )



def _screen_feed(*, posts: list[dict] | None = None, signed_in: bool = False) -> str:
    """Pantalla Comunidad: el muro social con las publicaciones reales.

    Tiene pantalla propia porque es lo que se visita a diario, y asi Inicio deja
    de ser a la vez portada y muro. Muestra lo que el backend devuelve de verdad,
    con la insignia de cuenta oficial cuando el autor la tiene. Sin publicaciones
    no se rellena con contenido de ejemplo: el estado vacio lo dice con esas
    palabras.
    """
    if posts:
        items = "".join(
            '<article class="feedrow">'
            f'<span class="fav" aria-hidden="true">{_svg("user")}</span>'
            '<span class="ftx">'
            '<span class="fn">'
            f'{esc((p.get("author") or {}).get("display_name") or "Jugador")}'
            + (
                f"{_verified_seal()}"
                if (p.get("author") or {}).get("is_verified")
                else ""
            )
            + "</span>"
            f'<span class="fb">{esc((p.get("body") or "")[:140])}</span>'
            "</span></article>"
            for p in posts[:12]
        )
    else:
        items = (
            '<p class="lead">El feed esta en marcha y todavia no hay nada '
            "publicado. No lo rellenamos con contenido de ejemplo: la primera "
            "publicacion sera real.</p>"
        )

    cta = "/cuenta/feed" if signed_in else "/"
    cta_label = "Escribir en el feed" if signed_in else "Ver el muro completo"
    return (
        '<section class="screen" id="scr-comunidad" aria-label="Comunidad">'
        '<div class="wrap-app">'
        '<div class="appcard" id="feed-home">'
        '<h2>Comunidad</h2>'
        '<p class="lead">Lo ultimo que comparten los jugadores de GRIID.</p>'
        f"{items}"
        f'<a class="abtn wide" href="{esc(cta)}">{esc(cta_label)}</a>'
        "</div>"
        "</div></section>"
    )


def _pf_avatar(user: dict) -> str:
    """Avatar circular de la tarjeta de identidad.

    Sin foto elegida no se deja un hueco ni unas iniciales: se cae al avatar
    oficial de la plataforma (el primero de la coleccion), que es el paquete por
    defecto. ``resolve_avatar`` ya garantiza una clave valida.
    """
    from .profile_page import DEFAULT_AVATAR, avatar_svg, is_valid_avatar

    key = str(user.get("avatar") or "")
    if not is_valid_avatar(key):
        key = DEFAULT_AVATAR
    return avatar_svg(key, size=72)


def _missions_card(missions_data: dict | None, *, csrf: str = "") -> str:
    """Tarjeta de misiones con pestanas Diarias / Semanales / Mensuales.

    Solo se pinta con sesion: sin cuenta no hay progreso que mostrar, y una
    tarjeta vacia seria una promesa de algo que no existe. El estado de las
    pestanas se resuelve en el cliente (``data-ms``), sin recargar la pagina.
    """
    if not missions_data:
        return ""
    categories = missions_data.get("categories") or {}
    order = missions_data.get("order") or list(categories)
    if not order:
        return ""
    tabs = []
    panels = []
    for idx, key in enumerate(order):
        cat = categories.get(key)
        if not cat:
            continue
        active = " active" if idx == 0 else ""
        selected = "true" if idx == 0 else "false"
        tabs.append(
            f'<button type="button" role="tab" data-ms="{esc(key)}" '
            f'aria-selected="{selected}">{esc(cat.get("label") or key)}</button>'
        )
        items = []
        for item in cat.get("items") or []:
            claimed = bool(item.get("claimed"))
            complete = bool(item.get("complete"))
            state = " done" if (claimed or complete) else ""
            if claimed:
                action = '<span class="msitem-cr">Cobrada</span>'
            elif complete:
                action = (
                    f'<button class="abtn" type="button" data-ms-claim="{esc(item.get("key"))}">'
                    f'Cobrar +{int(item.get("credits") or 0)}</button>'
                )
            else:
                action = f'<span class="msitem-cr">+{int(item.get("credits") or 0)}</span>'
            pct = int(item.get("pct") or 0)
            items.append(
                f'<div class="msitem{state}">'
                f'<span class="msitem-ic" aria-hidden="true">{_svg(item.get("icon") or "star")}</span>'
                '<div class="msitem-tx">'
                f'<div class="msitem-n">{esc(item.get("label") or "")}</div>'
                f'<div class="msitem-d">{esc(item.get("detail") or "")} · '
                f'{int(item.get("progress") or 0)}/{int(item.get("goal") or 1)}</div>'
                f'<div class="msbar" role="progressbar" aria-valuenow="{pct}" '
                f'aria-valuemin="0" aria-valuemax="100"><i style="width:{pct}%"></i></div>'
                "</div>"
                f"{action}"
                "</div>"
            )
        done = int(cat.get("done") or 0)
        total = int(cat.get("total") or 0)
        panels.append(
            f'<div class="mspanel{active}" role="tabpanel" data-msp="{esc(key)}">'
            '<div class="mshead">'
            f'<span class="mscount">Completadas <b>{done}</b> de {total}</span>'
            f'<span class="msreset" data-ms-reset="{esc(key)}" '
            f'data-ms-seconds="{int(cat.get("reset_seconds") or 0)}"></span>'
            "</div>"
            + "".join(items)
            + "</div>"
        )
    return (
        '<div class="appcard" id="ms-card">'
        '<h2>Misiones<span class="msbadge">Gana creditos</span></h2>'
        '<p class="lead">Cumple retos reales y cobra creditos. Se renuevan solas '
        "cada dia, semana y mes.</p>"
        f'<input type="hidden" id="ms-csrf" value="{esc(csrf)}">'
        f'<div class="mstabs" role="tablist" aria-label="Categorias de misiones">'
        + "".join(tabs)
        + "</div>"
        + "".join(panels)
        + "</div>"
    )


def _screen_perfiles(
    *,
    user: dict | None = None,
    credits: int | None = None,
    referral: dict | None = None,
    social: dict | None = None,
    recent: list[dict] | None = None,
    missions_data: dict | None = None,
    csrf: str = "",
) -> str:
    """Pantalla Perfiles: mi identidad, mis accesos y el resultado de la consulta.

    No es un duplicado del feed. La cabecera es la tarjeta de identidad (avatar,
    nombre, creditos y codigo de referido), y debajo van los accesos de uso
    diario. Para que una cuenta nueva nunca vea un hueco en blanco, se anade una
    lista compacta de "Ultimos registros" con actividad real de la comunidad: si
    no hay publicaciones, cae a las ultimas cuentas creadas, que siempre existen.
    El resultado de la ultima consulta de UID sigue viviendo en ``#result``.
    """
    if user:
        from .profile_page import nickname_for

        name = nickname_for(user)
        verified = (
            f'<span class="gx-verified-inline">{_verified_seal()}</span>'
            if user.get("is_verified")
            else ""
        )
        balance = "—" if credits is None else f"{int(credits):,}".replace(",", ".")
        code = esc(str((referral or {}).get("code") or ""))
        invited = int((referral or {}).get("invited") or 0)
        earned = int((referral or {}).get("earned") or 0)
        identity = (
            '<div class="appcard glow pfid-card">'
            '<div class="pfid-top">'
            f'<span class="pfid-av" aria-hidden="true">{_pf_avatar(user)}</span>'
            '<div class="pfid-who">'
            f'<h2 class="pfid-name">{esc(name)}{verified}</h2>'
            '<p class="pfid-sub">Tu cuenta en GRIID</p>'
            "</div></div>"
            '<div class="pfid-stats">'
            '<div class="tile"><div class="k">Creditos</div>'
            f'<div class="v gold">{esc(balance)}</div></div>'
            '<div class="tile"><div class="k">Invitados</div>'
            f'<div class="v">{invited}</div></div>'
            "</div>"
            + (
                '<div class="pfid-ref">'
                '<span class="pfid-ref-k">Tu codigo de referido</span>'
                f'<span class="refcode"><code id="pf-ref-code">{code}</code>'
                '<button class="abtn ghost sm" type="button" id="pf-ref-copy" '
                'aria-label="Copiar mi enlace de referido">Copiar enlace</button>'
                "</span>"
                '<p class="pfid-ref-note" id="pf-ref-note" role="status" '
                'aria-live="polite">Comparte tu codigo: ganas '
                f"{earned} creditos por cada invitado que participa.</p>"
                "</div>"
                if code
                else ""
            )
            + "</div>"
        )
        actions = (
            '<div class="appcard">'
            '<h2>Accesos rapidos</h2>'
            '<div class="pfacts">'
            '<a class="abtn" href="/cuenta/ajustes">'
            + _svg("gear")
            + "<span>Ajustes / Configuracion</span></a>"
            '<a class="abtn ghost" href="/cuenta/perfil">'
            + _svg("user")
            + "<span>Editar mi perfil</span></a>"
            '<a class="abtn ghost" href="/cuenta/feed">'
            + _svg("play")
            + "<span>Subir un clip</span></a>"
            '<a class="abtn ghost" href="/historial">'
            + _svg("chart")
            + "<span>Mis likes</span></a>"
            "</div>"
            + (
                '<p class="lead">Likes acumulados: '
                f'<b class="pf-likes">{int((social or {}).get("likes") or 0)}</b> · '
                f'Publicaciones: {int((social or {}).get("posts") or 0)} · '
                f'Seguidores: {int((social or {}).get("followers") or 0)}.</p>'
            )
            + "</div>"
        )
    else:
        identity = (
            '<div class="appcard glow pfid-card">'
            '<div class="pfid-top">'
            '<span class="pfid-av" aria-hidden="true">' + _svg("user") + "</span>"
            '<div class="pfid-who">'
            '<h2 class="pfid-name">Tu perfil en GRIID</h2>'
            '<p class="pfid-sub">Entra o crea tu cuenta gratis</p>'
            "</div></div>"
            '<p class="lead">Con una cuenta guardas tu avatar, tus creditos y tu '
            "codigo de referido. Sin tarjeta y sin contrasena de Free Fire.</p>"
            '<a class="abtn wide" href="/cuenta">Crear mi cuenta gratis</a>'
            "</div>"
        )
        actions = (
            '<div class="appcard">'
            '<h2>Que puedes hacer</h2>'
            '<div class="pfacts">'
            '<a class="abtn" href="/cuenta">' + _svg("user") + "<span>Crear cuenta</span></a>"
            '<a class="abtn ghost" href="/consulta">'
            + _svg("shield")
            + "<span>Consultar un UID</span></a>"
            '<a class="abtn ghost" href="/cuenta/ajustes">'
            + _svg("gear")
            + "<span>Ajustes / Configuracion</span></a>"
            "</div></div>"
        )

    if recent:
        rows = "".join(
            '<div class="pfrow">'
            f'<span class="pfrow-ic" aria-hidden="true">{_svg(item.get("icon") or "spark")}</span>'
            f'<span class="pfrow-tx"><span class="pfrow-n">{esc(item.get("name") or "Jugador")}</span>'
            f'<span class="pfrow-b">{esc(item.get("text") or "")}</span></span></div>'
            for item in recent[:6]
        )
    else:
        rows = (
            '<p class="lead">Todavia sin movimiento. En cuanto alguien publique, '
            "lo veras aqui.</p>"
        )

    return (
        '<section class="screen" id="scr-perfiles" aria-label="Perfiles">'
        '<div class="wrap-app">'
        + identity
        + actions
        + _missions_card(missions_data, csrf=csrf)
        + '<div class="appcard">'
        '<h2>Perfil consultado</h2>'
        '<p class="lead">Aqui aparece el resultado de la ultima consulta de UID.</p>'
        '<div id="load" aria-hidden="true" style="display:none">'
        '<p class="lead">Consultando el perfil…</p></div>'
        '<div id="result"></div>'
        "</div>"
        '<div class="appcard">'
        '<h2>Ultimos registros</h2>'
        '<p class="lead">Actividad reciente de la comunidad.</p>'
        f"{rows}"
        "</div>"
        "</div></section>"
    )



def _illus_solicitud() -> str:
    """Ilustracion del flujo de una solicitud, para la pantalla de likes.

    Va en SVG en linea y no como imagen de fichero: la CSP es
    ``default-src 'none'`` y una ``<img>`` externa no cargaria. El dibujo
    explica los tres pasos del formulario que tiene debajo (UID, solicitud,
    likes), que es lo que hace falta entender antes de rellenarlo.
    """
    steps = (
        ("#5FB0FF", '<path d="M5 2v12M11 2v12M2 5h12M2 11h12"/>', "Tu UID"),
        ("#FFC94D", '<path d="M3 8.5l3.2 3.2L13 4.5"/>', "Solicitud"),
        (
            "#FF6B8A",
            '<path d="M8 13.4S1.8 9.3 1.8 5.6A3.1 3.1 0 0 1 8 4.1a3.1 3.1 0 0 1 '
            '6.2 1.5c0 3.7-6.2 7.8-6.2 7.8Z" fill="currentColor" stroke="none"/>',
            "Likes",
        ),
    )
    chips = []
    for i, (tone, glyph, label) in enumerate(steps):
        x = 8 + i * 114
        chips.append(
            f'<g transform="translate({x},16)">'
            f'<rect width="96" height="88" rx="15" fill="url(#il-card)" '
            f'stroke="{tone}" stroke-opacity=".45"/>'
            f'<circle cx="48" cy="36" r="17" fill="{tone}" fill-opacity=".13" '
            f'stroke="{tone}" stroke-opacity=".55"/>'
            f'<g transform="translate(40,28)" fill="none" stroke="{tone}" '
            f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
            f"{glyph}</g>"
            f'<text x="48" y="72" text-anchor="middle" font-size="12" '
            f'font-weight="700" fill="#e9e6df">{label}</text>'
            "</g>"
        )
    arrow = (
        '<path d="M0 0h13m0 0-4.5-3.6M13 0l-4.5 3.6" fill="none" stroke="#8a6f2f" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
    )
    return (
        '<svg class="illus" viewBox="0 0 340 120" role="img" '
        'aria-label="Flujo: introduces tu UID, registras la solicitud y recibes likes">'
        '<defs><linearGradient id="il-card" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#1b1f26"/>'
        '<stop offset="1" stop-color="#0d1014"/></linearGradient></defs>'
        + "".join(chips)
        + f'<g transform="translate(104,60)">{arrow}</g>'
        + f'<g transform="translate(218,60)">{arrow}</g>'
        "</svg>"
    )


def _screen_likes(
    *,
    allowed_regions: list[str],
    provider_available: bool,
    signed_in: bool = False,
) -> str:
    opts = "".join(
        f'<option value="{esc(r)}">{esc(r)}</option>' for r in allowed_regions
    )
    if provider_available:
        gate = (
            '<div class="note ok">Hay un proveedor autorizado y operativo.</div>'
        )
    else:
        gate = (
            '<div class="note bad"><strong>Envio real deshabilitado.</strong> No hay '
            "ningun proveedor autorizado, asi que no se envian likes reales. Puedes "
            "registrar la solicitud para validar el flujo, el "
            "cooldown de 24 h y la cuota de tu licencia.</div>"
        )
    return (
        '<section class="screen" id="scr-likes" aria-label="Likes">'
        '<div class="wrap-app">'
        '<div class="appcard"><h2>Registrar solicitud</h2>'
        + _illus_solicitud()
        + '<p class="lead">Cooldown de 24 h por UID y cuota diaria de tu licencia. '
        "Nunca pedimos tu contrasena.</p></div>"
        + gate
        + '<form class="appcard" method="post" action="/galaxy/solicitud">'
        '<label class="fld" for="s_uid">UID de Free Fire'
        '<input class="inp" id="s_uid" name="uid" inputmode="numeric" pattern="[0-9]*" '
        'required placeholder="Solo numeros" autocomplete="off"></label>'
        '<label class="fld" for="s_region">Region'
        '<select class="inp" id="s_region" name="region" required>'
        '<option value="">Selecciona tu region</option>' + opts + "</select></label>"
        '<label class="consent"><input type="checkbox" name="consent" value="true" '
        "required><span>Acepto que se guarde mi UID y mi region para registrar y "
        "mostrar el estado de esta solicitud. Puedo retirarla con mi token.</span>"
        "</label>"
        # El checkbox de difusion solo tiene sentido con sesion: sin cuenta no
        # hay autor al que atribuir la publicacion, y el servidor la ignora.
        + (
            '<label class="consent"><input type="checkbox" name="publish" '
            'value="true"><span>Publicar esta solicitud en el feed de la comunidad '
            "(se vera tu nombre, la region y el UID). Desmarcado, se queda solo en "
            "tu panel.</span></label>"
            if signed_in
            else ""
        )
        + '<div class="sp12"></div>'
        '<button class="abtn" type="submit">Registrar solicitud</button>'
        "</form>"
        '<div class="appcard"><h2>Estado del despacho</h2>'
        '<p class="lead">No se envian likes reales: no hay proveedor autorizado. Sin '
        "confirmacion: no hay evidencia verificada de que se "
        "hayan entregado likes. Un estado de exito del proveedor no es prueba de "
        "entrega; solo un contador antes/despues verificado lo confirmaria.</p>"
        '<p class="honest">El modulo de despacho real esta separado por adaptador. '
        "Para activarlo hace falta un proveedor autorizado con documentacion publica, "
        "autorizacion registrada, regiones y limites confirmados y una forma de "
        "verificar el contador antes/despues. Mientras falte cualquiera de esos "
        "puntos, el sistema no envia likes.</p></div>"
        + _like_boost()
        + slot_html("mid")
        + "</div></section>"
    )


def _screen_historial(*, last_token: str, last_uid: str, last_region: str,
                      last_status: str, last_likes_added: int | None) -> str:
    """Historial. Sin token no hay nada que mostrar, y se dice por que."""
    if not last_token:
        body = (
            '<div class="appcard"><h2>Sin solicitudes registradas</h2>'
            '<p class="lead">Cuando registres una solicitud, su '
            "estado aparecera aqui. Guardamos el token de seguimiento, no el historial "
            "completo: es la unica forma de consultar o retirar una peticion.</p></div>"
        )
    else:
        added = "no disponible" if last_likes_added is None else str(last_likes_added)
        body = (
            '<div class="appcard"><h2>Solicitud registrada</h2>'
            '<p class="lead">Guardalo: el token no volvera a '
            "mostrarse y es la unica forma de consultar o retirar la solicitud.</p>"
            '<div class="sp12"></div>'
            f'<div class="payline"><span>Token</span><b>{esc(last_token)}</b></div>'
            f'<div class="payline"><span>UID</span><b>{esc(last_uid)}</b></div>'
            f'<div class="payline"><span>Region</span>'
            f'<b>{esc(last_region) or "sin region"}</b></div>'
            f'<div class="payline"><span>Estado</span><b>{esc(last_status)}</b></div>'
            f'<div class="payline"><span>Cantidad confirmada</span>'
            f"<b>{esc(added)}</b></div>"
            '<p class="honest">Un estado de exito del proveedor no es prueba de '
            "entrega: solo un contador antes/despues verificado confirmaria likes "
            "reales.</p></div>"
        )
    return (
        '<section class="screen" id="scr-historial" aria-label="Historial">'
        '<div class="wrap-app">' + body + "</div></section>"
    )


def _ff_character() -> str:
    """Personaje estilo Free Fire para la cabecera de Planes.

    Se dibuja en SVG en linea, no como fichero: la CSP es ``default-src
    'none'`` y una ``<img>`` externa no cargaria. Lleva los brazos cruzados,
    barba de veterano y gorra de pase de hip hop, con el borde plano hacia
    delante, que es lo que separa la silueta de un retrato generico.
    """
    return (
        '<svg class="ffchar" viewBox="0 0 300 330" role="img" '
        'aria-label="Personaje con gorra de pase y brazos cruzados">'
        "<defs>"
        '<radialGradient id="ff-glow" cx="50%" cy="40%" r="62%">'
        '<stop offset="0" stop-color="#E6C169" stop-opacity=".30"/>'
        '<stop offset="1" stop-color="#E6C169" stop-opacity="0"/></radialGradient>'
        '<linearGradient id="ff-jacket" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#242c34"/>'
        '<stop offset="1" stop-color="#0d1115"/></linearGradient>'
        '<linearGradient id="ff-skin" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#e8b183"/>'
        '<stop offset="1" stop-color="#c9885a"/></linearGradient>'
        '<linearGradient id="ff-cap" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#2b333d"/>'
        '<stop offset="1" stop-color="#12171c"/></linearGradient>'
        '<linearGradient id="ff-beard" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#dfe5ea"/>'
        '<stop offset="1" stop-color="#9aa5b0"/></linearGradient>'
        "</defs>"
        # Halo
        '<ellipse cx="150" cy="150" rx="146" ry="158" fill="url(#ff-glow)"/>'
        # Torso y chaqueta
        '<path d="M76 330V214c0-26 18-44 44-52h60c26 8 44 26 44 52v116Z" '
        'fill="url(#ff-jacket)" stroke="#39424d" stroke-width="2"/>'
        # Hombreras con filo dorado
        '<path d="M76 224c4-22 20-38 44-46l14 26-30 34Z" fill="#1a2129" '
        'stroke="#8a6f2f" stroke-width="1.6"/>'
        '<path d="M224 224c-4-22-20-38-44-46l-14 26 30 34Z" fill="#1a2129" '
        'stroke="#8a6f2f" stroke-width="1.6"/>'
        # Cuello
        '<path d="M132 138h36v34h-36z" fill="#c9885a"/>'
        # Cabeza
        '<ellipse cx="150" cy="106" rx="43" ry="49" fill="url(#ff-skin)"/>'
        '<ellipse cx="107" cy="112" rx="7" ry="11" fill="#c9885a"/>'
        '<ellipse cx="193" cy="112" rx="7" ry="11" fill="#c9885a"/>'
        # Barba de veterano
        '<path d="M104 104c0 44 20 74 46 74s46-30 46-74c0 24-16 40-46 40s-46-16-46-40Z" '
        'fill="url(#ff-beard)"/>'
        '<path d="M126 138c6 8 14 12 24 12s18-4 24-12c-6 12-14 18-24 18s-18-6-24-18Z" '
        'fill="#8a949f" opacity=".55"/>'
        # Bigote
        '<path d="M130 124c6-6 14-6 20 0 6-6 14-6 20 0-6 4-13 5-20 2-7 3-14 2-20-2Z" '
        'fill="#c9d1d9"/>'
        # Cejas y ojos encendidos
        '<path d="M124 92l20-6M176 92l-20-6" stroke="#7a838d" stroke-width="4" '
        'stroke-linecap="round"/>'
        '<ellipse cx="134" cy="102" rx="6" ry="4.4" fill="#FFC94D"/>'
        '<ellipse cx="166" cy="102" rx="6" ry="4.4" fill="#FFC94D"/>'
        # Nariz
        '<path d="M150 104v12l-6 5" fill="none" stroke="#a86e46" stroke-width="2.4" '
        'stroke-linecap="round"/>'
        # Gorra de pase, visera plana hacia delante
        '<path d="M96 74c0-25 24-42 54-42s54 17 54 42c0 6-2 10-6 12H102c-4-2-6-6-6-12Z" '
        'fill="url(#ff-cap)" stroke="#39424d" stroke-width="2"/>'
        '<path d="M96 78h108c4 0 6 3 6 6s-2 6-6 6H96c-4 0-6-3-6-6s2-6 6-6Z" '
        'fill="#1a2129"/>'
        '<path d="M198 74h74c6 0 10 4 10 9s-4 9-10 9h-74Z" fill="#141a20" '
        'stroke="#8a6f2f" stroke-width="1.6"/>'
        '<path d="M150 32c-8 0-14 4-16 10h32c-2-6-8-10-16-10Z" fill="#39424d"/>'
        # Emblema dorado del pase
        '<path d="M138 52l7 6 9-11 9 11 7-6-3 16h-26Z" fill="#E6C169"/>'
        # Brazos cruzados
        '<g stroke-linecap="round">'
        '<rect x="66" y="236" width="170" height="42" rx="21" fill="#1a2129" '
        'stroke="#39424d" stroke-width="2" transform="rotate(-8 151 257)"/>'
        '<rect x="66" y="252" width="170" height="42" rx="21" fill="#222a33" '
        'stroke="#39424d" stroke-width="2" transform="rotate(8 151 273)"/>'
        "</g>"
        # Puños
        '<circle cx="78" cy="266" r="19" fill="url(#ff-skin)"/>'
        '<circle cx="224" cy="264" r="19" fill="url(#ff-skin)"/>'
        # Puno que asoma sobre el cruce
        '<circle cx="150" cy="252" r="18" fill="url(#ff-skin)" stroke="#c9885a" '
        'stroke-width="1.6"/>'
        '<path d="M140 248h20M140 255h20" stroke="#c9885a" stroke-width="1.6" '
        'stroke-linecap="round"/>'
        # Filos dorados del cruce
        '<path d="M92 240h116M92 276h116" stroke="#8a6f2f" stroke-width="1.6" '
        'opacity=".7"/>'
        "</svg>"
    )


def _screen_planes() -> str:
    """Planes oficiales, leidos de la fuente unica (``app.plans``).

    Los tres niveles van en una rejilla de tres columnas parejas, como el
    boceto, para que la pantalla no crezca en una lista larga y se lea de un
    vistazo. Cada tarjeta es un flex en columna y el boton lleva ``margin-top:auto``
    para que los tres botones queden alineados aunque el texto varie.
    """
    cards = []
    for plan in PLANS:
        feats = [
            f"{plan.likes_per_day:,} likes al dia".replace(",", "."),
            f"Consultas: {plan.uid_queries_label}",
            plan.history,
            plan.support,
        ]
        lis = "".join(
            f"<li>{_svg('check')}<span>{esc(f)}</span></li>" for f in feats
        )
        rec = " rec" if plan.recommended else ""
        ribbon = '<span class="ribbon">MAS POPULAR</span>' if plan.recommended else ""
        cards.append(
            f'<div class="plan{rec}">{ribbon}'
            f'<div class="crown">{_svg("crown")}</div>'
            f'<div class="pn">{esc(plan.name)}</div>'
            f'<div class="pd">{esc(plan.tagline)}</div>'
            f'<div class="pp">${plan.price_usd}<small> / mes</small></div>'
            f"<ul>{lis}</ul>"
            f'<button class="abtn" type="button" data-plan="{esc(plan.code)}" '
            f'data-name="{esc(plan.name)}" data-price="{plan.price_usd}">Elegir plan</button>'
            "</div>"
        )
    return (
        '<section class="screen" id="scr-planes" aria-label="Planes">'
        '<div class="wrap-app">'
        '<div class="planhead">'
        + _ff_character()
        + '<span class="veil"></span>'
        '<div class="in">'
        '<span class="bar"></span>'
        "<h1>PLANES</h1><h2>GRIID.ONLINE</h2>"
        "<p>Elige el plan que mejor se adapte a tus necesidades.</p>"
        '<span class="pill">' + _svg("crown") + "Mas popular</span>"
        "</div></div>"
        '<div class="planrow">' + "".join(cards) + "</div>"
        '<p class="honest">Los precios y limites salen de <code>app/plans.py</code>, '
        "la unica fuente de verdad. Los botones abren una simulacion de pago: no se "
        "cobra nada mientras no haya un proveedor autorizado.</p>"
        "</div></section>"
    )



# --------------------------------------------------------------------------- #
# Modales: anuncio premiado y pago
# --------------------------------------------------------------------------- #
def _ad_watch_seconds() -> int:
    """Segundos que dura el anuncio premiado de la consola.

    Sale de la misma configuracion que valida el backend al cobrar
    (``ad_min_watch_seconds``): si el reloj dijera 5 s y la puerta exigiera 15,
    la barra llenaria antes de que el cobro fuera aceptable y la consulta se
    quedaria sin ejecutar. Una sola fuente para las dos puntas.
    """
    return max(1, int(settings.ad_min_watch_seconds))


def _reward_stage(*, nonce: str = "") -> str:
    """Escenario del anuncio premiado.

    Con una red configurada devuelve la unidad real dentro del mismo marco; sin
    ella, el video simulado de siempre. Las dos rutas dicen lo que son: la real
    se rotula *Publicidad* (lo hace ``ad_unit_html``) y la simulada no se hace
    pasar por anuncio de nadie.
    """
    unit = ad_unit_html(nonce=nonce)
    if unit:
        return '<div class="adstage real">' + unit + "</div>"
    return (
        '<div class="adstage"><div class="play">&#9654;</div>'
        f'<div id="ad-note">Video simulado de {_ad_watch_seconds()} s</div></div>'
    )


def _notif_panel(*, notifications: list[dict] | None, csrf: str = "") -> str:
    """Panel de notificaciones (M94): overlay con las alertas reales.

    Las alertas no se guardan: se derivan de follows, comentarios y reacciones
    que ya existen, asi que no hay nada que inventar. Sin sesion no se pinta.
    """
    if notifications is None:
        return ""
    if notifications:
        rows = ""
        for n in notifications:
            actor = n.get("actor") or {}
            name = actor.get("display_name") or "Jugador"
            icon = {"seguidor": "users", "comentario": "help", "reaccion": "heart"}.get(
                n.get("kind"), "bell"
            )
            rows += (
                '<a class="nrow" href="' + esc(n.get("href") or "/cuenta") + '">'
                f'<span class="nico" aria-hidden="true">{_svg(icon)}</span>'
                f'<span class="ntx"><b>{esc(name)}</b> {esc(n.get("text"))}</span>'
                "</a>"
            )
    else:
        rows = (
            '<p class="lead">No tienes alertas por ahora. Cuando alguien te siga, '
            "comente o reaccione a una publicacion tuya, aparecera aqui.</p>"
        )
    return (
        '<div class="ov" id="ov-notif" role="dialog" aria-modal="true" '
        'aria-label="Notificaciones"><div class="card">'
        '<h3 style="margin:0 0 12px">Notificaciones</h3>'
        + rows
        + f'<input type="hidden" id="notif-csrf" value="{esc(csrf)}">'
        "</div></div>"
    )


def _modals(*, payment_mode: str = "off", nonce: str = "") -> str:
    """Modales de anuncio premiado y de pago.

    ``payment_mode`` refleja el estado real del cobro (``off``/``sandbox``/
    ``live``). El modal nunca promete un cobro que el backend no pueda hacer.
    """
    if payment_mode == "live":
        pay_badge = "Pasarela habilitada"
        pay_note = "Se abrira la pasarela de pago del plan elegido."
        pay_label = "Pagar con PayPal"
    elif payment_mode == "sandbox":
        pay_badge = "PayPal Sandbox"
        pay_note = (
            "Credenciales de prueba detectadas: es un ensayo y no se cobra nada. "
            "El cobro real sigue cerrado hasta que exista un proveedor autorizado."
        )
        pay_label = "Probar el cobro (ensayo)"
    else:
        pay_badge = "Pasarela simulada"
        pay_note = (
            "Esta ventana no llama a ninguna pasarela y no cobra nada. El cobro "
            "real sigue cerrado hasta que exista un proveedor autorizado: la "
            "unica puerta es <code>checkout_enabled()</code>."
        )
        pay_label = "Simular la suscripcion"
    if ads_ready():
        ad_badge = "Publicidad"
        ad_honest = (
            "El espacio superior lo llena la red de anuncios configurada. Al "
            "terminar se ejecuta la consulta del UID; el despacho de likes sigue "
            "deshabilitado, asi que no se promete ninguna entrega."
        )
    else:
        ad_badge = "Anuncio de ejemplo"
        ad_honest = (
            "Ningun anuncio real se carga en este modo. Al terminar se ejecuta la "
            "consulta del UID; el despacho de likes sigue deshabilitado, asi que no "
            "se promete ninguna entrega."
        )
    return (
        # Video premiado. La barra avanza de verdad durante 5 s y solo entonces se
        # ejecuta la accion que el usuario pidio.
        '<div class="ov" id="ov-ad" role="dialog" aria-modal="true" '
        'aria-labelledby="ad-title"><div class="card">'
        f'<span class="gate">{ad_badge}</span>'
        '<h3 id="ad-title">Anuncio premiado</h3>'
        '<p>Mira el anuncio completo para desbloquear la consulta. Se ejecuta sola al '
        "terminar.</p>"
        # Con la red de anuncios configurada, el espacio premiado lo llena la
        # unidad real. Sin ella se mantiene el video simulado, que se anuncia
        # como simulado: nunca se presenta un hueco vacio como anuncio.
        + _reward_stage(nonce=nonce)
        + '<div class="prog"><i id="ad-bar"></i></div>'
        '<div style="display:flex;justify-content:space-between;margin-top:8px;'
        'font-size:11.5px;color:#8b96a8"><span id="ad-state">Preparando…</span>'
        f'<span class="count" id="ad-count">{_ad_watch_seconds()} s</span></div>'
        '<div class="row2">'
        '<button class="abtn ghost" id="ad-cancel" type="button">Cancelar</button>'
        "</div>"
        f'<p class="honest">{ad_honest}</p>'
        "</div></div>"
        # Pasarela de pago. El rotulo y la nota reflejan el estado real del cobro.
        '<div class="ov" id="ov-pay" role="dialog" aria-modal="true" '
        'aria-labelledby="pay-title"><div class="card">'
        f'<span class="gate">{pay_badge}</span>'
        '<h3 id="pay-title">Confirmar plan</h3>'
        '<p id="pay-sub">Revisa el resumen antes de continuar.</p>'
        '<div class="sp12"></div>'
        '<div class="payline"><span>Plan</span><b id="pay-plan">—</b></div>'
        '<div class="payline"><span>Periodo</span><b>1 mes</b></div>'
        '<div class="payline"><span>Total</span><b id="pay-total">$0</b></div>'
        '<div class="row2">'
        '<button class="abtn ghost" id="pay-cancel" type="button">Cancelar</button>'
        f'<button class="abtn gold" id="pay-go" type="button">{pay_label}</button>'
        "</div>"
        f'<p class="honest">{pay_note}</p>'
        "</div></div>"
    )


# --------------------------------------------------------------------------- #
# Script
# --------------------------------------------------------------------------- #
_SCRIPT = r"""
(function(){
 "use strict";
 var $=function(id){return document.getElementById(id);};
 var body=document.body;
 var REAL=body.getAttribute("data-real")==="1";
 var READY=body.getAttribute("data-source-ready")==="1";

 /* ---------------- iconos y recursos locales ---------------- */
 /* El marcado los usa por nombre; aqui se resuelven a un <svg> inline, sin
    peticion, para que la CSP no necesite abrir ningun host remoto. */
 var ICON={
   crown:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M3 8l4 3 5-7 5 7 4-3-2 11H5z"/></svg>',
   star:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9L12 3Z"/></svg>',
   ball:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 3v18M3.5 9h17M3.5 15h17"/></svg>',
   shirt:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M8 3l4 2 4-2 4 3-2.5 3-1.5-1v11H8V8L6.5 9 4 6l4-3Z"/></svg>',
   shoe:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M3 16h18v3H3v-3Zm2-6c2 .5 3 2 5 2.5S14 12 16 13h5l-3-3-3-1-1-2H9l-2 2-2 1Z"/></svg>',
   cap:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M3 15h18a9 9 0 0 0-9-6 9 9 0 0 0-9 6Zm4 0v2h10v-2"/></svg>',
   paw:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M8 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm8 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM5.5 14a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6Zm13 0a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6ZM12 21c3 0 5-1.6 5-3.6S15 13 12 13s-5 2.4-5 4.4S9 21 12 21Z"/></svg>',
   crosshair:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/></svg>',
   backpack:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M7 8a5 5 0 0 1 10 0v12H7V8Zm3 4h4M9 20v-4h6v4"/></svg>',
   run:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><circle cx="13" cy="3.5" r="1.6"/><path d="M12 8l-4 2 1 4-3 5M12 8l3 2 1 4 3 2M9 12h5"/></svg>',
   moto:'<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="5" cy="15" r="3"/><circle cx="19" cy="15" r="3"/><path d="M5 15h4l3-6h5l2 6"/></svg>'
 };
 var ASSET={
   shirt:"/static/design/inventory-item-jacket.webp",
   cap:"/static/design/inventory-item-cap.webp",
   backpack:"/static/design/inventory-item-backpack.webp",
   moto:"/static/design/inventory-item-motorcycle.webp"
 };

 /* ---------------- contadores en pantalla ---------------- */
 var nQ=0,nA=0;
 function bump(which){
   if(which==="q"){nQ++;$("c-queries").textContent=String(nQ);}
   else{nA++;$("c-ads").textContent=String(nA);}
 }
 /* Persistimos solo en memoria de la pestana: un contador que sobrevive a un
    recargo aparentaria una cuenta real que no existe. */

 /* ---------------- avisos ---------------- */
 function setMsg(text,kind){
   var m=$("msg"); if(!m) return;
   m.className="banner "+(kind||""); m.textContent=text;
   m.style.display=text?"block":"none";
 }
 function clearMsg(){var m=$("msg"); if(m){m.style.display="none";m.textContent="";}}
 /* Un error ofrece reintentar con un toque en vez de pedir el UID otra vez. */
 function setMsgRetry(text,kind){
   setMsg(text,kind);
   var m=$("msg"); if(!m) return;
   var b=document.createElement("button");
   b.className="abtn ghost"; b.type="button"; b.textContent="Reintentar";
   b.style.marginTop="10px"; b.style.width="auto";
   b.addEventListener("click",function(){
     if(lastQuery) fetchProfile(lastQuery.uid,lastQuery.region);
   });
   m.appendChild(b);
 }
 /* Procedencia: de donde salio el dato y cuando se leyo, para que nada en la
    pagina sugiera un flujo en vivo. */
 function provenance(resp){
   var when=resp.consulted_at?new Date(resp.consulted_at):null;
   var whenTxt=(when&&!isNaN(when.getTime()))?when.toLocaleString():"fecha no disponible";
   return el("p","lead","Fuente: "+(resp.data_origin||resp.source||"desconocida")+
     " · Consultado: "+whenTxt);
 }

 /* ---------------- pantallas ---------------- */
 /* TABS es la lista de pantallas validas, no la barra: "likes" sigue siendo un
    destino real (el formulario de solicitud) al que se llega desde los accesos
    del inicio, aunque no tenga boton propio en la barra. */
 var TABS=["inicio","comunidad","perfiles","likes","historial","planes"];
 function go(name){
   if(TABS.indexOf(name)<0) name="inicio";
   TABS.forEach(function(k){
     var s=$("scr-"+k); if(s) s.classList.toggle("active",k===name);
   });
   Array.prototype.forEach.call(
     document.querySelectorAll("#tabbar button"),
     function(b){b.setAttribute("aria-current",b.getAttribute("data-go")===name?"true":"false");}
   );
   /* Un cambio de pantalla no debe dejar el foco en un boton que ya no se ve. */
   window.scrollTo(0,0);
   var s=$("scr-"+name);
   if(s){var h=s.querySelector("h1,h2"); if(h){h.setAttribute("tabindex","-1");h.focus();}}
 }

 /* ---------------- misiones: pestanas, cuenta atras y cobro ---------------- */
 /* Las pestanas son estado local: se alterna ``aria-selected`` y se muestra el
    panel que toca, sin recargar. La cuenta atras se calcula desde el servidor
    (``data-ms-seconds``) y se refresca cada segundo. El cobro llama al endpoint
    y, si sale bien, recarga la pantalla para que el saldo y el progreso sean
    los del servidor, no una copia optimista. */
 (function(){
   var tabs=document.querySelectorAll(".mstabs button[data-ms]");
   if(!tabs.length) return;
   function show(key){
     Array.prototype.forEach.call(tabs,function(b){
       b.setAttribute("aria-selected",b.getAttribute("data-ms")===key?"true":"false");
     });
     Array.prototype.forEach.call(document.querySelectorAll(".mspanel"),function(p){
       p.classList.toggle("active",p.getAttribute("data-msp")===key);
     });
   }
   Array.prototype.forEach.call(tabs,function(b){
     b.addEventListener("click",function(){show(b.getAttribute("data-ms"));});
   });
   function pad(n){return (n<10?"0":"")+n;}
   function tick(){
     Array.prototype.forEach.call(
       document.querySelectorAll("[data-ms-reset]"),
       function(elm){
         var left=parseInt(elm.getAttribute("data-ms-seconds"),10)||0;
         if(left<=0){elm.textContent="Renovando…";return;}
         var d=Math.floor(left/86400),h=Math.floor((left%86400)/3600),
             m=Math.floor((left%3600)/60),s=left%60;
         elm.textContent="Se renueva en "+
           (d>0?d+"d ":"")+pad(h)+":"+pad(m)+":"+pad(s);
         elm.setAttribute("data-ms-seconds",String(left-1));
       });
   }
   tick();
   setInterval(tick,1000);
   Array.prototype.forEach.call(
     document.querySelectorAll("[data-ms-claim]"),
     function(btn){
       btn.addEventListener("click",function(){
         var key=btn.getAttribute("data-ms-claim");
         var token=$("ms-csrf");
         btn.disabled=true;
         var body="mission_key="+encodeURIComponent(key)+
           (token?"&csrf_token="+encodeURIComponent(token.value):"");
         fetch("/cuenta/misiones/cobrar",{
           method:"POST",
           headers:{"Content-Type":"application/x-www-form-urlencoded"},
           body:body
         }).then(function(r){return r.json();}).then(function(resp){
           if(resp&&resp.ok){location.reload();return;}
           btn.disabled=false;
           if(resp&&resp.message){
             var note=document.createElement("span");
             note.className="msitem-d"; note.textContent=resp.message;
             btn.parentNode.appendChild(note);
           }
         }).catch(function(){btn.disabled=false;});
       });
     });
 })();

 /* ---------------- menu desplegable ---------------- */
 /* El desplegable de accesos secundarios es un <details>: abre y cierra solo,
    sin JS. Aqui solo se cierra al pulsar fuera o con Escape, que es lo que el
    elemento nativo no hace. */
 var mnav=$("mnav");
 document.addEventListener("click",function(ev){
   if(mnav&&mnav.open&&!mnav.contains(ev.target)) mnav.open=false;
 });
 document.addEventListener("keydown",function(ev){
   if(ev.key==="Escape"){
     if(mnav&&mnav.open) mnav.open=false;
     closeOv("ov-ad"); closeOv("ov-pay");
   }
 });

 /* ---------------- modales genericos ---------------- */
 var openStack=[];
 function openOv(id){
   var ov=$(id); if(!ov) return;
   openStack.push(document.activeElement);
   ov.classList.add("on");
   var f=ov.querySelector("button"); if(f) f.focus();
 }
 function closeOv(id){
   var ov=$(id); if(!ov||!ov.classList.contains("on")) return;
   ov.classList.remove("on");
   var back=openStack.pop();
   if(back&&back.focus) back.focus();
 }
 Array.prototype.forEach.call(document.querySelectorAll(".ov"),function(ov){
   ov.addEventListener("click",function(ev){ if(ev.target===ov) closeOv(ov.id); });
 });

 /* ---------------- centro de notificaciones ---------------- */
 /* El panel se sirve ya renderizado en el HTML (sin peticion extra) y se abre
    como un overlay. Al abrirlo se marca como visto en el servidor: el contador
    de la campana deja de contar lo que el usuario acaba de leer. */
 var nbell=$("btn-notif");
 if(nbell){
   nbell.addEventListener("click",function(){ openOv("ov-notif"); markNotifsSeen(); });
 }
 function markNotifsSeen(){
   var token=$("notif-csrf");
   if(!token||!window.fetch) return;
   try{
     fetch("/cuenta/notificaciones/visto",{method:"POST",credentials:"same-origin",
       headers:{"Content-Type":"application/x-www-form-urlencoded"},
       body:"csrf_token="+encodeURIComponent(token.value)}).then(function(){
         var b=document.querySelector("#btn-notif .nbadge");
         if(b) b.remove();
       });
   }catch(e){/* Sin fetch el panel sigue funcionando: solo no se apaga el globo. */}
 }

 /* ---------------- anuncio premiado ---------------- */
 var pending=null,adTimer=null,adLeft=__AD_SECS__;
 function stopAd(){
   if(adTimer){window.clearInterval(adTimer);adTimer=null;}
   var bar=$("ad-bar"); if(bar) bar.style.width="0%";
 }
 /* El progreso es real: avanza con el reloj, no con un temporizador que solo
    espera. Si el usuario cancela, no se ejecuta nada. */
 function ejecutarConsultaConAnuncio(){
   var uid=($("uid")&&$("uid").value||"").trim();
   if(!/^[0-9]{5,20}$/.test(uid)){
     go("inicio");
     setMsg("Introduce un UID numerico valido (solo digitos) antes de continuar.","bad");
     return;
   }
   pending={uid:uid};
   adLeft=__AD_SECS__;
   $("ad-state").textContent="Reproduciendo…";
   $("ad-count").textContent=adLeft+" s";
   /* Con una red configurada el marco lo llena la unidad real y no existe
      ``ad-note``: se toca solo si esta, para no romper el reloj del premio. */
   var note=$("ad-note"); if(note) note.textContent="Video simulado de __AD_SECS__ s";
   $("ad-bar").style.width="0%";
   openOv("ov-ad");
   adTimer=window.setInterval(function(){
     adLeft--;
     var pct=((__AD_SECS__-Math.max(adLeft,0))/__AD_SECS__)*100;
     $("ad-bar").style.width=pct+"%";
     $("ad-count").textContent=Math.max(adLeft,0)+" s";
     if(adLeft<=0){
       stopAd();
       $("ad-state").textContent="Completado";
       bump("a");
       closeOv("ov-ad");
       var job=pending; pending=null;
       if(job) fetchProfile(job.uid,"");
     }
   },1000);
 }
 /* El modal premiado sigue existiendo: lo abre la consulta con anuncio desde
   ``fetchProfile`` cuando la fuente lo pide. Se deja el cableado del reloj. */
window.ejecutarConsultaConAnuncio=ejecutarConsultaConAnuncio;
var adCancel=$("ad-cancel");
 if(adCancel) adCancel.addEventListener("click",function(){
   stopAd(); pending=null; closeOv("ov-ad");
   setMsg("Anuncio cancelado. No se ejecuto la consulta.","bad");
 });

 /* ---------------- pago simulado ---------------- */
 function openPay(plan,label,price){
   $("pay-plan").textContent=label;
   $("pay-total").textContent="$"+price+" USD";
   $("pay-sub").textContent="Vas a suscribirte al plan "+label+" por 1 mes.";
   $("pay-go").setAttribute("data-plan",plan);
   openOv("ov-pay");
 }
 var payCancel=$("pay-cancel");
 if(payCancel) payCancel.addEventListener("click",function(){closeOv("ov-pay");});
 var payGo=$("pay-go");
 if(payGo) payGo.addEventListener("click",function(){
   var plan=payGo.getAttribute("data-plan")||"";
   closeOv("ov-pay");
   setMsg("Simulacion completada: no se cobro nada. El plan "+plan.toUpperCase()+
     " se activara cuando el cobro real este habilitado.","warn");
   go("planes");
 });

 /* ---------------- resultados ---------------- */
 var result=$("result");
 function el(tag,cls,text){
   var n=document.createElement(tag);
   if(cls) n.className=cls;
   if(text!=null) n.textContent=text;
   return n;
 }
 function clear(node){while(node.firstChild) node.removeChild(node.firstChild);}
 function rarityClass(r){
   var s=String(r||"").toLowerCase();
   if(s.indexOf("mit")>=0||s.indexOf("myth")>=0) return "bad";
   if(s.indexOf("leg")>=0) return "warn";
   if(s.indexOf("epi")>=0) return "vio";
   return "";
 }
 /* El rango oculto se dice "oculto"; nunca se sustituye por un cero, que seria
    un dato falso. */
 function fieldValue(ranks,key){
   var v=ranks&&ranks[key];
   if(v==null||v==="") return "no disponible";
   if(v==="oculto") return "oculto";
   return String(v);
 }
 function card(label,value){
   var t=el("div","tile");
   t.appendChild(el("div","k",label));
   var v=el("div","v",value);
   /* "oculto" es un dato, no un hueco: se pinta atenuado, sin el realce del
      acento, pero la celda nunca se deja en blanco. */
   if(value==="oculto"){ v.style.opacity=".68"; } else { v.classList.add("gold"); }
   t.appendChild(v);
   return t;
 }
 /* Tira de rangos del boceto: Likes, Rango BR y Rango CS en tres celdas. Un
    rango oculto se rotula "Oculto" con su icono; una fuente que no contesta
    deja la celda en "no disponible", nunca en cero. */
 function ranksStrip(resp){
   var rk=resp.ranks||{};
   var s=el("div","ranks");
   var mk=function(k,v){var d=el("div");d.appendChild(el("div","k",k));
     d.appendChild(el("b",null,v));return d;};
   s.appendChild(mk("Likes",resp.likes==null?"no disponible":String(resp.likes)));
   s.appendChild(mk("Rango BR",fieldValue(rk,"br")));
   var cs=el("div"); cs.appendChild(el("div","k","Rango CS"));
   var v=fieldValue(rk,"cs");
   if(v==="oculto"){
     var h=el("b","hid");
     h.innerHTML=ICON.crown; h.appendChild(document.createTextNode("Oculto"));
     cs.appendChild(h);
   } else { cs.appendChild(el("b",null,v)); }
   s.appendChild(cs);
   return s;
 }
 function monogram(name){
   var s=String(name||"?").trim();
   return s?s.charAt(0).toUpperCase():"?";
 }
 /* Ficha del jugador: avatar, apodo, UID, region y nivel. El avatar es un
    monograma neutro: la fuente no devuelve la foto del jugador y poner una
    ilustracion generica haria creer que es su personaje. */
 function profileCard(resp){
   var p=el("div","pcard");
   p.appendChild(el("span","shape"));
   var row=el("div","row");
   var av=el("div","av");
   var ph=el("div");
   ph.style.cssText="width:100%;height:100%;border-radius:50%;display:grid;"+
     "place-items:center;background:#141A20;font-family:var(--fcond);"+
     "font-size:40px;font-weight:800;color:var(--primary)";
   ph.textContent=monogram(resp.nickname);
   av.appendChild(ph); row.appendChild(av);
   var info=el("div","info");
   var nm=el("div","nm");
   nm.appendChild(document.createTextNode(resp.nickname||("UID "+String(resp.uid))));
   var c=el("span"); c.innerHTML=ICON.crown; nm.appendChild(c);
   info.appendChild(nm);
   var uid=el("div","uid");
   uid.appendChild(el("span",null,"UID: "+String(resp.uid)));
   info.appendChild(uid);
   info.appendChild(el("p","quote","Perfil consultado por UID en la fuente activa."));
   var reg=el("div","region");
   var ri=el("span","ic"); ri.innerHTML=ICON.ball; reg.appendChild(ri);
   var rt=el("span");
   rt.appendChild(document.createTextNode("Region"));
   rt.appendChild(el("br"));
   rt.appendChild(el("b",null,resp.region||"desconocida"));
   reg.appendChild(rt); info.appendChild(reg);
   row.appendChild(info); p.appendChild(row);
   var lvl=el("span","lvl");
   lvl.innerHTML=ICON.star;
   lvl.appendChild(document.createTextNode("Nivel "+
     (resp.level==null?"no disponible":String(resp.level))));
   p.appendChild(lvl);
   p.appendChild(ranksStrip(resp));
   return p;
 }
 /* Categorias del inventario del boceto. El recuento sale de agrupar el
    equipamiento que devolvio la fuente: no hay cifras de adorno. Las claves se
    comparan con el ``slot`` (que es el dato fino: "torso", "zapatos",
    "mascota"...) y, si no casa, con la ``category`` ancha ("CLOTHES", "PET"). */
 var CATS=[
   ["shirt","Ropa",["ropa","torso","piernas","camisa","traje","pantalon","shorts",
     "singlet","outfit","shirt","jacket","top","cloth"]],
   ["shoe","Zapatos",["zapato","shoe","sneaker","bota","boot","foot"]],
   ["cap","Accesorios",["accesor","cap","hat","gorra","head","rostro","face",
     "mascara","mask","gafa","glasses","bandana","paint"]],
   ["paw","Mascotas",["mascota","pet","paw","animal"]],
   ["crosshair","Armas",["arma","weapon","gun","rifle","pistol","skin"]],
   ["backpack","Mochilas",["mochila","backpack","bag","paracaida","glider"]],
   ["run","Emotes",["emote","baile","dance","gesto"]],
   ["moto","Vehiculos",["vehic","moto","car","bike","jeep"]],
 ];
 function catOf(it){
   var slot=String(it.slot||"").toLowerCase();
   var cat=String(it.category||"").toLowerCase();
   var name=String(it.name||"").toLowerCase();
   /* Primera pasada: solo el ``slot`` y el nombre, que son el dato fino. Asi
      "zapatos" cae en Zapatos aunque su categoria ancha diga CLOTHES; si
      mirasemos la categoria primero, todo el vestuario caeria en Ropa. */
   var fine=slot+" "+name;
   for(var i=0;i<CATS.length;i++){
     var keys=CATS[i][2];
     for(var j=0;j<keys.length;j++){ if(fine.indexOf(keys[j])>=0) return i; }
   }
   /* Respaldo por la categoria ancha de la fuente, solo si el slot no dijo nada:
      una prenda sin slot reconocible no debe quedarse fuera de la suma. */
   if(cat.indexOf("cloth")>=0) return 0;
   if(cat.indexOf("pet")>=0) return 3;
   return -1;
 }
 function inventory(resp){
   var eq=resp.equipped||[];
   var counts=[0,0,0,0,0,0,0,0];
   eq.forEach(function(it){var i=catOf(it); if(i>=0) counts[i]++;});
   var box=el("div","appcard");
   box.appendChild(el("h2",null,"Inventario"));
   var grouped=counts.reduce(function(a,b){return a+b;},0);
   box.appendChild(el("p","lead",eq.length
     ? eq.length+" objetos devueltos por la fuente, agrupados por categoria."
     : "La fuente no devolvio equipamiento para este UID."));
   var g=el("div","inv");
   CATS.forEach(function(c,i){
     var a=el("article");
     var ph=el("div","ph");
     /* Solo hay foto local para cuatro categorias. En las demas se dibuja el
        icono: repetir la foto de la mochila para "Emotes" haria creer que el
        objeto es otro. */
     if(ASSET[c[0]]){
       var img=el("img");
       img.src=ASSET[c[0]]; img.alt=""; img.loading="lazy";
       ph.appendChild(img);
     } else {
       var ic0=el("span"); ic0.innerHTML=ICON[c[0]]||ICON.backpack;
       ph.appendChild(ic0);
     }
     a.appendChild(ph);
     var lb=el("div","lb");
     var ic=el("span"); ic.innerHTML=ICON[c[0]]||""; lb.appendChild(ic);
     lb.appendChild(document.createTextNode(c[1]));
     lb.appendChild(el("br"));
     lb.appendChild(el("b",null,String(counts[i])));
     a.appendChild(lb); g.appendChild(a);
   });
   box.appendChild(g);
   /* Los objetos que no casan con ninguna categoria del boceto no se esconden:
      se dice cuantos quedaron fuera para que la suma cuadre con el total. */
   if(eq.length&&grouped<eq.length){
     box.appendChild(el("p","honest",(eq.length-grouped)+
       " objetos (avatar, banner, titulo u otros) no pertenecen a las categorias "+
       "del inventario y no se cuentan en la rejilla."));
   }
   return box;
 }
 function tiles(resp){
   var wrap=el("div");
   var g=el("div","tiles");
   g.appendChild(card("Credito",
     resp.credit_score==null?"no disponible":String(resp.credit_score)));
   g.appendChild(card("Nivel",
     resp.level==null?"no disponible":String(resp.level)));
   wrap.appendChild(g);
   /* Visibilidad de rango: cuando una bandera dice "oculto" lo decimos, en vez
      de presentar un rango que el jugador oculta como si fuera publico. Una
      bandera ausente no cuenta como oculta: se compara con el numero 0
      explicito, nunca con un valor que falta. */
   var rk=resp.ranks||{};
   var hidden=[];
   var brShow=rk.show_br_rank;
   var csShow=rk.show_cs_rank;
   if(typeof brShow==="number"&&brShow===0) hidden.push("BR");
   if(typeof csShow==="number"&&csShow===0) hidden.push("CS");
   if(hidden.length){
     wrap.appendChild(el("p","lead",
       "El jugador oculta su rango: "+hidden.join(", ")+"."));
   }
   return wrap;
 }
 function gallery(resp){
   var eq=resp.equipped||[];
   var box=el("div","appcard");
   var h=el("h2",null,"Equipamiento");
   box.appendChild(h);
   box.appendChild(el("p","lead",eq.length+" objetos devueltos por la fuente"));
   if(!eq.length){
     box.appendChild(el("p","lead","No hay equipamiento en los datos devueltos."));
     return box;
   }
   var grid=el("div","eqgrid");
   eq.forEach(function(it){
     var b=el("div","eqcard");
     /* Cada caja es un boton: se abre con Tab y con Enter o Espacio. */
     b.tabIndex=0; b.setAttribute("role","button");
     b.setAttribute("aria-label","Ver detalle de "+(it.name||("objeto "+String(it.item_id))));
     b.appendChild(el("div","eqslot",String(it.slot||"objeto")));
     b.appendChild(el("div","eqnm",it.name||("Objeto "+String(it.item_id))));
     if(it.rarity) b.appendChild(el("div","eqrar",String(it.rarity)));
     b.addEventListener("click",function(){openItem(it);});
     b.addEventListener("keydown",function(ev){
       if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();openItem(it);}
     });
     grid.appendChild(b);
   });
   box.appendChild(grid);
   return box;
 }
 function openItem(it){
   var box=$("modalbody"); if(!box) return;
   clear(box);
   box.appendChild(el("h3",null,it.name||("Objeto "+String(it.item_id))));
   var kv=el("div","kv");
   [["Slot",it.slot],["ID de objeto",it.item_id],["Categoria",it.category],
    ["Rareza",it.rarity],["En catalogo",it.catalog_known?"si":"no"]].forEach(function(p){
     var r=el("div","payline");
     r.appendChild(el("span",null,p[0]));
     r.appendChild(el("b",null,p[1]==null?"no disponible":String(p[1])));
     kv.appendChild(r);
   });
   box.appendChild(kv);
   var close=el("button","abtn ghost","Cerrar"); close.type="button";
   close.style.marginTop="15px";
   close.addEventListener("click",function(){closeOv("ov-item");});
   box.appendChild(close);
   openOv("ov-item");
   close.focus();   /* el foco entra en el dialogo: el teclado no se pierde */
 }
 function renderResponse(resp){
   clear(result);
   if(resp.error_code&&!resp.found&&resp.detail&&
      (resp.error_code==="uid_invalido"||resp.error_code==="solicitud_invalida")){
     setMsg(resp.detail,"bad"); return;
   }
   if(!REAL){
     var w=el("div","banner warn");
     w.appendChild(el("strong",null,"Datos de demostracion. "));
     w.appendChild(document.createTextNode("La fuente activa devuelve datos de "+
       "ejemplo, no el perfil real de este UID."));
     result.appendChild(w);
   }else if(!READY){
     var nw=el("div","banner warn");
     nw.appendChild(el("strong",null,"Fuente sin conectar. "));
     nw.appendChild(document.createTextNode("La fuente real esta seleccionada pero "+
       "no tiene credenciales: no se puede leer ningun perfil. No se muestran "+
       "datos de ejemplo."));
     result.appendChild(nw);
   }
   if(resp.region_status==="ambigua"){
     var rb=el("div","banner warn");
     rb.appendChild(el("strong",null,"Region ambigua. "));
     rb.appendChild(document.createTextNode(
       (resp.region_note||"El cluster agrupa varias regiones.")+
       ((resp.candidate_regions&&resp.candidate_regions.length)?
        (" Posibles: "+resp.candidate_regions.join(", ")+"."):"")));
     result.appendChild(rb);
   }
   /* La region pedida y la que reporta el servicio no coinciden: se muestran
      ambas, nunca se elige una en silencio. */
   if(resp.region_mismatch){
     var mm=el("div","banner warn");
     mm.appendChild(el("strong",null,"Region no coincidente. "));
     mm.appendChild(document.createTextNode(
       "Solicitaste "+(resp.requested_region||"sin region")+" y el servicio "+
       "respondio "+(resp.region||"sin region")+". Se muestran ambos datos."));
     result.appendChild(mm);
   }
   /* El backend separa "no hay fuente conectada" de "el UID no existe". La
      consola tiene que hacer lo mismo: decir "no encontrado" cuando no hay
      fuente afirma que el jugador no existe, y eso no lo puede probar nadie. */
   if(resp.error_code==="fuente_no_configurada"){
     var f=el("div","appcard");
     f.appendChild(el("h2",null,"Fuente sin conectar"));
     f.appendChild(el("p","lead",resp.detail||
       "No hay ninguna fuente de perfil autorizada conectada, asi que no se "+
       "puede leer este UID. No se inventa un perfil."));
     f.appendChild(provenance(resp));
     result.appendChild(f); return;
   }
   /* La fuente respondio pero sin perfil utilizable: "datos insuficientes", que
      no es un error ni tampoco una ficha inventada. */
   if(resp.found&&resp.data_status==="no_disponible"){
     var u=el("div","appcard");
     u.appendChild(el("h2",null,"Datos insuficientes"));
     u.appendChild(el("p","lead",resp.detail||
       "La fuente respondio pero no devolvio un perfil para este UID."));
     u.appendChild(provenance(resp));
     result.appendChild(u); return;
   }
   if(!resp.found){
     var e=el("div","appcard");
     e.appendChild(el("h2",null,"Perfil no encontrado"));
     e.appendChild(el("p","lead",resp.detail||"No hay datos para este UID."));
     result.appendChild(e); return;
   }
   var p=profileCard(resp);
   result.appendChild(p);
   result.appendChild(tiles(resp));
   result.appendChild(inventory(resp));
   result.appendChild(gallery(resp));
   var pv=el("div","appcard");
   pv.appendChild(el("h2",null,"Procedencia"));
   pv.appendChild(provenance(resp));
   result.appendChild(pv);
 }
 function busy(on){
   var l=$("load"); if(l) l.style.display=on?"block":"none";
 }

 /* ---------------- consulta real ---------------- */
 var lastQuery=null;
 function fetchProfile(uid,region){
   lastQuery={uid:uid,region:region||""};
   clearMsg(); busy(true);
   var payload={uid:uid}; if(region) payload.region=region;
   fetch("/api/public/scan",{method:"POST",
     headers:{"Content-Type":"application/json","Accept":"application/json"},
     body:JSON.stringify(payload)})
   .then(function(r){return r.json().then(function(j){return {ok:r.ok,json:j};})
     .catch(function(){return {ok:r.ok,json:{}};});})
   .then(function(res){
     busy(false);
     if(!res.ok){
       var d=res.json&&res.json.detail;
       setMsgRetry(typeof d==="string"?d:"El servicio no esta disponible ahora mismo.","bad");
       return;
     }
     bump("q");
     renderResponse(res.json||{});
     go("perfiles");
   }).catch(function(){
     busy(false);
     setMsgRetry("No se pudo conectar con el servicio. Comprueba tu conexion e "+
       "intentalo de nuevo.","bad");
   });
 }

 /* ---------------- cableado ---------------- */
 var form=$("uidform");
 if(form) form.addEventListener("submit",function(ev){
   ev.preventDefault();
   var uid=($("uid")&&$("uid").value||"").trim();
   if(!/^[0-9]{5,20}$/.test(uid)){
     setMsg("Introduce un UID numerico valido (solo digitos).","bad"); return;
   }
   fetchProfile(uid,"");
 });
 var bl=$("btn-likes");
 if(bl) bl.addEventListener("click",function(){ejecutarConsultaConAnuncio();});
 Array.prototype.forEach.call(
   document.querySelectorAll("[data-plan]"),
   function(b){
     if(b.id==="pay-go") return;
     b.addEventListener("click",function(){
       openPay(b.getAttribute("data-plan"),b.getAttribute("data-name")||"Plan",
               b.getAttribute("data-price")||"0");
     });
   }
 );
 Array.prototype.forEach.call(
   document.querySelectorAll("#tabbar button"),
   function(b){b.addEventListener("click",function(){go(b.getAttribute("data-go"));});}
 );

 /* Copiar el enlace de referido desde la tarjeta de identidad. El enlace se
    compone con location.origin para no fijar el dominio en el HTML. */
 var refCopy=$("pf-ref-copy");
 if(refCopy) refCopy.addEventListener("click",function(){
   var c=$("pf-ref-code"); var n=$("pf-ref-note");
   if(!c) return;
   var link=location.origin+"/cuenta?ref="+c.textContent;
   if(navigator.clipboard&&navigator.clipboard.writeText){
     navigator.clipboard.writeText(link).then(function(){
       if(n) n.textContent="Enlace copiado.";},
       function(){if(n) n.textContent=link;});
   }else if(n){n.textContent=link;}
 });

 /* Los accesos rapidos del inicio son anclas (#enviar, #perfiles, #planes). Sin
    un destino con ese id, el toque no abre nada: se mapean a su pantalla aqui.
    Se lee el fragmento de la URL para no recargar la pagina. */
 var HASH_SCREEN={inicio:"inicio",comunidad:"comunidad",perfiles:"perfiles",
                  likes:"likes",historial:"historial",planes:"planes",
                  enviar:"likes"};
 function applyHash(){
   var h=(location.hash||"").replace("#","");
   var s=HASH_SCREEN[h];
   if(s) go(s);
 }
 if(location.hash) applyHash();
 window.addEventListener("hashchange",applyHash);
})();
"""


# --------------------------------------------------------------------------- #
# Montaje
# --------------------------------------------------------------------------- #
def app_shell(
    *,
    nonce: str,
    source_key: str,
    is_real_source: bool,
    provider_available: bool,
    allowed_regions: list[str],
    message: str = "",
    message_kind: str = "",
    last_token: str = "",
    last_uid: str = "",
    last_region: str = "",
    last_status: str = "",
    last_likes_added: int | None = None,
    payment_mode: str = "off",
    source_ready: bool = True,
    credits: int | None = None,
    signed_in: bool = False,
    user: dict | None = None,
    feed_posts: list[dict] | None = None,
    official_posts: list[dict] | None = None,
    weekly: dict | None = None,
    hall: dict | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
    csrf: str = "",
    referral: dict | None = None,
    social: dict | None = None,
    recent: list[dict] | None = None,
    missions_data: dict | None = None,
) -> str:
    """Devuelve el documento completo de la consola movil (``/galaxy``).

    ``source_ready`` separates "the active source is a real one" from "that
    source can answer right now". A real source with no credentials is still
    ``data-real="1"`` — it is not sample data — but it is not live either, so the
    indicator must not claim it is.
    """
    mode = "real" if is_real_source else "sample"
    notice = (
        f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    )
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0, '
        'maximum-scale=1.0, user-scalable=no, viewport-fit=cover">'
        '<meta name="color-scheme" content="dark">'
        '<meta name="theme-color" content="#0a0b0e">'
        f'<link rel="icon" href="{chrome.FAVICON}">'
        '<meta name="description" content="Consulta publica de perfil de Free Fire '
        'por UID: nombre, nivel, rango BR y CS, region y equipamiento. Sin registro '
        'y sin contrasena.">'
        '<meta property="og:title" content="GRIID.online — Consola UID">'
        '<meta property="og:description" content="Consulta publica de perfil de Free '
        'Fire por UID: nombre, nivel, rango BR y CS, region y equipamiento.">'
        '<meta property="og:type" content="website">'
        + chrome.build_meta()
        + "<title>GRIID.online — Consola UID</title>"
        # Una sola hoja para todo el sitio: la premium (armazon, paleta,
        # componentes) y encima la de la consola, ya con ambito. Una unica
        # etiqueta <style>, como exige la CSP y como el resto de superficies.
        f"<style>{chrome.PREMIUM_STYLE}{CONSOLE_CSS}</style></head>"
        f'<body data-shell="app" data-source="{esc(mode)}" '
        f'data-real="{"1" if is_real_source else "0"}" '
        f'data-source-key="{esc(source_key)}" '
        f'data-source-ready="{"1" if source_ready else "0"}">'
        + _appbar(
            source_key=source_key,
            is_real_source=is_real_source,
            source_ready=source_ready,
            credits=credits,
            user=user,
            unread=unread,
        )
        + '<main id="app">'
        # La cinta solo tiene sentido para quien aun no tiene cuenta: a un
        # usuario con sesion invitarlo a registrarse seria un mensaje falso.
        + ("" if signed_in else _regbar())
        + _screen_inicio(
            allowed_regions=allowed_regions,
            is_real_source=is_real_source,
            provider_available=provider_available,
            source_ready=source_ready,
            signed_in=signed_in,
            official_posts=official_posts,
            weekly=weekly,
            hall=hall,
        )
        + _screen_feed(posts=feed_posts, signed_in=signed_in)
        + _screen_perfiles(
            user=user,
            credits=credits,
            referral=referral,
            social=social,
            recent=recent,
            missions_data=missions_data,
            csrf=csrf,
        )
        + _screen_likes(
            allowed_regions=allowed_regions,
            provider_available=provider_available,
            signed_in=signed_in,
        )
        + _screen_historial(
            last_token=last_token,
            last_uid=last_uid,
            last_region=last_region,
            last_status=last_status,
            last_likes_added=last_likes_added,
        )
        + _screen_planes()
        + "</main>"
        + _tabbar()
        + notice
        + slot_html("footer")
        + chrome.footer(tabdock_bar=False)
        + _modals(payment_mode=payment_mode, nonce=nonce)
        + _notif_panel(notifications=notifications, csrf=csrf)
        + '<div class="ov" id="ov-item" role="dialog" aria-modal="true" '
        'aria-label="Detalle del objeto"><div class="card" id="modalbody"></div></div>'
        + f'<script nonce="{esc(nonce)}">'
        + _SCRIPT.replace("__AD_SECS__", str(_ad_watch_seconds()))
        + "</script></body></html>"
    )


__all__ = ["app_shell"]
