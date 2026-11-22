"""Ajustes de la cuenta (M99) — ``/cuenta/ajustes``.

Reemplaza al desplegable hamburguesa de la cabecera. Aquel menu apilaba diez
accesos sin jerarquia en un panel lateral que tapaba la pagina; aqui las mismas
opciones se agrupan en cuatro bloques con un rotulo cada uno, que es lo que hace
falta para no perderse.

La pantalla es de solo lectura salvo dos acciones reales: cerrar la sesion (que
ya vive en ``/cuenta/sesiones``) y el enlace al alta cuando no hay sesion. No se
inventan ajustes que no existan: cada fila enlaza a una pagina que ya funciona.
"""

from __future__ import annotations

from . import chrome
from .brand import BRAND
from .html import esc
from .tools_page import TOOLS, Tool


#: Icono, titulo, descripcion y destino de cada acceso. El orden de los bloques
#: va de lo mas usado a lo menos: cuenta, personalizacion, dinero y ayuda.
_SECTIONS: tuple[tuple[str, tuple[tuple[str, str, str, str], ...]], ...] = (
    (
        "Cuenta y seguridad",
        (
            (
                "user",
                "Mi cuenta y creditos",
                "Saldo, movimientos y estado de tu cuenta.",
                "/cuenta",
            ),
            (
                "shieldstar",
                "Sesiones y dispositivos",
                "Cierra la sesion abierta en este navegador.",
                "/cuenta/sesiones",
            ),
            (
                "shield",
                "Privacidad y actividad",
                "Que se guarda de tu cuenta y como se usa.",
                "/privacidad",
            ),
            (
                "shieldstar",
                "Terminos del servicio",
                "Las condiciones de uso, en lenguaje claro.",
                "/terminos",
            ),
        ),
    ),
    (
        "Personalizacion",
        (
            (
                "star",
                "Avatar y portada",
                "Elige tu avatar de la coleccion y tu portada.",
                "/cuenta/perfil#personalizacion",
            ),
            (
                "gear",
                "Preferencias del perfil",
                "Nombre publico, pais y modo de juego.",
                "/cuenta/perfil#preferencias",
            ),
        ),
    ),
    (
        "Tienda y desarrollo",
        (
            (
                "cart",
                "Tienda / API Keys",
                "Comprar creditos y generar claves de API.",
                "/vendedores",
            ),
            (
                "crown",
                "Planes VIP",
                "Starter, Pro y Elite: mas creditos y ventajas.",
                "/planes",
            ),
        ),
    ),
    (
        "Ayuda",
        (
            (
                "help",
                "Soporte y terminos",
                "Preguntas frecuentes y estado del servicio.",
                "/soporte",
            ),
            (
                "users",
                "Directorio social",
                "Cuentas oficiales de la comunidad GRIID.",
                "/directorio",
            ),
        ),
    ),
)


def _row(icon: str, title: str, sub: str, href: str) -> str:
    return (
        f'<a class="setrow" href="{esc(href)}">'
        f'<span class="setrow-ic" aria-hidden="true">{chrome.mnav_icon(icon)}</span>'
        '<span class="setrow-tx">'
        f'<span class="setrow-t">{esc(title)}</span>'
        f'<span class="setrow-s">{esc(sub)}</span>'
        "</span>"
        '<span class="setrow-arw" aria-hidden="true">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M9 6l6 6-6 6"/></svg></span></a>'
    )


def _search_row() -> str:
    """Fila de busqueda dentro de Ajustes.

    Es un ``<form>`` GET a ``/buscar``: sin JavaScript y bajo la CSP mas
    estricta. Se ofrece aqui ademas de la barra porque Ajustes es la pantalla
    donde se busca algo concreto ("donde estaba...") y tener el campo a mano
    evita volver arriba.
    """
    return (
        '<form class="setsearch" method="get" action="/buscar" role="search">'
        '<label class="sr" for="setq">Buscar en GRIID</label>'
        '<input class="inp" id="setq" name="q" type="search" maxlength="80" '
        'placeholder="Buscar ajustes, paginas, objetos…" autocomplete="off">'
        '<button class="btn" type="submit">Buscar</button>'
        "</form>"
    )


def _tool_card(tool: Tool) -> str:
    """Tarjeta compacta de una herramienta propia, con su estado real.

    No ofrece descarga: el catalogo vive en ``tools_page`` y ninguna entrada
    esta publicada todavia. Se pinta aqui para que Ajustes no oculte el
    laboratorio, no para prometer un binario que no existe.
    """
    state = (
        '<span class="badge ok">Disponible</span>'
        if tool.available
        else '<span class="badge warn">En desarrollo</span>'
    )
    return (
        '<article class="settool">'
        '<div class="settool-h">'
        f'<span class="setrow-ic" aria-hidden="true">{chrome.icon(tool.icon)}</span>'
        f'<span class="settool-n">{esc(tool.name)}</span></div>'
        f'<p class="settool-s">{esc(tool.summary)}</p>'
        f'<div class="settool-m">{state}'
        f'<span class="dim2">{esc(tool.platform)}</span></div></article>'
    )


def _tools_block() -> str:
    """Bloque de Herramientas propias dentro de Ajustes.

    Reune en una rejilla el catalogo real (``tools_page.TOOLS``) y enlaza a la
    pagina completa para el detalle. Sin entradas no pinta nada: un bloque
    vacio seria una promesa sin contenido.
    """
    if not TOOLS:
        return ""
    cards = "".join(_tool_card(t) for t in TOOLS)
    return (
        '<section class="appcard setcard">'
        '<h2 class="setcard-h">Herramientas propias</h2>'
        '<p class="setrow-s" style="padding:2px 16px 6px">Aplicaciones del equipo, '
        "en desarrollo activo. Avisaremos por los canales oficiales cuando haya "
        "algo descargable.</p>"
        f'<div class="settools">{cards}</div>'
        + _row(
            "chart",
            "Ver el laboratorio completo",
            "Estado de cada herramienta y canales oficiales.",
            "/herramientas",
        )
        + "</section>"
    )


def settings_page(
    *,
    user: dict | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
) -> str:
    """Render de ``/cuenta/ajustes``. Publica: sin sesion invita a crear cuenta."""
    blocks = []
    for heading, rows in _SECTIONS:
        blocks.append(
            '<section class="appcard setcard">'
            f'<h2 class="setcard-h">{esc(heading)}</h2>'
            + "".join(_row(*row) for row in rows)
            + "</section>"
        )

    if user:
        name = str(user.get("display_name") or user.get("email") or "Tu cuenta")
        head_note = (
            '<p class="lead">Sesion iniciada como '
            f'<b>{esc(name)}</b>. Estos son los ajustes de tu cuenta en '
            f"{esc(BRAND.name)}.</p>"
        )
    else:
        head_note = (
            '<p class="lead">Entra o crea tu cuenta para guardar tus ajustes. '
            "Estos accesos siguen disponibles sin sesion.</p>"
            '<a class="abtn wide" href="/cuenta">Crear mi cuenta gratis</a>'
        )

    return (
        chrome.head(
            f"{BRAND.full_name} — Ajustes",
            description="Ajustes de cuenta, personalizacion, tienda y ayuda.",
        )
        + chrome.header(
            active="cuenta",
            user=user,
            notifications=notifications,
            unread=unread,
        )
        + '<main class="wrap" style="max-width:640px">'
        '<div class="pagehead"><h1 class="settitle">Ajustes</h1>'
        + head_note
        + "</div>"
        + _search_row()
        + "".join(blocks)
        + _tools_block()
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = ["settings_page"]
