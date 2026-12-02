"""Superficies de comunidad: directorio, historial propio y soporte.

Tres paginas publicas que la barra inferior y el menu lateral enlazan. Todas
comparten el armazon de ``chrome`` (una sola hoja por pagina) y siguen la regla
de honestidad del proyecto: lo que no esta medido no se pinta, y lo que requiere
sesion lo dice en vez de fingir un panel vacio.

* ``/directorio`` -- directorio de cuentas oficiales verificadas, leido de la
  base. Es el unico listado publico de personas, y solo incluye la insignia que
  un operador concedio: no hay perfiles "de ejemplo".
* ``/historial`` -- solicitudes y movimientos de credito de la propia cuenta.
  Sin sesion no hay nada que mostrar y la pagina lo explica.
* ``/soporte``   -- preguntas frecuentes y estado real del servicio.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import adsense
from . import chrome
from .brand import BRAND
from .db import User
from .galaxy_theme import CONSOLE_CSS
from .dispatch_state import (
    ACTIVE_SYSTEM,
    CONNECTED,
    CONNECTED_LINE,
    CONTROLLED_LINE,
    is_simulating,
)
from .html import esc
from .profile_page import (
    DEFAULT_AVATAR,
    avatar_svg,
    cover_svg,
    frame_shape_attr,
    frame_style,
    is_valid_avatar,
    nickname_for,
    resolve_cover,
)

#: Tope del directorio. Es una pagina publica: se acota para que no pueda
#: convertirse en un volcado completo de la tabla de cuentas.
MAX_DIRECTORY = 60


def _slot_block(html: str) -> str:
    """Keep a footer ad inside the page's normal content width."""
    return f'<div class="wrap">{html}</div>' if html else ""


def _avatar_block(user: User) -> str:
    """Avatar con su marco, igual que en el feed y el perfil."""
    frame_key = str(user.frame or "")
    frame_css = frame_style(frame_key)
    style = f' style="{frame_css}"' if frame_css else ""
    return (
        f'<span class="dcard-av"{frame_shape_attr(frame_key)}{style} '
        'aria-hidden="true">'
        + avatar_svg(str(user.avatar or ""), size=64)
        + "</span>"
    )


def verified_accounts(session: Session, *, limit: int = MAX_DIRECTORY) -> list[User]:
    """Cuentas con la insignia oficial puesta, por antiguedad.

    La insignia solo la concede un operador (ver ``social_feed.set_verified``),
    asi que esta lista no puede inventarse: si la base esta vacia, el directorio
    sale vacio y la pagina lo dice.
    """
    cap = max(1, min(int(limit), MAX_DIRECTORY))
    return list(
        session.execute(
            select(User)
            .where(User.is_verified.is_(True))
            .order_by(User.id.asc())
            .limit(cap)
        ).scalars()
    )


