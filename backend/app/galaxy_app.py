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

from pathlib import Path

from . import chrome
from .ads import ad_unit_html, ads_ready
from .banners import official_banner, slot_html, social_bar_html
from .config import settings
from .dispatch_state import (
    ACTIVE_SYSTEM,
    CONNECTED,
    CONNECTED_LINE,
    CONTROLLED_LINE,
    dispatch_notice,
    dispatch_state,
    is_simulating,
)
from .feed_page import _AVAILABLE_NOTICE, _UNAVAILABLE_NOTICE
from .galaxy_theme import CONSOLE_CSS
from .html import esc
from .plans import PLANS
from .profile_page import DEFAULT_AVATAR, avatar_svg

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
    "mute": "M11 5 6.5 9H3v6h3.5L11 19V5ZM16 9l5 6M21 9l-5 6",
    "sound": "M11 5 6.5 9H3v6h3.5L11 19V5ZM15.5 9.2a4 4 0 0 1 0 5.6M18 7a7.5 7.5 0 0 1 0 10",
    "discord": "M8 5c-2 0-4 3-4 7 0 3 1 5 3 5l1-2c-1 0-2-1-2-3 0-3 1-5 2-5s1 1 1 2h2c0-1 0-2 1-2s2 2 2 5c0 2-1 3-2 3l1 2c2 0 3-2 3-5 0-4-2-7-4-7-1 0-2 1-2 2h-2c0-1-1-2-2-2Z",
}


def _verified_seal(*, size: int = 20, label: str = "Cuenta oficial verificada") -> str:
    """Insignia de cuenta verificada, la misma pieza que en el muro.

    Se delega en :func:`app.feed_page.verified_badge` para que la consola y el
    feed no puedan divergir: antes habia dos dibujos distintos del mismo sello y
    se veian diferentes en la misma pantalla. El tamano por defecto sube a 20 px
    para que la marca blanca se lea en las filas de la consola.
    """
    from .feed_page import verified_badge

    return verified_badge(size=size, label=label)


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
    settings_html: str = "",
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
        live = '<span class="live on"><span class="dot"></span>Conectado</span>'
    elif is_real_source:
        live = '<span class="live warn"><span class="dot"></span>Sin conectar</span>'
    elif is_simulating():
        # Fuente de ejemplo y sistema activo: el proceso funciona de verdad, asi
        # que "Sin proveedor" a secas se quedaba corto. Se dice lo que hay.
        live = '<span class="live sim"><span class="dot"></span>Sistema activo</span>'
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
        active="inicio",
        credits=credits,
        live=live,
        right=right,
        menu=False,
        user=user,
        settings_html=settings_html,
    )


def _settings_button() -> str:
    """La tuerca del armazon, como boton que abre el cajon de Ajustes.

    En la consola no es un enlace a ``/cuenta/ajustes``: abre el panel en la
    propia pantalla, para que la informacion de la casa y las preferencias se
    consulten sin perder de vista la consola. El resto de superficies mantiene
    el enlace de siempre.
    """
    return (
        '<button class="mset" type="button" id="btn-settings" '
        'aria-label="Ajustes" title="Ajustes" aria-haspopup="dialog" '
        'aria-expanded="false">' + _svg("gear") + "</button>"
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
    gate_v, gate_cls, _ = dispatch_state(provider_available=provider_available)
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
        + _gx_tile("#enviar", "Registrar solicitud", "Apoya a tu equipo", "heart")
        + _gx_tile(
            "/vendedores", "Revende con la API", "Bots y tiendas, tu margen", "bag"
        )
        + _gx_tile("/planes", "Planes VIP", "Starter, Pro y Elite", "crown")
        + "</div></section>"
    )



def _about_items() -> str:
    """Los cuatro textos informativos, en un solo sitio.

    Los comparten la portada (``_about``) y el acordeon del panel de Ajustes:
    escribir el texto dos veces garantizaba que un dia dijeran cosas distintas.
    """
    return "".join(
        f"<article><h3>{_svg(icon)} {title}</h3><p>{text}</p></article>"
        for icon, title, text in _ABOUT_POINTS
    )


#: Icono, titulo y cuerpo de los cuatro puntos informativos de la casa.
_ABOUT_POINTS: list[tuple[str, str, str]] = [
    (
        "crosshair",
        "Que hacemos",
        "Consultamos el perfil publico de un UID y te devolvemos lo que la fuente "
        "responde de verdad: region, estadisticas y rangos de Battle Royale y Duelo "
        "de Escuadras. Registramos tu solicitud de likes y te damos un token privado "
        "para seguirla o retirarla cuando quieras.",
    ),
    (
        "crown",
        "Que servicios tenemos",
        "Consulta de perfiles, apoyo de likes con espera de 24 h por UID, planes VIP "
        "(Starter, Pro y Elite) con cuota diaria, y una API B2B para quien quiera "
        "revender desde su bot o su tienda. Todo bajo la misma cuenta y el mismo panel.",
    ),
    (
        "shield",
        "Que no hacemos",
        "No pedimos tu contrasena ni codigos de Free Fire, y no mostramos una entrega "
        "como confirmada sin un contador antes y despues. Mientras no haya un proveedor "
        "autorizado, el envio real esta desactivado y se dice en cada pantalla.",
    ),
    (
        "spark",
        "Como funciona",
        "Escribes tu UID y tu region, aceptas el consentimiento y recibes un token. Con "
        "el consultas el estado en cualquier momento. Si cambias de idea, retiras el "
        "consentimiento y tus datos se borran de todas las tablas donde aparezcan.",
    ),
]


