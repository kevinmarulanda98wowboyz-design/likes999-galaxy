"""Buscador global de GRIID.online.

Que resuelve
------------
La barra superior tenia navegacion, saldo y ajustes, pero ningun sitio donde
escribir una palabra. Para llegar a una herramienta, a un objeto del catalogo o
a una pagina secundaria habia que saberse el camino de memoria.

Regla de honestidad
-------------------
El buscador **solo indexa lo que existe de verdad**: las paginas que sirve esta
aplicacion, el catalogo de herramientas declarado en ``tools_page``, los objetos
del catalogo real y las cuentas con insignia oficial. No hay resultados de
relleno, ni sugerencias inventadas, ni "quizas querias decir". Si nada coincide,
la pagina lo dice.

Sin dependencias
----------------
La coincidencia es por subcadena normalizada (minusculas, sin acentos) sobre
titulo y descripcion. Es suficiente para un indice de decenas de entradas y no
anade motor de busqueda, indice invertido ni dependencia externa.
"""

from __future__ import annotations

import unicodedata

from . import chrome
from .ads import ad_unit_html
from .brand import BRAND
from .html import esc
from .tools_page import TOOLS, Tool


def _fold(value: object) -> str:
    """Normaliza para comparar: minusculas y sin acentos.

    Buscar "misiones" debe encontrar "Misiones" y "region" debe encontrar
    "Región". Se pliegan los diacriticos con Unicode, sin tabla propia que se
    quede corta en cuanto aparece una palabra nueva.
    """
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower().strip()


#: Paginas que sirve la aplicacion. Fuente unica del buscador: anadir una fila
#: aqui es todo lo que hace falta para que aparezca, y ninguna apunta a una ruta
#: que no exista.
SITE_INDEX: tuple[tuple[str, str, str], ...] = (
    ("Inicio", "Portada, saldo y consulta rapida de UID", "/"),
    ("Explorar", "Clips, creadores y secciones para descubrir", "/explorar"),
    ("Comunidad", "Muro social: publicaciones, clips y reacciones", "/comunidad"),
    ("Publicar", "Compositor de publicaciones y clips", "/publicar"),
    ("Monedas", "Monedero, saldo y movimientos", "/monedas"),
    ("Misiones", "Misiones y recompensas validadas en servidor", "/misiones"),
    ("Notificaciones", "Seguidores, comentarios y reacciones", "/notificaciones"),
    ("Torneos", "Eventos y clasificacion cuando existan", "/torneos"),
    ("Recompensas", "Saldo, misiones y canjes", "/recompensas"),
    ("Servicios", "Herramientas y accesos secundarios", "/servicios"),
    ("Directorio social", "Cuentas con insignia oficial", "/directorio"),
    ("Planes", "Membresias Starter, Pro y Elite con sus limites", "/planes"),
    ("Herramientas", "Companion, APK y bot de la comunidad", "/herramientas"),
    ("Ajustes", "Cuenta, personalizacion, tienda y ayuda", "/cuenta/ajustes"),
    ("Mi cuenta", "Saldo, envios e historial; alta gratis si no tienes sesion", "/cuenta"),
    ("Mi perfil", "Avatar, portada, apodo y preferencias", "/cuenta/perfil"),
    ("Sesiones y dispositivos", "Donde esta abierta tu cuenta", "/cuenta/sesiones"),
    ("Historial", "Solicitudes y movimientos de credito", "/historial"),
    ("Soporte", "Preguntas frecuentes y estado del servicio", "/soporte"),
    ("Consola UID", "Consulta publica de perfil de Free Fire por UID", "/consulta"),
    ("Como funciona", "Explicacion del flujo de una solicitud", "/portal"),
    ("Seguir mi solicitud", "Consulta tu solicitud con el token", "/portal/consulta"),
    ("Privacidad", "Que datos se guardan, para que y por cuanto tiempo", "/privacidad"),
    ("Terminos", "Condiciones de uso del servicio", "/terminos"),
    ("Entrar", "Acceso con email y contrasena", "/cuenta/entrar"),
    ("Vendedores", "Panel mayorista con clave de API; pide acceso", "/vendedores"),
)


def _matches(query: str, *fields: str) -> bool:
    needle = _fold(query)
    if not needle:
        return False
    return any(needle in _fold(field) for field in fields)


def search_pages(query: str) -> list[tuple[str, str, str]]:
    """Paginas del indice que coinciden con la consulta."""
    return [
        (title, sub, href)
        for title, sub, href in SITE_INDEX
        if _matches(query, title, sub, href)
    ]


def search_tools(query: str) -> list[Tool]:
    """Herramientas declaradas que coinciden con la consulta."""
    return [
        tool
        for tool in TOOLS
        if _matches(query, tool.name, tool.summary, tool.code, tool.platform)
    ]


def _tool_rows(tools: list[Tool]) -> str:
    rows = []
    for tool in tools:
        state = (
            '<span class="badge ok">Disponible</span>'
            if tool.available
            else '<span class="badge warn">En desarrollo</span>'
        )
        rows.append(
            '<a class="sres" href="/herramientas">'
            f'<span class="sres-ic" aria-hidden="true">{chrome.icon(tool.icon)}</span>'
            '<span class="sres-tx">'
            f'<span class="sres-t">{esc(tool.name)}</span>'
            f'<span class="sres-s">{esc(tool.summary)}</span></span>'
            f"{state}</a>"
        )
    return "".join(rows)