def directory_page(
    *,
    session: Session,
    user: dict | None = None,
    csrf: str = "",
    notifications: list[dict] | None = None,
    unread: int = 0,
    nonce: str = "",
) -> str:
    """Directorio publico de cuentas oficiales."""
    people = verified_accounts(session)
    viewer_id = int(user.get("id", 0) or 0) if user else 0

    cards = ""
    for person in people:
        name = nickname_for(
            {"display_name": person.display_name, "first_name": person.first_name}
        )
        is_private = bool(person.is_private)
        # Un perfil restringido sigue apareciendo en el directorio (la cuenta
        # existe y es oficial) pero se marca como tal y no se pinta su bio: es
        # justo el dato que su dueno quiso reservar.
        bio = "" if is_private else (person.bio or "").strip()
        meta = "Cuenta oficial"
        if person.country:
            meta += f" · {esc(person.country)}"
        if is_private:
            meta += ' · <span class="drestricted">Perfil restringido</span>'
        action = ""
        if viewer_id and person.id != viewer_id and not is_private:
            action = (
                f'<form method="post" action="/cuenta/perfil/{int(person.id)}/seguir">'
                f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
                '<button class="abtn" type="submit">Seguir</button></form>'
            )
        cards += (
            '<article class="dcard">'
            + _avatar_block(person)
            + '<div class="dcard-id">'
            f'<h3><a class="dcard-link" href="/u/{int(person.id)}">{esc(name)}</a></h3>'
            f'<p class="dcard-meta">{meta}</p>'
            + (f'<p class="dcard-bio">{esc(bio)}</p>' if bio else "")
            + "</div>"
            + action
            + "</article>"
        )

    body = (
        cards
        if cards
        else '<div class="gx-empty"><h3>El directorio esta empezando</h3>'
        "<p>Aun no hay cuentas oficiales publicadas. Apareceran aqui cuando un "
        "operador conceda la insignia; no mostramos perfiles de relleno.</p></div>"
    )

    return (
        chrome.head(
            f"{BRAND.full_name} — Directorio social",
            body_attrs=' class="gx-feed" data-noir="directorio"',
            description="Directorio de cuentas oficiales de la comunidad.",
            include_adsense=True,
        )
        + chrome.header(
            active="directorio", user=user, notifications=notifications, unread=unread
        )
        + '<main class="wrap">'
        '<div class="pagehead"><h1 class="gx-title">Directorio social</h1>'
        '<p class="pagehead-sub">Cuentas con la insignia oficial. La concede el '
        "equipo; ninguna se autoconcede el sello.</p></div>"
        '<div class="dgrid">'
        + body
        + "</div></main>"
        + _slot_block(
            adsense.slot_html("griid_directorio_footer", nonce=nonce)
        )
        + chrome.footer()
        + "</body></html>"
    )


def _movement_rows(history: list[dict]) -> str:
    if not history:
        return (
            '<li class="plit empty">Todavia no has registrado ninguna solicitud. '
            "Cuando lo hagas, su estado aparecera aqui con su medicion real.</li>"
        )
    rows = ""
    for entry in history:
        rows += (
            '<li class="plit">'
            f'<span class="plr">UID {esc(entry.get("uid", ""))}'
            f'{" · " + esc(entry.get("region", "")) if entry.get("region") else ""}</span>'
            f'<span class="pla {esc(entry.get("tone", ""))}">'
            '<span class="hdot" aria-hidden="true"></span>'
            f'{esc(entry.get("status_text", ""))}</span>'
            f'<span class="pld">{esc(entry.get("created_at", ""))}</span></li>'
        )
    return rows


def _credit_rows(ledger: list[dict]) -> str:
    if not ledger:
        return '<li class="plit empty">Sin movimientos de creditos todavia.</li>'
    rows = ""
    for entry in ledger:
        amount = int(entry.get("amount", 0))
        sign = "+" if amount >= 0 else ""
        rows += (
            '<li class="plit">'
            f'<span class="plr">{esc(entry.get("reason", ""))}</span>'
            f'<span class="pla {"ok" if amount >= 0 else "warn"}">'
            '<span class="hdot" aria-hidden="true"></span>'
            f"{sign}{amount}</span></li>"
        )
    return rows


def _history_filter(*, has_requests: bool, has_credits: bool) -> str:
    """Barra de filtrado rapido del historial, sin JavaScript.

    Son tres ``<input type="radio">`` nativos que la hoja de estilos lee con
    ``:checked``. Al ser controles reales, se recorren con las flechas del
    teclado y el lector de pantalla los anuncia; un ``role="tab"`` sobre un
    ``<div>`` no haria ninguna de las dos cosas. Los radios van antes de la barra
    porque el CSS los alcanza con ``~``.

    El estado del filtro es solo de presentacion: no toca ningun dato ni pide
    nada al servidor. Solo se ofrece la pestana de un tipo de actividad si esa
    actividad existe, para no llevar a un panel vacio.
    """
    req_tab = (
        '<label class="hftab" for="hflt-req">Solicitudes</label>'
        if has_requests
        else ""
    )
    crd_tab = (
        '<label class="hftab" for="hflt-crd">Creditos</label>' if has_credits else ""
    )
    # Con un solo tipo de actividad no hay nada que filtrar: se pinta la barra
    # igualmente para no dejar un hueco, pero con una sola pestana activa.
    cols = 1 + (1 if has_requests else 0) + (1 if has_credits else 0)
    return (
        f'<div class="hfilter" data-cols="{cols}">'
        '<input class="sr" type="radio" name="hflt" id="hflt-all" checked>'
        + ('<input class="sr" type="radio" name="hflt" id="hflt-req">' if has_requests else "")
        + ('<input class="sr" type="radio" name="hflt" id="hflt-crd">' if has_credits else "")
        + '<div class="hfbar">'
        '<span class="hfink" aria-hidden="true"></span>'
        '<label class="hftab" for="hflt-all">Todo</label>'
        + req_tab
        + crd_tab
        + "</div>"
    )