def _settings_drawer(*, user: dict | None = None) -> str:
    """Panel de Ajustes: cajon de cristal con dos pestanas.

    La tuerca de la barra superior abre este cajon en vez de saltar a
    ``/cuenta/ajustes``: asi el visitante consulta la informacion de la casa o
    cambia sus preferencias sin salir de la consola. La primera pestana mueve
    aqui los cuatro textos que antes ocupaban la portada, en un acordeon que solo
    se lee si interesa; la segunda reune las preferencias reales (sonido del
    bucle, avisos) y el estado de la cuenta, que sale de la sesion de verdad.
    """
    details = "".join(
        f'<details class="dacc"><summary>{_svg(icon)}<span>{title}</span>'
        f'<svg class="dchev" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M6 9l6 6 6-6"/></svg></summary>'
        f"<p>{text}</p></details>"
        for icon, title, text in _ABOUT_POINTS
    )
    if user:
        name = esc(
            " ".join(
                str(
                    user.get("display_name")
                    or user.get("first_name")
                    or str(user.get("email") or "").split("@")[0]
                    or "Tu cuenta"
                ).split()
            )
        )
        account = (
            '<div class="drow"><span class="dk">Sesion</span>'
            f'<span class="dv">{name}</span></div>'
            '<a class="abtn" href="/cuenta/perfil">Editar mi perfil</a>'
            '<a class="abtn ghost" href="/cuenta/ajustes">Ajustes de cuenta</a>'
        )
    else:
        account = (
            '<div class="drow"><span class="dk">Sesion</span>'
            '<span class="dv">Sin entrar</span></div>'
            '<p class="dnote">Entra para guardar tus preferencias en tu cuenta y '
            "gestionar tus envios.</p>"
            '<a class="abtn" href="/cuenta/entrar">Entrar</a>'
            # La pantalla completa de Ajustes sigue existiendo y se enlaza
            # tambien sin sesion: hay opciones (privacidad, sesiones) que no
            # dependen de tener cuenta y que el cajon no duplica.
            '<a class="abtn ghost" href="/cuenta/ajustes">Ajustes de cuenta</a>'
        )
    return (
        '<div class="drawer" id="drawer-settings" role="dialog" aria-modal="true" '
        'aria-label="Ajustes" hidden>'
        '<div class="dscrim" data-close-settings></div>'
        '<aside class="dpanel">'
        '<div class="dhead"><span class="dtitle">Ajustes</span>'
        '<button class="dclose" type="button" data-close-settings '
        'aria-label="Cerrar ajustes">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>'
        "</button></div>"
        '<div class="dseg" role="tablist" aria-label="Secciones de ajustes">'
        '<button class="on" role="tab" type="button" data-dtab="info" '
        'aria-selected="true">Sobre GRIID</button>'
        '<button role="tab" type="button" data-dtab="prefs" '
        'aria-selected="false">Preferencias</button>'
        "</div>"
        '<div class="dbody">'
        '<section class="dpane" data-dpane="info">'
        '<p class="dintro">GRIID.online es la comunidad de <b>@kevinff.98</b> '
        "ordenada en una sola web. Despliega cada punto para leerlo.</p>"
        + details
        + "</section>"
        '<section class="dpane" data-dpane="prefs" hidden>'
        + (
            '<div class="drow"><span class="dk">Sonido del inicio</span>'
            '<button class="dswitch" id="pref-sound" type="button" '
            'aria-label="Sonido del inicio" aria-pressed="false"><span></span></button></div>'
            '<p class="dnote">El video de portada arranca silenciado; este interruptor '
            "controla su sonido.</p>"
            if _hero_loop_deployed()
            else ""
        )
        + '<div class="drow"><span class="dk">Avisos en pantalla</span>'
        '<button class="dswitch" id="pref-notify" type="button" '
        'aria-label="Avisos en pantalla" aria-pressed="false"><span></span></button></div>'
        '<p class="dnote">Preferencia de este navegador: si la desactivas, la '
        "campana deja de avisar.</p>"
        + account
        + "</section>"
        "</div></aside></div>"
    )


def _like_boost() -> str:
    """Limite del Like Boost: declarado y no operativo, sin boton de envio."""
    return (
        '<div class="appcard"><h2>Like Boost</h2>'
        '<p class="lead">'
        '<span class="badge warn">No operativo</span> '
        "El env\u00edo real est\u00e1 apagado. Para activarlo hace falta un proveedor "
        "autorizado, con documentaci\u00f3n p\u00fablica, autorizaci\u00f3n registrada, "
        "regiones y l\u00edmites confirmados y una forma de verificar el contador "
        "antes/despu\u00e9s.</p></div>"
    )


