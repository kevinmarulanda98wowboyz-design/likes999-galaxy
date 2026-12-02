"""GRIID 2.0 — superficies canónicas de exploración, misiones y avisos.

Las páginas de este módulo no inventan métricas ni eventos: enlazan con el
muro, el directorio, el monedero y las misiones que ya existen. Las funciones
reciben los datos ya resueltos por ``main`` para que la vista no consulte la
base de datos por su cuenta.

El lenguaje visual sigue el kit de rediseño (negro carbón, dorado cálido,
tarjetas redondeadas y jerarquía limpia) sin copiar sus cifras de maqueta: los
contadores que se pintan salen de ``missions.snapshot``, del saldo real o del
catálogo de misiones del servidor.
"""

from __future__ import annotations

from . import chrome
from .brand import BRAND
from .griid_assets import v2_img
from .html import esc
from .profile_page import avatar_svg


_MISSION_ICONS = {
    "home": "home",
    "heart": "heart",
    "play": "eye",
    "copy": "gift",
    "help": "bubble",
    "star": "shieldstar",
    "crown": "crown",
    "users": "users",
}


def _head(
    title: str,
    description: str,
    *,
    user: dict | None,
    notifications=None,
    unread: int = 0,
    active: str = "",
    include_adsense: bool = False,
) -> str:
    body_attrs = f' data-noir="{esc(active or "page")}"'
    return chrome.head(
        title,
        description=description,
        body_attrs=body_attrs,
        include_adsense=include_adsense,
    ) + chrome.header(
        active=active,
        user=user,
        notifications=notifications,
        unread=unread,
    )


def _guest(what: str) -> str:
    return (
        '<div class="appcard">'
        f"<h2>{esc(what)}</h2>"
        '<p class="lead">Necesitas una cuenta para ver tus datos reales. '
        "Crear una cuenta es gratis y no borra nada de lo que ya existe.</p>"
        '<div class="pfacts">'
        '<a class="abtn" href="/cuenta">Crear cuenta</a>'
        '<a class="abtn ghost" href="/cuenta/entrar">Entrar</a>'
        "</div></div>"
    )