def _history_panel(*, kind: str, path: str, title: str, rows: str) -> str:
    """Panel de actividad con estetica de terminal.

    La barra superior imita la de una consola (tres luces y una ruta), pero es
    puro CSS y marcado decorativo: la ruta es el nombre real de la seccion, no
    una ruta de fichero inventada.
    """
    return (
        f'<section class="hpanel" data-kind="{esc(kind)}">'
        '<div class="hterm-bar" aria-hidden="true">'
        "<i></i><i></i><i></i>"
        f'<span class="hterm-path">{esc(path)}</span></div>'
        f'<h2 class="gx-sub">{esc(title)}</h2>'
        f'<ul class="plist">{rows}</ul></section>'
    )


def _news_rail(items: list[dict] | None) -> str:
    """Cinta de noticias en vivo. Marquesina sin JS, con la pista duplicada.

    Cada elemento es un hecho real que el backend conoce (un comunicado de la
    casa, una cuenta oficial nueva). Si no hay ninguno, la cinta no se pinta:
    una marquesina vacia girando no informa de nada. La pista se emite dos veces
    porque la animacion la desplaza al 50%: al llegar al final del primer juego
    el segundo ocupa su lugar y el bucle es continuo, sin salto.
    """
    if not items:
        return ""
    def one(item: dict) -> str:
        ic = chrome.icon(item.get("icon") or "spark")
        return (
            '<span class="nritem">'
            f'<span class="nric" aria-hidden="true">{ic}</span>'
            f'<b>{esc(item.get("title", ""))}</b> {esc(item.get("text", ""))}</span>'
        )

    track = "".join(one(i) for i in items)
    return (
        '<div class="newsrail" role="marquee" aria-label="Novedades en vivo">'
        '<span class="nrtag"><span class="nrdot" aria-hidden="true"></span>En vivo</span>'
        '<div class="nrtrack" aria-hidden="true">' + track + track + "</div>"
        "</div>"
    )


def _history_banner(*, user: dict | None, stats: dict | None) -> str:
    """Cabecera cinematografica del Historial.

    Bloque 3D de cristal con filo dorado. Las cifras que muestra salen de
    ``stats`` (hechos reales de la cuenta); si no hay datos no se inventan
    numeros: la banda se pinta sin las celdas.
    """
    cells = ""
    if stats:
        pairs = [
            ("Solicitudes", stats.get("requests")),
            ("Movimientos", stats.get("movements")),
            ("Creditos", stats.get("credits")),
            ("Seguidores", stats.get("followers")),
        ]
        cells = "".join(
            f'<span class="hcstat"><span class="k">{esc(k)}</span>'
            f'<span class="v">{int(v)}</span></span>'
            for k, v in pairs
            if v is not None
        )
    if cells:
        cells = f'<div class="hcstats">{cells}</div>'
    kicker = "Mi actividad" if user else "Actividad de la cuenta"
    return (
        '<section class="hcinema" aria-label="Historial">'
        f'<span class="hcmark" aria-hidden="true">{chrome.icon("clock")}</span>'
        f'<p class="hck">{esc(kicker)}</p>'
        "<h1>Historial<em> GRIID.online</em></h1>"
        '<p class="hcs">Solo hechos registrados: cada estado sale de una medicion '
        "real del contador, nunca de un mensaje de exito.</p>"
        + cells
        + "</section>"
    )