def _page_rows(pages: list[tuple[str, str, str]]) -> str:
    rows = []
    for title, sub, href in pages:
        rows.append(
            f'<a class="sres" href="{esc(href)}">'
            '<span class="sres-ic" aria-hidden="true">'
            f"{chrome.mnav_icon('arrow')}</span>"
            '<span class="sres-tx">'
            f'<span class="sres-t">{esc(title)}</span>'
            f'<span class="sres-s">{esc(sub)}</span></span>'
            '<span class="sres-go" aria-hidden="true">'
            f"{chrome.mnav_icon('arrow')}</span></a>"
        )
    return "".join(rows)


def _item_rows(items: list[dict]) -> str:
    rows = []
    for item in items:
        rows.append(
            f'<a class="sres" href="/consulta">'
            '<span class="sres-ic" aria-hidden="true">'
            f"{chrome.mnav_icon('cart')}</span>"
            '<span class="sres-tx">'
            f'<span class="sres-t">{esc(item.get("name") or item.get("item_id") or "")}</span>'
            f'<span class="sres-s">{esc(item.get("category") or "")}'
            f'{" · " + esc(item.get("rarity") or "") if item.get("rarity") else ""}'
            f'{" · " + esc(item.get("slot") or "") if item.get("slot") else ""}</span></span>'
            '<span class="sres-go" aria-hidden="true">'
            f"{chrome.mnav_icon('arrow')}</span></a>"
        )
    return "".join(rows)


def _people_rows(people: list[dict]) -> str:
    rows = []
    for person in people:
        rows.append(
            f'<a class="sres" href="/u/{int(person.get("id") or 0)}">'
            '<span class="sres-ic" aria-hidden="true">'
            f"{chrome.mnav_icon('user')}</span>"
            '<span class="sres-tx">'
            f'<span class="sres-t">{esc(person.get("name") or "")}</span>'
            f'<span class="sres-s">{esc(person.get("meta") or "")}</span></span>'
            '<span class="sres-go" aria-hidden="true">'
            f"{chrome.mnav_icon('arrow')}</span></a>"
        )
    return "".join(rows)


def _group(title: str, body: str) -> str:
    if not body:
        return ""
    return (
        '<section class="sgroup">'
        f'<h2 class="sgroup-h">{esc(title)}</h2>'
        f"{body}</section>"
    )


def search_page(
    *,
    query: str,
    pages: list[tuple[str, str, str]],
    tools: list[Tool],
    items: list[dict],
    people: list[dict],
    user: dict | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
) -> str:
    """Pagina de resultados del buscador.

    Sin consulta muestra el indice completo de paginas: es utilidad, no un
    estado vacio. Con consulta y sin coincidencias, lo dice sin rodeos y ofrece
    los destinos mas usados.
    """
    clean = " ".join(str(query or "").split())[:80]
    total = len(pages) + len(tools) + len(items) + len(people)

    if not clean:
        intro = (
            '<p class="pagehead-sub">Escribe una palabra para buscar entre las '
            "paginas, las herramientas, los objetos del catalogo y las cuentas "
            "oficiales.</p>"
        )
        body = _group("Todo el indice", _page_rows(pages))
    elif total == 0:
        intro = (
            f'<p class="pagehead-sub">Ningun resultado para <b>"{esc(clean)}"</b>. '
            "El buscador solo muestra lo que existe de verdad: no rellenamos con "
            "sugerencias inventadas.</p>"
        )
        # ``search_pages("")`` devuelve la lista vacia a proposito (sin consulta
        # no hay coincidencias que buscar), asi que los destinos de rescate se
        # toman del indice directamente: si no, este estado prometia destinos y
        # no pintaba ninguno.
        body = _group("Destinos mas usados", _page_rows(list(SITE_INDEX[:6])))
    else:
        intro = (
            f'<p class="pagehead-sub"><b>{total}</b> '
            f'{"resultado" if total == 1 else "resultados"} para '
            f'<b>"{esc(clean)}"</b>.</p>'
        )
        body = (
            _group("Paginas", _page_rows(pages))
            + _group("Herramientas", _tool_rows(tools))
            + _group("Objetos del catalogo", _item_rows(items))
            + _group("Cuentas oficiales", _people_rows(people))
        )

    return (
        chrome.head(
            f"{BRAND.full_name} — Buscar",
            body_attrs=' data-noir="buscar"',
            description="Buscador de paginas, herramientas, objetos y cuentas.",
            include_adsense=True,
        )
        + chrome.header(
            active="explorar",
            user=user,
            notifications=notifications,
            unread=unread,
            search_query=clean,
        )
        + '<main class="wrap" style="max-width:760px">'
        '<div class="pagehead">'
        '<h1 class="settitle">Buscar</h1>'
        + intro
        + "</div>"
        + body
        + ad_unit_html()
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = ["SITE_INDEX", "search_page", "search_pages", "search_tools"]