def _short(text: object, limit: int = 58) -> str:
    clean = " ".join(str(text or "").split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


def _upload_url(value: object) -> str:
    url = str(value or "")
    if url.startswith("/static/uploads/") and ".." not in url:
        return url
    return ""


def _mission_totals(data: dict | None) -> dict | None:
    """Cuenta misiones completadas y créditos pendientes desde el snapshot real."""
    if not data:
        return None
    done = total = credits = 0
    for key in data.get("order") or []:
        category = (data.get("categories") or {}).get(key) or {}
        for item in category.get("items") or []:
            total += 1
            if bool(item.get("complete")):
                done += 1
                if not bool(item.get("claimed")):
                    credits += int(item.get("credits") or 0)
    return {"done": done, "total": total, "credits": credits}


def _progress(value: int, maximum: int) -> str:
    maximum = max(1, int(maximum))
    value = max(0, min(int(value), maximum))
    return (
        f'<progress class="g2-progress" value="{value}" max="{maximum}">'
        f"{value} de {maximum}</progress>"
    )


def _mission_summary(totals: dict) -> str:
    done = int(totals.get("done") or 0)
    total = int(totals.get("total") or 0)
    credits = int(totals.get("credits") or 0)
    pending = (
        f"{credits} créditos listos para cobrar."
        if credits
        else "Sin recompensas pendientes de cobro."
    )
    return (
        '<section class="g2-summary">'
        '<div class="g2-summary-top"><span class="g2-kicker">Tu progreso</span>'
        f"<strong>{done} de {total}</strong></div>"
        + _progress(done, total)
        + f'<p class="g2-summary-note">Misiones completadas en el periodo. {esc(pending)}</p>'
        '<div class="pfacts"><a class="abtn" href="/misiones">Abrir misiones</a>'
        '<a class="abtn ghost" href="/recompensas">Ver recompensas</a></div>'
        "</section>"
    )


def _mission_banner(*, user: dict | None, totals: dict | None, catalog=()) -> str:
    if user and totals:
        return _mission_summary(totals)
    count = len(catalog)
    label = f"{count} misiones disponibles" if count else "Misiones de la comunidad"
    return (
        '<a class="g2-banner" href="/misiones">'
        '<span class="g2-banner-art">'
        + v2_img("medals/medal-gold.svg", alt="", width=54, height=54)
        + "</span>"
        '<span class="g2-banner-copy"><strong>' + esc(label) + "</strong>"
        '<small>Catálogo real del servidor. Entra para ver tu progreso y cobrar.</small>'
        "</span><span class=\"g2-banner-arrow\">›</span></a>"
    )


def _stories(people) -> str:
    rows = []
    for person in people or ():
        name = str(person.get("name") or "Jugador")
        href = f'/u/{int(person["id"])}' if person.get("id") else "/directorio"
        rows.append(
            f'<a class="g2-story" href="{esc(href)}">'
            f'<span class="g2-story-ring">{avatar_svg(str(person.get("avatar") or ""), size=54)}</span>'
            f"<small>{esc(name)}</small></a>"
        )
    if not rows:
        return ""
    return (
        '<section class="g2-sec g2-stories-sec">'
        '<div class="g2-sec-head"><h2>Cuentas oficiales</h2>'
        '<a class="g2-link" href="/directorio">Ver directorio ›</a></div>'
        '<div class="g2-stories">' + "".join(rows) + "</div></section>"
    )


def _clip_card(post: dict) -> str:
    post_id = int(post.get("id") or 0)
    href = f"/comunidad#post-{post_id}" if post_id else "/comunidad?tab=videos"
    poster = _upload_url(post.get("clip_poster_url")) or _upload_url(post.get("media_url"))
    media = (
        f'<img src="{esc(poster)}" alt="" loading="lazy">'
        if poster
        else f'<span class="g2-clip-ph">{chrome.icon("eye")}</span>'
    )
    author = post.get("author") or {}
    name = str(author.get("display_name") or "Jugador")
    caption = _short(post.get("body")) or "Clip de la comunidad"
    seconds = int(post.get("clip_seconds") or 0)
    meta = f"{seconds} s · Clip real" if seconds else "Clip real"
    return (
        f'<a class="g2-clip" href="{esc(href)}">{media}'
        '<span class="g2-clip-body">'
        f"<b>{esc(name)}</b><small>{esc(caption)}</small>"
        f'<span class="g2-clip-meta">{esc(meta)}</span></span></a>'
    )


def _clip_grid(clips) -> str:
    cards = "".join(_clip_card(post) for post in clips or ())
    if not cards:
        return (
            '<div class="g2-empty"><b>Todavía no hay clips publicados</b>'
            "<p>Cuando alguien suba un clip real, aparecerá aquí. No rellenamos "
            "el hueco con imágenes de demostración.</p></div>"
        )
    return '<div class="g2-clip-grid">' + cards + "</div>"


def explore_page(
    *,
    user: dict | None,
    notifications=None,
    unread: int = 0,
    query: str = "",
    people=(),
    clips=(),
    missions_data: dict | None = None,
    catalog=(),
) -> str:
    clean = " ".join(str(query or "").split())[:80]
    form = (
        '<form class="appcard g2-search" method="get" action="/buscar" role="search">'
        '<label class="field-label">Buscar en GRIID'
        f'<input name="q" value="{esc(clean)}" placeholder="Jugadores, clips, cuentas, herramientas…">'
        "</label>"
        '<button class="abtn" type="submit">Buscar</button>'
        "</form>"
    )
    chips = (
        '<nav class="g2-chips" aria-label="Filtros de exploración">'
        '<a class="on" href="/explorar">Todo</a>'
        '<a href="/comunidad?tab=videos">Clips</a>'
        '<a href="/directorio">Creadores</a>'
        '<a href="/torneos">Torneos</a>'
        '<a href="/misiones">Misiones</a>'
        "</nav>"
    )
    cards = (
        '<div class="g2-link-grid">'
        '<div class="appcard g2-link-card">'
        "<h2>Clips y publicaciones</h2>"
        '<p class="lead">El muro real de la comunidad, con filtros de video y '
        "comunicados. No hay clips de demostración.</p>"
        '<div class="pfacts">'
        '<a class="abtn" href="/comunidad?tab=videos">Ver clips</a>'
        '<a class="abtn ghost" href="/comunidad">Abrir comunidad</a>'
        "</div></div>"
        '<div class="appcard g2-link-card">'
        "<h2>Creadores y jugadores</h2>"
        '<p class="lead">Directorio de cuentas reales. Los perfiles verificados '
        "se marcan con su sello; no se rellenan con cuentas de ejemplo.</p>"
        '<div class="pfacts">'
        '<a class="abtn" href="/directorio">Ver directorio</a>'
        '<a class="abtn ghost" href="/consulta">Consultar un UID</a>'
        "</div></div>"
        '<div class="appcard g2-link-card">'
        "<h2>Torneos y recompensas</h2>"
        '<p class="lead">Los torneos se publicarán cuando exista un evento real '
        "registrado. Mientras tanto puedes revisar tus misiones y tu monedero.</p>"
        '<div class="pfacts">'
        '<a class="abtn ghost" href="/torneos">Estado de torneos</a>'
        '<a class="abtn ghost" href="/misiones">Mis misiones</a>'
        "</div></div>"
        "</div>"
    )
    totals = _mission_totals(missions_data)
    return (
        _head(
            f"{BRAND.full_name} — Explorar",
            "Explora clips, creadores y secciones reales de GRIID.online.",
            user=user,
            notifications=notifications,
            unread=unread,
            active="explorar",
            include_adsense=True,
        )
        + '<main class="wrap g2-page">'
        '<section class="g2-hero"><span class="g2-hero-mark">'
        + chrome.icon("crown")
        + '</span><span class="g2-kicker">Comunidad gamer</span>'
        '<h1>Explora. Publica. Crece.</h1>'
        '<p>Clips verticales, creadores y herramientas reales de GRIID.online. '
        "Sin cifras inventadas ni contenido de demostración.</p></section>"
        + _mission_banner(user=user, totals=totals, catalog=catalog)
        + form
        + chips
        + _stories(people)
        + '<section class="g2-sec"><div class="g2-sec-head"><h2>Clips recientes</h2>'
        '<span class="g2-sec-tag">Datos reales</span></div>'
        + _clip_grid(clips)
        + "</section>"
        + cards
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


def missions_page(
    *,
    user: dict | None,
    missions_data: dict | None,
    csrf: str = "",
    notifications=None,
    unread: int = 0,
    notice: str = "",
    notice_kind: str = "",
    catalog=(),
) -> str:
    totals = _mission_totals(missions_data)
    if not user or not missions_data:
        body = _guest("Misiones")
    else:
        blocks = []
        for key in missions_data.get("order") or []:
            cat = (missions_data.get("categories") or {}).get(key)
            if not cat:
                continue
            rows = []
            for item in cat.get("items") or []:
                claimed = bool(item.get("claimed"))
                complete = bool(item.get("complete"))
                icon_name = _MISSION_ICONS.get(str(item.get("icon") or ""), "check")
                if claimed:
                    action = '<span class="pfrow-n">Cobrada</span>'
                elif complete:
                    action = (
                        '<form method="post" action="/misiones/cobrar">'
                        f'<input type="hidden" name="mission_key" value="{esc(item.get("key"))}">'
                        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
                        '<button class="abtn" type="submit">Cobrar '
                        f'+{int(item.get("credits") or 0)}</button></form>'
                    )
                else:
                    action = f'<span class="pfrow-n">+{int(item.get("credits") or 0)}</span>'
                rows.append(
                    '<div class="pfrow g2-mission-row">'
                    f'<span class="g2-mission-ic">{chrome.icon(icon_name)}</span>'
                    f'<span class="pfrow-tx"><span class="pfrow-n">{esc(item.get("label") or "")}</span>'
                    f'<span class="pfrow-b">{esc(item.get("detail") or "")} · '
                    f'{int(item.get("progress") or 0)}/{int(item.get("goal") or 0)}</span></span>'
                    f"{action}</div>"
                )
            blocks.append(
                '<div class="appcard">'
                f'<h2>{esc(cat.get("label") or key)}</h2>'
                f'<p class="lead">{int(cat.get("done") or 0)} de '
                f'{int(cat.get("total") or 0)} completadas.</p>'
                + "".join(rows)
                + "</div>"
            )
        body = "".join(blocks) or '<div class="appcard"><p class="lead">Sin misiones activas.</p></div>'
    if not user and catalog:
        rows = "".join(
            '<article class="g2-mission locked">'
            f'<span class="g2-mission-ic">{chrome.icon(_MISSION_ICONS.get(str(m.icon), "check"))}</span>'
            f'<div class="g2-mission-top"><span class="g2-mission-name">{esc(m.label)}</span>'
            f'<span class="g2-reward">+{int(m.credits)}</span></div>'
            f'<p class="g2-mission-detail">{esc(m.detail)}</p>'
            f'<p class="g2-mission-goal">Meta: {int(m.goal)} · {esc(m.category)}</p>'
            "</article>"
            for m in catalog[:6]
        )
        body += (
            '<section class="g2-sec"><div class="g2-sec-head">'
            "<h2>Misiones disponibles</h2><span>Catálogo real</span></div>"
            '<p class="g2-note">Entra para ver tu progreso. Estas misiones ya '
            "existen en el servidor; aquí solo se muestra el catálogo.</p>"
            f'<div class="g2-missions">{rows}</div></section>'
        )
    return (
        _head(
            f"{BRAND.full_name} — Misiones",
            "Misiones y recompensas validadas por el servidor.",
            user=user,
            notifications=notifications,
            unread=unread,
            active="misiones",
        )
        + '<main class="wrap g2-page">'
        '<div class="pagehead"><h1 class="settitle">Misiones</h1>'
        '<p class="pagehead-sub">Las recompensas se calculan y acreditan en el '
        "servidor. Una misión solo se cobra cuando el progreso es real.</p></div>"
        + (f'<div class="note {esc(notice_kind)}">{esc(notice)}</div>' if notice else "")
        + _mission_banner(user=user, totals=totals, catalog=catalog)
        + body
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


def notifications_page(
    *, user: dict | None, items: list[dict] | None, notifications=None, unread: int = 0
) -> str:
    if not user:
        body = _guest("Notificaciones")
    elif not items:
        body = (
            '<div class="appcard"><h2>Sin novedades</h2>'
            '<p class="lead">Cuando alguien te siga, comente o reaccione a una '
            "publicación tuya, aparecerá aquí. No inventamos avisos.</p></div>"
        )
    else:
        rows = []
        for item in items:
            actor = item.get("actor") or {}
            name = str(actor.get("display_name") or "Jugador")
            seen = bool(item.get("seen"))
            rows.append(
                '<a class="g2-notif" href="' + esc(item.get("href") or "/comunidad") + '">'
                '<span class="g2-notif-ic">' + chrome.icon("bell") + "</span>"
                f'<span class="pfrow-tx"><span class="pfrow-n">{esc(name)}</span>'
                f'<span class="pfrow-b">{esc(item.get("text") or "")}'
                f'{" · nueva" if not seen else ""}</span></span></a>'
            )
        body = '<div class="appcard"><h2>Tus avisos</h2>' + "".join(rows) + "</div>"
    return (
        _head(
            f"{BRAND.full_name} — Notificaciones",
            "Avisos derivados de seguidores, comentarios y reacciones reales.",
            user=user,
            notifications=notifications,
            unread=unread,
            active="notificaciones",
        )
        + '<main class="wrap g2-page">'
        '<div class="pagehead"><h1 class="settitle">Notificaciones</h1>'
        '<p class="pagehead-sub">Cada aviso sale de una acción registrada: si no '
        "hay fila, no hay notificación.</p></div>"
        + body
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


def tournaments_page(*, user: dict | None, notifications=None, unread: int = 0) -> str:
    body = (
        '<section class="g2-feature"><span class="g2-kicker">Evento real</span>'
        "<h2>Torneos de la comunidad</h2>"
        '<p>Todavía no hay torneos registrados en la base de datos. Esta pantalla '
        "no muestra clasificaciones ni premios inventados: cuando exista un evento "
        "real, aparecerá aquí con sus reglas y su estado.</p>"
        '<div class="g2-meta-chips"><span>Escuadras</span><span>Premios</span>'
        '<span>Estado: sin evento</span></div>'
        '<div class="pfacts"><a class="abtn" href="/comunidad">Ir a la comunidad</a>'
        '<a class="abtn ghost" href="/misiones">Ver misiones</a></div></section>'
    )
    return (
        _head(
            f"{BRAND.full_name} — Torneos",
            "Estado honesto de los torneos de GRIID.online.",
            user=user,
            notifications=notifications,
            unread=unread,
            active="torneos",
        )
        + '<main class="wrap g2-page">'
        '<div class="pagehead"><h1 class="settitle">Torneos</h1>'
        '<p class="pagehead-sub">Eventos, escuadras y clasificación.</p></div>'
        + body
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


def rewards_page(
    *,
    user: dict | None,
    balance: int | None,
    missions_data: dict | None = None,
    notifications=None,
    unread: int = 0,
) -> str:
    amount = "—" if balance is None else f"{int(balance):,}".replace(",", ".")
    note = (
        "Saldo real de tu cuenta."
        if balance is not None
        else "Entra para ver tu saldo real. No mostramos un saldo de ejemplo."
    )
    totals = _mission_totals(missions_data)
    body = (
        '<section class="g2-balance">'
        '<span class="g2-kicker">Tu saldo disponible</span>'
        '<div class="g2-balance-num">'
        + v2_img("coins/coin-gold.svg", alt="", width=42, height=42)
        + f"<strong>{esc(amount)}</strong></div>"
        f'<p class="g2-balance-note">{esc(note)}</p></section>'
        + (_mission_summary(totals) if totals else "")
        + '<div class="g2-reward-grid">'
        '<a class="g2-reward" href="/misiones"><span>'
        + v2_img("medals/medal-emerald.svg", alt="", width=42, height=42)
        + "</span><b>Misiones</b><small>Gana monedas</small></a>"
        '<a class="g2-reward" href="/monedas"><span>'
        + v2_img("coins/coin-blue.svg", alt="", width=42, height=42)
        + "</span><b>Monedero</b><small>Ver movimientos</small></a>"
        '<a class="g2-reward" href="/planes"><span>'
        + v2_img("chests/chest-premium.svg", alt="", width=42, height=42)
        + "</span><b>Premium</b><small>Ver beneficios</small></a>"
        '<a class="g2-reward" href="/historial"><span>'
        + v2_img("icons/icon-clock.svg", alt="", width=38, height=38)
        + "</span><b>Historial</b><small>Consultar actividad</small></a>"
        "</div>"
        '<div class="appcard g2-notice"><h2>Canjes transparentes</h2>'
        '<p class="lead">Antes de confirmar un canje verás el costo, la cantidad '
        "y el estado real de la solicitud. Las operaciones se validan en el "
        "servidor y quedan en el historial.</p></div>"
    )
    return (
        _head(
            f"{BRAND.full_name} — Recompensas",
            "Resumen de saldo, misiones y canjes reales.",
            user=user,
            notifications=notifications,
            unread=unread,
            active="recompensas",
        )
        + '<main class="wrap g2-page">'
        '<div class="pagehead"><h1 class="settitle">Recompensas</h1>'
        '<p class="pagehead-sub">Tu actividad tiene recompensa, pero solo se '
        "acredita lo que el servidor puede comprobar.</p></div>"
        + body
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


def services_page(*, user: dict | None, notifications=None, unread: int = 0) -> str:
    tiles = (
        ("/herramientas", "bolt", "Herramientas", "Utilidades de la cuenta y del perfil."),
        ("/consulta", "search", "Consulta de UID", "Verifica un UID con datos reales."),
        ("/directorio", "users", "Directorio social", "Cuentas oficiales de la comunidad."),
        ("/historial", "clock", "Historial", "Solicitudes y movimientos de créditos."),
        ("/vendedores", "cart", "Tienda / API Keys", "Planes y acceso para vendedores."),
    )
    cards = "".join(
        f'<a class="g2-tile" href="{esc(href)}"><span>{chrome.icon(icon_name)}</span>'
        f"<b>{esc(label)}</b><small>{esc(desc)}</small></a>"
        for href, icon_name, label, desc in tiles
    )
    body = (
        '<div class="appcard"><h2>Servicios y herramientas</h2>'
        '<p class="lead">Los servicios existentes siguen en su sitio. Esta '
        "sección solo los reúne para que no compitan con el feed.</p></div>"
        f'<div class="g2-tile-grid">{cards}</div>'
    )
    return (
        _head(
            f"{BRAND.full_name} — Servicios",
            "Accesos secundarios a herramientas y servicios existentes.",
            user=user,
            notifications=notifications,
            unread=unread,
            active="servicios",
        )
        + '<main class="wrap g2-page">'
        '<div class="pagehead"><h1 class="settitle">Servicios</h1>'
        '<p class="pagehead-sub">Herramientas, consultas y accesos de cuenta.</p></div>'
        + body
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = [
    "explore_page",
    "missions_page",
    "notifications_page",
    "rewards_page",
    "services_page",
    "tournaments_page",
]