def history_page(
    *,
    user: dict | None = None,
    history: list[dict] | None = None,
    ledger: list[dict] | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
    stats: dict | None = None,
    news: list[dict] | None = None,
) -> str:
    """Historial de la propia cuenta: solicitudes y creditos.

    Sin sesion la pagina no inventa un historial: explica que hace falta entrar
    y ofrece el camino, que es lo honesto para una superficie que solo lee datos
    privados.
    """
    if user is None:
        inner = (
            '<div class="gx-empty"><h3>Tu historial vive en tu cuenta</h3>'
            "<p>Entra o crea una cuenta para ver tus solicitudes, su estado "
            "medido y tus movimientos de creditos. No mostramos un historial de "
            "ejemplo: seria inventado.</p>"
            '<div class="gx-actions">'
            '<a class="gx-btn" href="/cuenta">Entrar o crear cuenta</a>'
            '<a class="gx-btn gx-sec" href="/portal/consulta">Consultar por token</a>'
            "</div></div>"
        )
    else:
        has_req = bool(history)
        has_crd = bool(ledger)
        inner = (
            _history_filter(has_requests=has_req, has_credits=has_crd)
            + _history_panel(
                kind="req",
                path="solicitudes",
                title="Solicitudes registradas",
                rows=_movement_rows(history or []),
            )
            + _history_panel(
                kind="crd",
                path="creditos",
                title="Movimientos de creditos",
                rows=_credit_rows(ledger or []),
            )
        )

    return (
        chrome.head(
            f"{BRAND.full_name} — Historial",
            body_attrs=' class="gx-feed" data-noir="historial"',
            description="Tus solicitudes y movimientos de creditos.",
        )
        + chrome.header(
            active="historial", user=user, notifications=notifications, unread=unread
        )
        + '<main class="wrap">'
        + _history_banner(user=user, stats=stats)
        + _news_rail(news)
        + inner
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


#: Preguntas frecuentes. Cada respuesta dice el estado real, sin prometer
#: entregas: es la misma linea de honestidad del portal y de la portada.
_FAQ: tuple[tuple[str, str], ...] = (
    (
        "Se envian likes reales?",
        "No. Mientras no exista un proveedor autorizado, el envio real esta "
        "apagado y no se envia ningun like. Puedes registrar y seguir tu solicitud.",
    ),
    (
        "Pedis mi contrasena o un codigo?",
        "Nunca. Solo trabajamos con tu UID publico. Cualquiera que te pida la "
        "contrasena o un codigo de acceso no somos nosotros.",
    ),
    (
        "Como compruebo el estado de mi solicitud?",
        "Con el token de seguimiento que se muestra una sola vez al registrarla. "
        "Guardalo: se almacena solo como hash y no puede recuperarse.",
    ),
    (
        "Que significa la insignia oficial?",
        "Que un operador del equipo verifico la cuenta. No se puede activar "
        "desde el perfil ni comprar.",
    ),
    (
        "Como retiro mis datos?",
        "Con tu token, desde el portal de consulta. Se borran tu UID, tu region, "
        "tu IP y los resultados asociados.",
    ),
)


def support_page(
    *,
    user: dict | None = None,
    provider_available: bool = False,
    notifications: list[dict] | None = None,
    unread: int = 0,
) -> str:
    """Soporte: preguntas frecuentes y estado real del servicio."""
    if provider_available:
        state = CONNECTED + ": " + CONNECTED_LINE
    elif is_simulating():
        state = ACTIVE_SYSTEM + ": " + CONTROLLED_LINE
    else:
        state = (
            "Sin proveedor autorizado y sin entorno controlado: el envio real "
            "esta apagado."
        )
    faq = "".join(
        f'<details class="faq"><summary>{esc(q)}</summary>'
        f'<p class="gx-dim">{esc(a)}</p></details>'
        for q, a in _FAQ
    )
    return (
        chrome.head(
            f"{BRAND.full_name} — Soporte",
            body_attrs=' class="gx-feed" data-noir="soporte"',
            description="Preguntas frecuentes y estado del servicio.",
            include_adsense=True,
        )
        + chrome.header(
            active="soporte",
            user=user,
            notifications=notifications,
            unread=unread,
            right=chrome.back_chip(),
        )
        + '<main class="wrap">'
        '<div class="pagehead"><h1 class="gx-title">Soporte</h1>'
        f'<p class="pagehead-sub"><span class="hud-dot"></span> {esc(state)}</p>'
        "</div>"
        '<div class="faqlist">'
        + faq
        + "</div>"
        '<section class="hcard"><h2 class="gx-sub">Canales oficiales</h2>'
        "<p class='gx-dim'>TikTok <strong>@kevinff.98</strong> y el grupo de "
        "WhatsApp de la comunidad. No atendemos por canales que no sean estos.</p>"
        '<div class="gx-actions">'
        '<a class="gx-btn" href="/tiktok">TikTok oficial</a>'
        '<a class="gx-btn gx-sec" href="/privacidad">Privacidad</a>'
        "</div></section>"
        "</main>"
        + chrome.footer()
        + "</body></html>"
    )


def profile_tabs(
    *, posts: str, media: str, info: str, activity: str
) -> str:
    """Pestañas de perfil sin JavaScript.

    Radios nativos + ``:checked``: funcionan con teclado, con lector de pantalla
    y bajo la CSP deny-by-default. Solo hay un perfil por documento, asi que
    los ids fijos no colisionan.
    """
    return (
        '<div class="pftabs">'
        '<input class="pftabin" type="radio" name="pftab" id="pftab-posts" checked>'
        '<input class="pftabin" type="radio" name="pftab" id="pftab-media">'
        '<input class="pftabin" type="radio" name="pftab" id="pftab-info">'
        '<input class="pftabin" type="radio" name="pftab" id="pftab-activity">'
        '<div class="pftabbar" role="tablist" aria-label="Secciones del perfil">'
        '<label for="pftab-posts">Publicaciones</label>'
        '<label for="pftab-media">Media / Videos</label>'
        '<label for="pftab-info">Información</label>'
        '<label for="pftab-activity">Actividad</label>'
        "</div>"
        '<div class="pfpanes">'
        f'<section class="pfpane" id="pane-posts" role="tabpanel">{posts}</section>'
        f'<section class="pfpane" id="pane-media" role="tabpanel">{media}</section>'
        f'<section class="pfpane" id="pane-info" role="tabpanel">{info}</section>'
        f'<section class="pfpane" id="pane-activity" role="tabpanel">{activity}</section>'
        "</div></div>"
    )


def profile_media_grid(posts: list[dict]) -> str:
    """Rejilla de imágenes y clips reales del perfil, sin deformarlos."""
    items = []
    for post in posts:
        clip = str(post.get("clip_url") or "")
        image = str(post.get("media_url") or "")
        url = clip or image
        if not url:
            continue
        body = " ".join(str(post.get("body") or "").split())
        caption = body[:90] or "Publicación"
        if clip:
            inner = (
                f'<video src="{esc(clip)}" controls preload="metadata" '
                'playsinline></video>'
            )
        else:
            inner = (
                f'<img src="{esc(image)}" alt="{esc(caption)}" loading="lazy" '
                'decoding="async">'
            )
        items.append(
            f'<a class="pfmedia" href="{esc(url)}" target="_blank" rel="noopener">'
            f"{inner}<span>{esc(caption)}</span></a>"
        )
    if not items:
        return (
            '<div class="gx-empty"><h3>Todavía sin media</h3>'
            "<p>Cuando publiques una imagen o un clip, aparecerá aquí.</p></div>"
        )
    return '<div class="pfmedia-grid">' + "".join(items) + "</div>"


def profile_activity_rows(posts: list[dict]) -> str:
    """Últimas publicaciones como actividad, con su fecha real."""
    from .feed_page import _when

    if not posts:
        return (
            '<div class="gx-empty"><h3>Todavía sin actividad</h3>'
            "<p>No hay publicaciones que mostrar.</p></div>"
        )
    rows = []
    for post in posts[:8]:
        body = " ".join(str(post.get("body") or "").split()) or "Publicación"
        rows.append(
            '<div class="pfrow">'
            '<span class="pfrow-ic" aria-hidden="true">' + chrome.icon("spark") + "</span>"
            '<span class="pfrow-tx"><span class="pfrow-n">Publicación</span>'
            f'<span class="pfrow-b">{esc(body[:100])}</span></span>'
            f'<span class="pfrow-when">{esc(_when(post.get("created_at")))}</span></div>'
        )
    return '<div class="pfactivity">' + "".join(rows) + "</div>"


def profile_public_page(
    *,
    profile: dict,
    stats: dict,
    posts: list[dict],
    social: dict[int, dict],
    rank: dict | None = None,
    viewer: dict | None = None,
    is_following: bool = False,
    csrf: str = "",
    notifications: list[dict] | None = None,
    unread: int = 0,
) -> str:
    """Perfil publico de otra cuenta, estilo red social.

    Es la cara que faltaba: hasta ahora solo existia el panel privado
    (``/cuenta/perfil``) y el directorio, cuyas tarjetas no llevaban a ninguna
    parte. Aqui se ven la identidad, las metricas reales del grafo y las
    publicaciones que la persona difundio.

    El rango de actividad se pinta **aqui y no en el feed**: es un dato de
    contexto, y repetirlo bajo cada publicacion ensuciaba la lista sin aportar
    nada en el momento de leer. Quien quiera saber el rango de alguien entra a
    su perfil, que es donde ese dato importa.

    Reglas que respeta:

    * **Metricas medidas o cero.** Seguidores, siguiendo y publicaciones salen
      del grafo y de las filas reales; no se rellena con cifras de ejemplo.
    * **Correo nunca.** El nombre publico sale de ``nickname_for``, que jamas
      usa la direccion completa.
    * **Seguir es una escritura.** El boton solo aparece con sesion y va con
      CSRF; sin ella se invita a entrar en vez de fingir un boton inerte.
    """
    from .feed_page import _post_card  # import diferido: feed_page importa aqui

    nick = nickname_for(profile)
    handle = str(profile.get("handle", "") or "")
    bio = str(profile.get("bio", "") or "").strip()
    avatar_key = str(profile.get("avatar", "") or "")
    frame_key = str(profile.get("frame", "") or "")
    cover_key = str(profile.get("cover", "") or "")

    frame_css = frame_style(frame_key)
    frame_attr = f' style="{frame_css}"' if frame_css else ""
    frame_shape = frame_shape_attr(frame_key)
    # Sin avatar elegido se cae al paquete oficial (el primero de la coleccion),
    # no a unas iniciales: el perfil siempre muestra un personaje de la casa.
    if not is_valid_avatar(avatar_key):
        avatar_key = DEFAULT_AVATAR
    avatar_html = avatar_svg(avatar_key, size=96)

    verified = ""
    if profile.get("is_verified"):
        from .feed_page import verified_badge

        verified = ' <span class="gx-verified-inline">' + verified_badge(size=26) + "</span>"

    # El rango solo se pinta si viene resuelto: sin el no hay medalla, que es
    # mejor que una vacia.
    rank_badge = ""
    if rank and rank.get("label"):
        color = str(rank.get("color") or "#e6c169")
        label = str(rank["label"])
        rank_badge = (
            f'<span class="gx-rankbadge pf-rank" role="img" '
            f'style="--rc:{esc(color)}" aria-label="Rango {esc(label)}" '
            f'title="Rango {esc(label)}">'
            '<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true">'
            '<path d="M12 2.6l2.6 1.7 3.1-.1 1 3 2.6 1.7-.9 3 .9 3-2.6 1.7-1 3'
            '-3.1-.1L12 21.4l-2.6-1.7-3.1.1-1-3L2.7 15l.9-3-.9-3 2.6-1.7 1-3 3.1.1L12 2.6Z" '
            'fill="currentColor"/></svg>'
            f"<span>{esc(label)}</span></span>"
        )

    if viewer is None:
        follow = (
            '<a class="gx-btn" href="/cuenta">Entrar</a>'
            '<a class="gx-btn gx-sec" href="/directorio">Ver directorio</a>'
        )
    elif int(viewer.get("id", 0)) == int(profile.get("id", 0)):
        follow = (
            '<a class="gx-btn gx-sec" href="/cuenta/perfil">Editar mi perfil</a>'
            '<a class="gx-btn" href="/comunidad?compose=1">Crear publicación</a>'
        )
    elif is_following:
        follow = (
            f'<form method="post" action="/cuenta/perfil/{int(profile["id"])}/dejar-de-seguir">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            '<button class="gx-btn gx-sec" type="submit">Siguiendo</button></form>'
        )
    else:
        follow = (
            f'<form method="post" action="/cuenta/perfil/{int(profile["id"])}/seguir">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            '<button class="gx-btn" type="submit">Seguir</button></form>'
        )

    cards = "".join(
        _post_card(
            p,
            can_delete=False,
            social=social.get(int(p["id"])),
            csrf=csrf,
            can_interact=viewer is not None,
            # En el perfil publico el boton de seguir de cada tarjeta seria
            # redundante: el boton grande de la cabecera ya gobierna esta
            # relacion. Se pasa solo el estado, sin pintarlo por publicacion.
            follow_target=None,
        )
        for p in posts
    )
    if not cards:
        cards = (
            '<div class="gx-empty"><h3>Todavia sin publicaciones</h3>'
            "<p>Esta cuenta no ha difundido nada al feed. No rellenamos el hueco "
            "con contenido de ejemplo.</p></div>"
        )

    info = (
        '<div class="pfinfo">'
        f'<div class="pfinfo-row"><span class="pfinfo-k">Nombre público</span>'
        f'<span class="pfinfo-v">{esc(nick)}</span></div>'
        + (
            f'<div class="pfinfo-row"><span class="pfinfo-k">Usuario</span>'
            f'<span class="pfinfo-v">@{esc(handle)}</span></div>'
            if handle
            else ""
        )
        + (
            f'<div class="pfinfo-row"><span class="pfinfo-k">Rango</span>'
            f'<span class="pfinfo-v">{esc(str(rank.get("label") or ""))}</span></div>'
            if rank and rank.get("label")
            else ""
        )
        + f'<div class="pfinfo-row"><span class="pfinfo-k">Publicaciones</span>'
        f'<span class="pfinfo-v">{int(stats.get("posts", 0))}</span></div>'
        f'<div class="pfinfo-row"><span class="pfinfo-k">Seguidores</span>'
        f'<span class="pfinfo-v">{int(stats.get("followers", 0))}</span></div>'
        f'<div class="pfinfo-row"><span class="pfinfo-k">Siguiendo</span>'
        f'<span class="pfinfo-v">{int(stats.get("following", 0))}</span></div>'
        f'<div class="pfinfo-row"><span class="pfinfo-k">Me gusta</span>'
        f'<span class="pfinfo-v">{int(stats.get("likes", 0))}</span></div>'
        + (
            f'<div class="pfinfo-row"><span class="pfinfo-k">Bio</span>'
            f'<span class="pfinfo-v">{esc(bio)}</span></div>'
            if bio
            else ""
        )
        + "</div>"
    )
    tabs = profile_tabs(
        posts=f'<div class="gx-posts">{cards}</div>',
        media=profile_media_grid(posts),
        info=info,
        activity=profile_activity_rows(posts),
    )

    return (
        chrome.head(
            f"{BRAND.full_name} — {nick}",
            body_attrs=' class="gx-feed profile-standalone" data-noir="perfiles"',
            description=f"Perfil publico de {nick} en la comunidad.",
            extra_css=CONSOLE_CSS,
            include_adsense=True,
        )
        + chrome.header(
            active="perfiles",
            user=viewer,
            notifications=notifications,
            unread=unread,
            right=chrome.back_chip(),
        )
        + '<main class="wrap pfw">'
        + '<section class="pfhero">'
        + f'<div class="pfcover">{cover_svg(cover_key)}'
        '<span class="pfcover-veil" aria-hidden="true"></span>'
        f'<span class="pfcover-tag">{esc(resolve_cover(cover_key).label)}</span></div>'
        + '<div class="pfid">'
        + f'<span class="pfav"{frame_shape}{frame_attr}>{avatar_html}</span>'
        + '<div class="pfwho">'
        + f'<h1 class="pfname">{esc(nick)}{verified}</h1>'
        + (f'<p class="pfhandle">@{esc(handle)}</p>' if handle else "")
        + (f'<div class="pfrank">{rank_badge}</div>' if rank_badge else "")
        + "</div></div>"
        + (f'<p class="pfbio">{esc(bio)}</p>' if bio else "")
        + '<div class="pfstats">'
        + f'<div class="pstat"><span class="pk">Publicaciones</span>'
        f'<span class="pv">{int(stats.get("posts", 0))}</span></div>'
        + f'<div class="pstat"><span class="pk">Seguidores</span>'
        f'<span class="pv">{int(stats.get("followers", 0))}</span></div>'
        + f'<div class="pstat"><span class="pk">Siguiendo</span>'
        f'<span class="pv">{int(stats.get("following", 0))}</span></div>'
        + f'<div class="pstat"><span class="pk">Likes</span>'
        f'<span class="pv gold">{int(stats.get("likes", 0))}</span></div>'
        + "</div>"
        + f'<div class="pfactions">{follow}</div>'
        + "</section>"
        + '<section class="pcard">' + tabs + "</section>"
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


def profile_restricted_page(
    *,
    profile: dict,
    viewer: dict | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
) -> str:
    """Aviso de perfil restringido, estilo Facebook.

    Se muestra en lugar de la ficha cuando su dueno la restringio. No inventa
    nada del perfil: ensena solo el nombre publico y el avatar (que ya eran
    visibles en el directorio) y explica por que el resto esta oculto. Ofrece
    volver al directorio o entrar, para que la pantalla no sea un callejon sin
    salida.
    """
    nick = nickname_for(profile)
    avatar_key = str(profile.get("avatar", "") or "")
    frame_key = str(profile.get("frame", "") or "")
    if not is_valid_avatar(avatar_key):
        avatar_key = DEFAULT_AVATAR
    frame_css = frame_style(frame_key)
    frame_attr = f' style="{frame_css}"' if frame_css else ""
    frame_shape = frame_shape_attr(frame_key)

    if viewer is None:
        cta = (
            '<a class="gx-btn" href="/cuenta">Entrar y seguir</a>'
            '<a class="gx-btn gx-sec" href="/directorio">Ver el directorio</a>'
        )
    else:
        cta = '<a class="gx-btn" href="/directorio">Ver el directorio</a>'

    return (
        chrome.head(
            f"{BRAND.full_name} — Perfil restringido",
            body_attrs=' class="gx-feed" data-noir="perfiles"',
            description="Este perfil esta restringido por su dueno.",
        )
        + chrome.header(
            active="perfiles",
            user=viewer,
            notifications=notifications,
            unread=unread,
            right=chrome.back_chip(),
        )
        + '<main class="wrap pfw">'
        + '<section class="pfhero pflock">'
        + '<div class="pflock-veil" aria-hidden="true">'
        + '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="4" y="10.5" width="16" height="10" rx="2.5"/>'
        '<path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>'
        '<circle cx="12" cy="15.5" r="1.3"/></svg>'
        + "</div>"
        + '<div class="pfid">'
        + f'<span class="pfav"{frame_shape}{frame_attr}>{avatar_svg(avatar_key, size=96)}</span>'
        + '<div class="pfwho">'
        + f'<h1 class="pfname">{esc(nick)}'
        + '<span class="pfhandle">perfil restringido</span></h1>'
        + "</div></div>"
        + '<p class="pfbio">Esta persona ha restringido su perfil. Su ficha, sus '
        "estadisticas y sus publicaciones solo las ve ella. No mostramos nada en su "
        "lugar: preferimos un aviso honesto a una version recortada que confunda."
        "</p>"
        + f'<div class="pfactions">{cta}</div>'
        + "</section>"
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = [
    "MAX_DIRECTORY",
    "directory_page",
    "history_page",
    "profile_public_page",
    "profile_restricted_page",
    "support_page",
    "verified_accounts",
]