def _weekly_pass_widget(summary: dict | None) -> str:
    """Tarjeta del ranking semanal del Pase Epico (M106).

    Dice el estado real de la semana: cuantos clips compiten, cuantos likes
    legitimos suman y quien va primero. Sin votos, lo declara en vez de mostrar
    un ganador inventado. Si el backend no entrego resumen, la tarjeta explica la
    regla sin cifras: nunca pinta un cero que parezca un dato medido.

    El lider se destaca con su avatar dentro de un marco geometrico animado y
    una corona flotante; el marco es la misma pieza que lleva su perfil, asi que
    lo que se ve aqui es lo que esa persona luce de verdad.
    """
    if not summary:
        return (
            '<section class="wkpass" id="weekly-pass" aria-label="Pase Epico semanal">'
            '<div class="wkpass-hud">'
            '<span class="wkpass-kicker">Temporada competitiva</span>'
            "<h2>Pase Epico semanal</h2>"
            "</div>"
            '<p class="wkpass-lead">El clip con mas Me gusta de la semana gana un '
            "pase que quita el tope diario de envios. El cierre es el domingo a "
            "medianoche.</p>"
            '<a class="wkpass-cta" href="#comunidad">Ver los clips</a>'
            "</section>"
        )
    clips = int(summary.get("clips") or 0)
    likes = int(summary.get("likes") or 0)
    leader = summary.get("leader") or None
    ends = summary.get("ends_at")

    # Ficha del lider: avatar en marco animado con corona flotante. Sin lider
    # votado, el trono queda vacio y lo declara, en vez de coronar a alguien.
    if leader:
        avatar_key = str(leader.get("avatar") or "") or DEFAULT_AVATAR
        name = str(leader.get("name") or "Jugador")
        throne = (
            '<div class="wkpass-throne">'
            '<span class="wkpass-crown" aria-hidden="true">'
            + chrome.icon("crown")
            + "</span>"
            f'<span class="wkpass-av" data-frame="granmaestro">{avatar_svg(avatar_key, size=72)}</span>'
            f'<p class="wkpass-name">{esc(name)}</p>'
            f'<p class="wkpass-likes"><b>{int(leader.get("likes") or 0)}</b> Me gusta</p>'
            "</div>"
        )
        headline = "Va primero en la semana"
    else:
        throne = (
            '<div class="wkpass-throne empty">'
            '<span class="wkpass-crown off" aria-hidden="true">'
            + chrome.icon("crown")
            + "</span>"
            '<span class="wkpass-av off" aria-hidden="true">'
            + chrome.icon("star")
            + "</span>"
            '<p class="wkpass-name">Trono vacante</p>'
            '<p class="wkpass-likes">Nadie ha votado todavia</p>'
            "</div>"
        )
        headline = "El primer Me gusta corona a alguien"

    when = ""
    if ends is not None:
        when = (
            '<p class="wkpass-when">Cierra el '
            f'<b>{esc(ends.strftime("%d/%m/%Y"))}</b> a medianoche (UTC).</p>'
        )
    return (
        '<section class="wkpass" id="weekly-pass" aria-label="Pase Epico semanal">'
        '<div class="wkpass-hud">'
        '<span class="wkpass-kicker">Temporada competitiva</span>'
        "<h2>Pase Epico semanal</h2>"
        f'<p class="wkpass-headline">{esc(headline)}</p>'
        "</div>"
        + throne
        + '<div class="wkpass-metrics">'
        '<div class="wkpass-metric"><span class="k">Clips en juego</span>'
        f'<span class="v gold">{clips}</span></div>'
        '<div class="wkpass-metric"><span class="k">Me gusta legitimos</span>'
        f'<span class="v">{likes}</span></div>'
        "</div>"
        + when
        + '<a class="wkpass-cta" href="#comunidad">Ver los clips</a>'
        "</section>"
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
            '<article class="offpost">'
            '<span class="opav" aria-hidden="true">' + _svg("spark") + "</span>"
            '<div class="opbd">'
            '<div class="ophead">'
            + esc((p.get("author") or {}).get("display_name") or "GRIID")
            + _verified_seal()
            + "</div>"
            f'<p class="opbody">{esc((p.get("body") or "")[:140])}</p>'
            "</div></article>"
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
    notice_block = _status_pill(provider_available)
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
            + hof.hall_of_fame_video_modal()
            + hof.frames_guide()
        )
    return (
        '<section class="screen active" id="scr-inicio" aria-label="Inicio">'
        # La portada es de borde a borde: vive fuera de la columna de contenido
        # (``.wrap-app``, 480 px). Dentro de la columna quedaba como una caja
        # recortada con margenes a los lados; aqui el video ocupa todo el ancho y
        # el degradado inferior lo funde con el fondo de la app.
        + _hero()
        + '<div class="wrap-app">'
        + notice_block
        # El Salon de la Fama va pegado a la cabecera: es el escaparate de la
        # casa y lo primero que debe ver quien entra, antes que cualquier caja
        # de servicio. Los bloques informativos ya no viven aqui: se leen desde
        # el panel de Ajustes.
        + hall_block
        + _saldo()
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
        '<form id="uidform" class="field-app" autocomplete="off" novalidate>'
        '<label class="sr" for="uid">UID del jugador</label>'
        '<input id="uid" name="uid" type="text" inputmode="numeric" pattern="[0-9]*" '
        'maxlength="20" placeholder="ID del jugador" aria-label="UID del jugador">'
        '<button class="abtn" id="go" type="submit">Ver</button>'
        "</form>"
        f'<p class="lead">{esc(note)}</p>'
        # El seguimiento por token vive en ``/portal/consulta``. El enlace se
        # quedo sin sitio al retirar los bloques informativos de la portada, asi
        # que vuelve aqui: es la accion natural despues de pedir un UID.
        '<a class="abtn ghost wide" href="/portal/consulta">'
        "Consultar mi solicitud con el token</a>"
        "</div>"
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


def _hero_loop_deployed() -> bool:
    """El bucle de video de la portada solo existe si la pieza esta desplegada.

    Sin el fichero la portada pinta el render fijo, que no tiene sonido: el
    interruptor del cajon de Ajustes no tendria a que mandar. Se comprueba en un
    unico sitio para que la portada y el cajon no puedan discrepar.
    """
    return (
        Path(__file__).resolve().parent / "static" / "design" / "hero-loop.mp4"
    ).is_file()


def _hero_poster_asset() -> str:
    """Ruta del poster del bucle, con marca de build, o el cartel de siempre.

    El poster se genera del primer fotograma del propio video (ver
    ``scripts/build-hero-loop.py``), asi que comparte encuadre y tono con el
    bucle. Si esa pieza no estuviera desplegada se cae al cartel fijo: la
    portada nunca queda en blanco.
    """
    loop_poster = (
        Path(__file__).resolve().parent / "static" / "design" / "hero-loop-poster.webp"
    )
    if loop_poster.is_file():
        return f"{chrome.DESIGN_ASSETS}/hero-loop-poster.webp?v={esc(settings.revision)}"
    return _asset("hero-banner-main")


def _hero() -> str:
    """Portada: bucle cinemático a sangre, copy encima y la cinta BOOYAH.

    El fondo es un ``<video>`` mudo en bucle con su propio poster: si la pieza
    todavia no esta desplegada —o el navegador no la pinta— el visitante ve un
    cartel del mismo encuadre, asi que la portada nunca queda en blanco ni da un
    salto de brillo al arrancar el video. El video no lleva ``controls`` (taparia
    el copy): el sonido se gobierna con el boton dorado, que arranca silenciado
    como exige el autoplay de los navegadores.
    """
    poster = _hero_poster_asset()
    # El bucle es un fichero de video, no un render: ``_asset`` fija ``.webp``,
    # asi que aqui se compone la ruta con la misma marca de build a mano. Solo se
    # emite el ``<video>`` si la pieza esta desplegada; si no, la portada usa el
    # render fijo de siempre. Asi no se pide un 404 en cada carga ni se depende de
    # que el fichero llegue: la portada nunca queda en blanco.
    if _hero_loop_deployed():
        media = (
            '<video class="herovid" autoplay muted loop playsinline '
            'preload="metadata" aria-hidden="true" tabindex="-1" '
            f'poster="{poster}">'
            f'<source src="{chrome.DESIGN_ASSETS}/hero-loop.mp4'
            f'?v={esc(settings.revision)}" type="video/mp4">'
            "</video>"
            '<button class="soundbtn" id="hero-sound" type="button" '
            'aria-pressed="false" aria-label="Activar sonido" '
            'title="Activar sonido">'
            + _svg("mute")
            + "</button>"
        )
    else:
        media = f'<img src="{poster}" alt="Jugador de Free Fire en accion">'
    return (
        '<article class="hero">'
        + media
        + '<span class="veil"></span>'
        + '<div class="hero-inner">'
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
        "</div></div></article>"
    )


def _status_pill(provider_available: bool) -> str:
    """Barra de estado de la portada: una pildora, no un parrafo suelto.

    Dice el estado honesto en una pieza compacta de consola: rotulo, punto de
    estado y vidrio. El rotulo es comercial (``CONECTADO`` / ``SISTEMA ACTIVO``);
    la linea de apoyo conserva el hecho medido, que es informacion del usuario,
    no relleno.

    Con ``dry_run`` encendido la pildora ya no dice "no disponible": el sistema
    *si* procesa (registro, cooldown, cuota), solo que sin enviar un like real.
    Anunciar "Servicio no disponible" ahi era pesimismo, y tambien una forma de
    desinformar. El estado activo se declara como tal, nunca como envio real.
    """
    title, text = dispatch_notice(provider_available=provider_available)
    if provider_available:
        cls, dot = "ok", "on"
    elif is_simulating():
        cls, dot = "sim", "on"
    else:
        cls, dot = "warn", "off"
    return (
        f'<div class="statpill {cls}" role="status">'
        f'<span class="spdot {dot}" aria-hidden="true"></span>'
        f'<p class="sptx"><b>{esc(title)}</b>'
        f'<span class="spbody">{esc(text)}</span></p></div>'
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


def _token_svg() -> str:
    """La moneda holografica 3D de GRIID: ficha cibernetica de alta gama.

    No es un circulo plano: se compone en capas para dar relieve metalico y
    cristalino sin una sola imagen externa (la CSP sigue en ``default-src
    'none'``). De fuera adentro:

    * **Canto** (``tk-rim``): aro metalico con degradado de luz a sombra.
    * **Bisel** (``tk-edge``): segundo aro que simula el canto del cristal.
    * **Faceta** (``tk-holo``): hexagono interior con velo holografico
      (oro a purpura), el sello del sistema.
    * **Nucleo** (``tk-core``): disco de oro neon con el brillo concentrado.
    * **Marca**: la estrella de GRIID grabada, con un punto de mira central.
    * **Lustre** (``tk-gloss``): reflejo superior que lee como vidrio pulido.

    Todos los ids van prefijados ``tk-`` y la moneda se pinta una sola vez por
    consola, asi que no colisionan con los de ningun otro SVG de la pagina.
    """
    # Vertices del hexagono interior (radio 22 sobre un lienzo de 64).
    hexagon = "M54 32 L43 12.95 L21 12.95 L10 32 L21 51.05 L43 51.05 Z"
    # Ticks de circuito en los seis vertices: el detalle que lo lee como ficha.
    ticks = "".join(
        f'<rect x="{x}" y="{y}" width="4.4" height="1.7" rx=".85" '
        'fill="#7A5208" opacity=".5" '
        f'transform="rotate({rot} {x} {y})"/>'
        for x, y, rot in (
            (49.6, 31.2, 0),
            (40.4, 13.4, 60),
            (19.2, 13.4, -60),
            (10.0, 31.2, 0),
            (19.2, 49.0, 60),
            (40.4, 49.0, -60),
        )
    )
    return (
        '<span class="coin tk" aria-hidden="true">'
        '<svg viewBox="0 0 64 64">'
        "<defs>"
        '<linearGradient id="tk-rim" x1=".1" y1="0" x2=".9" y2="1">'
        '<stop offset="0" stop-color="#FFFBE9"/><stop offset=".4" stop-color="#E6C169"/>'
        '<stop offset=".72" stop-color="#A8791C"/><stop offset="1" stop-color="#6E4C0A"/>'
        "</linearGradient>"
        '<linearGradient id="tk-edge" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#FFF6D8" stop-opacity=".9"/>'
        '<stop offset=".5" stop-color="#C79A3A" stop-opacity=".35"/>'
        '<stop offset="1" stop-color="#3A2A06" stop-opacity=".85"/>'
        "</linearGradient>"
        '<linearGradient id="tk-holo" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#FFE7A8"/><stop offset=".38" stop-color="#C6A6FF"/>'
        '<stop offset=".68" stop-color="#8A6113"/><stop offset="1" stop-color="#FFD979"/>'
        "</linearGradient>"
        '<radialGradient id="tk-core" cx=".36" cy=".3" r=".8">'
        '<stop offset="0" stop-color="#FFFDF2"/><stop offset=".3" stop-color="#FFDD84"/>'
        '<stop offset=".7" stop-color="#DCA51F"/><stop offset="1" stop-color="#8A6113"/>'
        "</radialGradient>"
        '<radialGradient id="tk-gloss" cx=".5" cy=".34" r=".52">'
        '<stop offset="0" stop-color="#fff" stop-opacity=".9"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        "</defs>"
        # Sombra de contacto: ancla la ficha al plano y refuerza la levitacion.
        '<ellipse cx="32" cy="58.5" rx="18" ry="3.8" fill="#000" opacity=".42"/>'
        '<circle cx="32" cy="31" r="27" fill="url(#tk-rim)"/>'
        '<circle cx="32" cy="31" r="23.6" fill="none" stroke="url(#tk-edge)" '
        'stroke-width="1.6"/>'
        f'<path d="{hexagon}" fill="url(#tk-holo)" opacity=".55"/>'
        f"{ticks}"
        '<circle cx="32" cy="31" r="18.4" fill="url(#tk-core)"/>'
        # La estrella de GRIID grabada, con un punto de mira en el centro.
        '<path d="M32 18.6 35.2 26.5l8.4.5-6.5 5.3 2.1 8.1-7.2-4.3-7.2 4.3'
        ' 2.1-8.1-6.5-5.3 8.4-.5Z" fill="#6E4C0A" opacity=".62"/>'
        '<circle cx="32" cy="31" r="2.6" fill="#FFFBE9" opacity=".92"/>'
        '<circle cx="32" cy="31" r="18.4" fill="url(#tk-gloss)"/>'
        "</svg>"
        '<span class="tk-sheen" aria-hidden="true"></span>'
        "</span>"
    )


def _saldo() -> str:
    """Capsula de saldo HUD, estilo pase fintech. Cero real: no se inventa importe.

    El emblema es la moneda holografica 3D (ver :func:`_token_svg`). La cifra va
    en tipografia condensada grande con resplandor dorado suave. El boton es un
    enlace real a ``/cuenta``. Todo el acabado (cristal, destello, levitacion) es
    CSS puro: sin imagen externa ni script.
    """
    return (
        '<section class="saldo" aria-labelledby="saldo-title">'
        '<div class="l">'
        + _token_svg()
        + '<div class="tx">'
        '<p class="k" id="saldo-title">Balance disponible</p>'
        '<p class="v"><span>$</span> 0.00</p>'
        "</div></div>"
        '<a class="getcoins" id="btn-recharge" href="/cuenta">'
        '<span class="ci" aria-hidden="true">' + _svg("crown") + "</span>"
        "<span>Conseguir monedas</span></a>"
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



def _feed_row(p: dict) -> str:
    """Una fila del muro: avatar, autor (con sello si es oficial) y una linea."""
    return (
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
    )


def _screen_feed(*, posts: list[dict] | None = None,
                 official_posts: list[dict] | None = None,
                 signed_in: bool = False) -> str:
    """Pantalla Comunidad: el muro social con las publicaciones reales.

    Tiene pantalla propia porque es lo que se visita a diario, y asi Inicio deja
    de ser a la vez portada y muro. Muestra lo que el backend devuelve de verdad,
    con la insignia de cuenta oficial cuando el autor la tiene. Sin publicaciones
    no se rellena con contenido de ejemplo: el estado vacio lo dice con esas
    palabras.

    Dos sub-pestanas separan el contenido sin salir de la pantalla: el feed
    general de los jugadores y los comunicados oficiales del equipo. El cambio es
    instantaneo en el cliente (los dos paneles ya vienen en el HTML), asi que
    alternar no recarga la pagina ni pide nada al servidor.
    """
    general = "".join(_feed_row(p) for p in (posts or [])[:12])
    if not general:
        general = (
            '<p class="lead">El feed esta en marcha y todavia no hay nada '
            "publicado. No lo rellenamos con contenido de ejemplo: la primera "
            "publicacion sera real.</p>"
        )

    official = "".join(
        '<article class="feedrow off">'
        '<span class="fav" aria-hidden="true">' + _svg("spark") + "</span>"
        '<span class="ftx">'
        '<span class="fn">'
        + esc((p.get("author") or {}).get("display_name") or "GRIID")
        + _verified_seal()
        + "</span>"
        f'<span class="fb">{esc((p.get("body") or "")[:160])}</span>'
        "</span></article>"
        for p in (official_posts or [])[:12]
    )
    if not official:
        official = (
            '<p class="lead">El equipo publica aqui las reglas, los torneos y '
            "los avisos. Todavia no hay ningun comunicado.</p>"
        )

    cta = "/cuenta/feed" if signed_in else "/"
    cta_label = "Escribir en el feed" if signed_in else "Ver el muro completo"
    return (
        '<section class="screen" id="scr-comunidad" aria-label="Comunidad">'
        '<div class="wrap-app">'
        '<div class="appcard" id="feed-home">'
        '<h2>Comunidad</h2>'
        '<p class="lead">Lo ultimo que comparten los jugadores de GRIID.</p>'
        '<div class="subtabs" role="tablist" aria-label="Secciones de comunidad">'
        '<button class="on" role="tab" type="button" data-ctab="general" '
        'aria-selected="true">Feed general</button>'
        '<button role="tab" type="button" data-ctab="oficial" '
        'aria-selected="false">Comunicados oficiales</button>'
        "</div>"
        f'<div class="cpanel" data-cpane="general">{general}</div>'
        f'<div class="cpanel" data-cpane="oficial" hidden>{official}</div>'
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
            # "Mis likes" abre la pestana interna de historial: un enlace real a
            # /historial recargaba la pagina entera y sacaba al visitante de la
            # consola, que es justo lo que la navegacion SPA evita.
            '<button class="abtn ghost" type="button" data-go="historial">'
            + _svg("chart")
            + "<span>Mis likes</span></button>"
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
        '<p class="lead">Consultando el perfil…</p>'
        # Esqueleto de la ficha que va a llegar: avatar, nombre y tres lineas.
        # Es decorativo (aria-hidden) y se oculta en cuanto hay resultado, para
        # no dejar una pantalla estatica mientras responde la consulta.
        '<div class="skel-row" aria-hidden="true">'
        '<span class="skel skel-avatar"></span>'
        '<span style="flex:1"><span class="skel skel-line w60"></span>'
        '<span class="skel skel-line w40"></span></span>'
        "</div>"
        '<span class="skel skel-line"></span>'
        '<span class="skel skel-line w60"></span>'
        "</div>"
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
            '<div class="note ok">' + esc(CONNECTED) + " \u2014 "
            + esc(CONNECTED_LINE) + "</div>"
        )
    elif is_simulating():
        gate = (
            '<div class="note warn"><strong>' + esc(ACTIVE_SYSTEM) + ".</strong> "
            + esc(CONTROLLED_LINE) + "</div>"
        )
    else:
        gate = (
            '<div class="note bad"><strong>Envio real deshabilitado.</strong> No hay '
            "ningun proveedor autorizado y el modo controlado esta apagado, asi que "
            "no se procesa ninguna entrega.</div>"
        )
    gate_badge, _, gate_line = dispatch_state(provider_available=provider_available)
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
        f'<p class="lead"><strong>{esc(gate_badge)}</strong> '
        f"\u2014 {esc(gate_line)}</p>"
        + (
            '<p class="lead">Se envian likes reales: hay un proveedor autorizado y '
            "operativo. La entrega se confirma solo con un contador antes/despues "
            "verificado; un estado de exito del proveedor no basta.</p>"
            if provider_available
            else '<p class="lead">No se envian likes reales: no hay proveedor '
            "autorizado. Sin confirmacion: no hay evidencia verificada de que se "
            "hayan entregado likes. Un estado de exito del proveedor no es prueba de "
            "entrega; solo un contador antes/despues verificado lo confirmaria.</p>"
        )
        + '<p class="honest">El modulo de despacho real esta separado por adaptador. '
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
        '<div class="planband">'
        f'<span class="pbmark">{_svg("crown")}</span>'
        '<div class="pbx">'
        '<span class="pbk">Membresias VIP</span>'
        '<h2 class="pbt">PLANES <em>GRIID.ONLINE</em></h2>'
        '<p class="pbs">Elige el plan que mejor se adapte a tu ritmo.</p>'
        "</div></div>"
        '<div class="planrow">' + "".join(cards) + "</div>"
        '<p class="honest">Los precios y limites salen de <code>app/plans.py</code>, '
        "la unica fuente de verdad. Los botones abren la confirmacion del plan: "
        "no se cobra nada mientras no haya un proveedor autorizado.</p>"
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
        pay_note = "Se abrir\u00e1 la pasarela de pago del plan elegido."
        pay_label = "Pagar con PayPal"
    elif payment_mode == "sandbox":
        pay_badge = "PayPal Sandbox"
        pay_note = (
            "Credenciales de prueba detectadas: es un ensayo y no se cobra nada. "
            "El cobro real sigue cerrado hasta que exista un proveedor autorizado."
        )
        pay_label = "Probar el cobro (ensayo)"
    else:
        pay_badge = "Cobro no habilitado"
        pay_note = (
            "Esta ventana no llama a ninguna pasarela y no cobra nada. El cobro "
            "real sigue cerrado hasta que exista un proveedor autorizado: la "
            "unica puerta es <code>checkout_enabled()</code>."
        )
        pay_label = "Confirmar el plan"
    if ads_ready():
        ad_badge = "Publicidad"
        ad_honest = (
            "El espacio superior lo llena la red de anuncios configurada. Al "
            "terminar se ejecuta la consulta del UID; el envio real sigue "
            "deshabilitado, asi que no se promete ninguna entrega."
        )
    else:
        ad_badge = "Anuncio de ejemplo"
        ad_honest = (
            "Ningun anuncio real se carga en este modo. Al terminar se ejecuta la "
            "consulta del UID; el envio real sigue deshabilitado, asi que no "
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
 /* Iconos del boton de sonido de la portada, en el mismo trazo que los demas. */
 var SOUND_OFF='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6.5 9H3v6h3.5L11 19V5ZM16 9l5 6M21 9l-5 6"/></svg>';
 var SOUND_ON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6.5 9H3v6h3.5L11 19V5ZM15.5 9.2a4 4 0 0 1 0 5.6M18 7a7.5 7.5 0 0 1 0 10"/></svg>';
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
 function go(name,opts){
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
   /* La pantalla activa se refleja en el fragmento de la URL. Un toque del
      usuario empuja una entrada (para que "atras" vuelva a la pestana previa);
      reflejar el fragmento ya existente la reemplaza, para no crear un bucle
      en el que "atras" reescribiria la misma entrada una y otra vez. */
   if(opts&&opts.replace){ history.replaceState(null,"","#"+name); }
   else if((location.hash||"").replace("#","")!==name){ location.hash=name; }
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
 function trapOv(ev){
   /* El foco no sale del overlay abierto: sin esto, el Tab recorria la consola
      de debajo aunque el velo la tapase. */
   if(ev.key!=="Tab") return;
   var ov=document.querySelector(".ov.on");
   if(!ov) return;
   var nodes=ov.querySelectorAll(
     'a[href],button:not([disabled]),input:not([disabled]),select,textarea,'+
     '[tabindex]:not([tabindex="-1"])');
   var list=[];
   Array.prototype.forEach.call(nodes,function(el){
     if(el.offsetParent!==null||el===document.activeElement) list.push(el);
   });
   if(!list.length) return;
   var first=list[0], last=list[list.length-1];
   if(ev.shiftKey&&document.activeElement===first){ ev.preventDefault(); last.focus(); }
   else if(!ev.shiftKey&&document.activeElement===last){ ev.preventDefault(); first.focus(); }
 }
 document.addEventListener("keydown",trapOv);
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
   setMsg("Solicitud registrada correctamente en el canal prioritario. El plan "+plan.toUpperCase()+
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
 /* Sonido del bucle de portada: arranca silenciado (lo exige el autoplay) y el
    boton alterna mute/unmute. El icono cambia con el estado para que se lea sin
    adivinar. */
 var hb=$("hero-sound"), hv=document.querySelector(".herovid");
 function pintarSonido(){
   if(!hb||!hv) return;
   hb.setAttribute("aria-pressed",hv.muted?"false":"true");
   hb.setAttribute("aria-label",hv.muted?"Activar sonido":"Silenciar");
   hb.setAttribute("title",hv.muted?"Activar sonido":"Silenciar");
   hb.innerHTML=hv.muted?SOUND_OFF:SOUND_ON;
   var ps=$("pref-sound");
   if(ps) ps.setAttribute("aria-pressed",hv.muted?"false":"true");
 }
 if(hb&&hv){ hb.addEventListener("click",function(){ hv.muted=!hv.muted; pintarSonido(); }); }

 /* ---------------- cajon de Ajustes ---------------- */
 /* La tuerca abre un panel en la propia consola: pestana "Sobre GRIID" con los
    textos de la casa en acordeon, y "Preferencias" con sonido, avisos y estado
    de la cuenta. El sonido comparte estado con el boton del video: los dos
    mandan sobre el mismo <video>, asi que no pueden contradecirse. */
 var dw=$("drawer-settings");
 function abrirAjustes(on){
   if(!dw) return;
   dw.hidden=!on;
   if(on) dw.classList.add("on"); else dw.classList.remove("on");
   var sb=$("btn-settings");
   if(sb) sb.setAttribute("aria-expanded",on?"true":"false");
   document.documentElement.style.overflow=on?"hidden":"";
   /* Mover el foco dentro y devolverlo al cerrar. Sin esto el dialogo declaraba
      aria-modal="true" pero el Tab seguia por la pagina de detras: el usuario
      pulsaba Tab y aterrizaba en enlaces que el velo tapaba. */
   if(on){
     openStack.push(document.activeElement);
     var first=dw.querySelector(
       'a[href],button:not([disabled]),input:not([disabled]),select,textarea,'+
       '[tabindex]:not([tabindex="-1"])'
     );
     if(first) first.focus();
   }else{
     var back=openStack.pop();
     if(back&&back.focus) back.focus();
   }
 }
 var sb=$("btn-settings");
 if(sb) sb.addEventListener("click",function(){ abrirAjustes(dw&&dw.hidden); });
 if(dw){
   Array.prototype.forEach.call(
     dw.querySelectorAll("[data-close-settings]"),
     function(b){b.addEventListener("click",function(){ abrirAjustes(false); });}
   );
   Array.prototype.forEach.call(
     dw.querySelectorAll("[data-dtab]"),
     function(b){
       b.addEventListener("click",function(){
         var k=b.getAttribute("data-dtab");
         Array.prototype.forEach.call(dw.querySelectorAll("[data-dtab]"),function(x){
           var on=x===b; x.classList.toggle("on",on);
           x.setAttribute("aria-selected",on?"true":"false");
         });
         Array.prototype.forEach.call(dw.querySelectorAll("[data-dpane]"),function(p){
           p.hidden=p.getAttribute("data-dpane")!==k;
         });
       });
     }
   );
   document.addEventListener("keydown",function(e){
     if(e.key==="Escape"&&!dw.hidden) abrirAjustes(false);
     if(e.key==="Tab"&&!dw.hidden){
       /* El foco se queda dentro del dialogo mientras esta abierto. Los dos
          extremos del recorrido se envuelven entre si para que Tab y
          Shift+Tab no escapen a la pagina tapada. */
       var f=dw.querySelectorAll(
         'a[href],button:not([disabled]),input:not([disabled]),select,textarea,'+
         '[tabindex]:not([tabindex="-1"])'
       );
       var list=[];
       Array.prototype.forEach.call(f,function(el){
         if(el.offsetParent!==null||el===document.activeElement) list.push(el);
       });
       if(!list.length) return;
       var first=list[0], last=list[list.length-1];
       if(e.shiftKey&&document.activeElement===first){ e.preventDefault(); last.focus(); }
       else if(!e.shiftKey&&document.activeElement===last){ e.preventDefault(); first.focus(); }
     }
   });
 }
 var pn=$("pref-notify");
 if(pn){
   var NOTIF_KEY="griid.notify";
   var on=true;
   try{ on=localStorage.getItem(NOTIF_KEY)!=="0"; }catch(e){}
   pn.setAttribute("aria-pressed",on?"true":"false");
   pn.addEventListener("click",function(){
     on=pn.getAttribute("aria-pressed")!=="true";
     pn.setAttribute("aria-pressed",on?"true":"false");
     try{ localStorage.setItem(NOTIF_KEY,on?"1":"0"); }catch(e){}
   });
 }
 var ps=$("pref-sound");
 if(ps) ps.addEventListener("click",function(){
   if(!hv) return;
   hv.muted=ps.getAttribute("aria-pressed")==="true";
   pintarSonido();
 });
 pintarSonido();

 /* Cualquier control con data-go cambia de pantalla: la barra baja y tambien
    los accesos internos (p. ej. "Mis likes"), que antes quedaban inertes
    porque el listener solo se enlazaba a los botones de la barra. */
 Array.prototype.forEach.call(
   document.querySelectorAll("[data-go]"),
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

 /* Sub-pestanas de Comunidad: los dos paneles ya vienen en el HTML, asi que
    alternar solo cambia cual se ve. No recarga ni pide nada al servidor. */
 var cTabs=document.querySelectorAll("[data-ctab]");
 var cPanes=document.querySelectorAll("[data-cpane]");
 function pickCommunity(key){
   for(var i=0;i<cTabs.length;i++){
     var on=cTabs[i].getAttribute("data-ctab")===key;
     cTabs[i].classList.toggle("on",on);
     cTabs[i].setAttribute("aria-selected",on?"true":"false");
   }
   for(var j=0;j<cPanes.length;j++){
     cPanes[j].hidden=cPanes[j].getAttribute("data-cpane")!==key;
   }
 }
 for(var k=0;k<cTabs.length;k++){
   (function(btn){
     btn.addEventListener("click",function(){
       pickCommunity(btn.getAttribute("data-ctab"));
     });
   })(cTabs[k]);
 }

 /* Los accesos rapidos del inicio son anclas (#enviar, #perfiles, #planes). Sin
    un destino con ese id, el toque no abre nada: se mapean a su pantalla aqui.
    Se lee el fragmento de la URL para no recargar la pagina. */
 var HASH_SCREEN={inicio:"inicio",comunidad:"comunidad",perfiles:"perfiles",
                  likes:"likes",historial:"historial",planes:"planes",
                  enviar:"likes"};
 function applyHash(){
   var h=(location.hash||"").replace("#","");
   /* Sin fragmento la pantalla por defecto es Inicio. Se refleja el fragmento
      (nunca se empuja): asi el boton "atras" del navegador recorre las pestanas
      visitadas en vez de quedarse atrapado en la misma entrada. */
   go(HASH_SCREEN[h]||"inicio",{replace:true});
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
    # El overlay del videoclip del Salón de la Fama se emite con la portada. Su
    # script vive aqui porque es donde esta el nonce de la respuesta; se emite
    # solo si el overlay esta (mismo criterio que ``_screen_inicio``).
    hof_video_script = ""
    if hall is not None:
        from . import hall_of_fame_page as _hof

        hof_video_script = _hof.hall_of_fame_video_script(nonce)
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
            settings_html=_settings_button(),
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
        + _screen_feed(
            posts=feed_posts, official_posts=official_posts, signed_in=signed_in
        )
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
        + chrome.footer(tabdock_bar=False)
        + _modals(payment_mode=payment_mode, nonce=nonce)
        + _settings_drawer(user=user)
        + _notif_panel(notifications=notifications, csrf=csrf)
        + '<div class="ov" id="ov-item" role="dialog" aria-modal="true" '
        'aria-label="Detalle del objeto"><div class="card" id="modalbody"></div></div>'
        + hof_video_script
        + f'<script nonce="{esc(nonce)}">'
        + _SCRIPT.replace("__AD_SECS__", str(_ad_watch_seconds()))
        + "</script></body></html>"
    )


__all__ = ["app_shell"]
