"""Superficies de comunidad: directorio, historial propio y soporte.

Tres paginas publicas que la barra inferior y el menu lateral enlazan. Todas
comparten el armazon de ``chrome`` (una sola hoja por pagina) y siguen la regla
de honestidad del proyecto: lo que no esta medido no se pinta, y lo que requiere
sesion lo dice en vez de fingir un panel vacio.

* ``/perfiles``  -- directorio de cuentas oficiales verificadas, leido de la
  base. Es el unico listado publico de personas, y solo incluye la insignia que
  un operador concedio: no hay perfiles "de ejemplo".
* ``/historial`` -- solicitudes y movimientos de credito de la propia cuenta.
  Sin sesion no hay nada que mostrar y la pagina lo explica.
* ``/soporte``   -- preguntas frecuentes y estado real del servicio.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import chrome
from .brand import BRAND
from .db import User
from .html import esc
from .profile_page import (
    DEFAULT_AVATAR,
    _stat,
    avatar_svg,
    cover_svg,
    frame_style,
    is_valid_avatar,
    nickname_for,
)

#: Tope del directorio. Es una pagina publica: se acota para que no pueda
#: convertirse en un volcado completo de la tabla de cuentas.
MAX_DIRECTORY = 60


def _avatar_block(user: User) -> str:
    """Avatar con su marco, igual que en el feed y el perfil."""
    frame_css = frame_style(str(user.frame or ""))
    style = f' style="{frame_css}"' if frame_css else ""
    return (
        f'<span class="dcard-av"{style} aria-hidden="true">'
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
) -> str:
    """Directorio publico de cuentas oficiales."""
    people = verified_accounts(session)
    viewer_id = int(user.get("id", 0) or 0) if user else 0

    cards = ""
    for person in people:
        name = nickname_for(
            {"display_name": person.display_name, "first_name": person.first_name}
        )
        bio = (person.bio or "").strip()
        meta = "Cuenta oficial"
        if person.country:
            meta += f" · {esc(person.country)}"
        action = ""
        if viewer_id and person.id != viewer_id:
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
            f"{BRAND.full_name} — Perfiles",
            body_attrs=' class="gx-feed"',
            description="Directorio de cuentas oficiales de la comunidad.",
        )
        + chrome.header(
            active="perfiles", user=user, notifications=notifications, unread=unread
        )
        + '<main class="wrap">'
        '<h1 class="gx-title">Perfiles oficiales</h1>'
        '<p class="gx-sub">Cuentas con la insignia oficial. La concede el equipo; '
        "ninguna se autoconcede el sello.</p>"
        '<div class="dgrid">'
        + body
        + "</div></main>"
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
            f"{sign}{amount}</span></li>"
        )
    return rows


def history_page(
    *,
    user: dict | None = None,
    history: list[dict] | None = None,
    ledger: list[dict] | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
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
        inner = (
            '<section class="hcard"><h2 class="gx-sub">Solicitudes registradas</h2>'
            f'<ul class="plist">{_movement_rows(history or [])}</ul></section>'
            '<section class="hcard"><h2 class="gx-sub">Movimientos de creditos</h2>'
            f'<ul class="plist">{_credit_rows(ledger or [])}</ul></section>'
        )

    return (
        chrome.head(
            f"{BRAND.full_name} — Historial",
            body_attrs=' class="gx-feed"',
            description="Tus solicitudes y movimientos de creditos.",
        )
        + chrome.header(
            active="historial", user=user, notifications=notifications, unread=unread
        )
        + '<main class="wrap">'
        '<h1 class="gx-title">Historial</h1>'
        '<p class="gx-sub">Solo hechos registrados: cada estado sale de una '
        "medicion real del contador, nunca de un mensaje de exito.</p>"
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
        "No. Mientras no exista un proveedor autorizado, el despacho esta "
        "cerrado y no se envia nada. Puedes registrar y seguir tu solicitud.",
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
    state = (
        "Hay un proveedor autorizado y operativo."
        if provider_available
        else "Sin proveedor autorizado: el envio real esta deshabilitado."
    )
    faq = "".join(
        f'<details class="faq"><summary>{esc(q)}</summary>'
        f'<p class="gx-dim">{esc(a)}</p></details>'
        for q, a in _FAQ
    )
    return (
        chrome.head(
            f"{BRAND.full_name} — Soporte",
            body_attrs=' class="gx-feed"',
            description="Preguntas frecuentes y estado del servicio.",
        )
        + chrome.header(
            active="soporte", user=user, notifications=notifications, unread=unread
        )
        + '<main class="wrap">'
        '<h1 class="gx-title">Soporte</h1>'
        f'<p class="gx-sub"><span class="hud-dot"></span> {esc(state)}</p>'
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
    # Sin avatar elegido se cae al paquete oficial (el primero de la coleccion),
    # no a unas iniciales: el perfil siempre muestra un personaje de la casa.
    if not is_valid_avatar(avatar_key):
        avatar_key = DEFAULT_AVATAR
    avatar_html = avatar_svg(avatar_key, size=96)

    verified = ""
    if profile.get("is_verified"):
        from .feed_page import verified_badge

        verified = ' <span class="gx-verified-inline">' + verified_badge(size=22) + "</span>"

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
            '<a class="gx-btn" href="/cuenta">Entrar para seguir</a>'
        )
    elif int(viewer.get("id", 0)) == int(profile.get("id", 0)):
        follow = '<a class="gx-btn gx-sec" href="/cuenta/perfil">Editar mi perfil</a>'
    elif is_following:
        follow = (
            f'<form method="post" action="/cuenta/perfil/{int(profile["id"])}/dejar-de-seguir">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            '<button class="gx-btn gx-sec" type="submit">Dejar de seguir</button></form>'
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

    return (
        chrome.head(
            f"{BRAND.full_name} — {nick}",
            body_attrs=' class="gx-feed"',
            description=f"Perfil publico de {nick} en la comunidad.",
        )
        + chrome.header(
            active="perfiles", user=viewer, notifications=notifications, unread=unread
        )
        + '<main class="wrap">'
        + '<section class="pfhero">'
        + f'<div class="pfcover">{cover_svg(cover_key)}'
        '<span class="pfcover-veil" aria-hidden="true"></span></div>'
        + '<div class="pfid">'
        + f'<span class="pfav"{frame_attr}>{avatar_html}</span>'
        + '<div class="pfwho">'
        + f'<h1 class="pfname">{esc(nick)}{verified}'
        + (f'<span class="pfhandle">@{esc(handle)}</span>' if handle else "")
        + "</h1>"
        + (f'<div class="pfrank">{rank_badge}</div>' if rank_badge else "")
        + "</div></div>"
        + (f'<p class="pfbio">{esc(bio)}</p>' if bio else "")
        + '<div class="pfsocial">'
        + _stat("Publicaciones", str(int(stats.get("posts", 0))))
        + _stat("Seguidores", str(int(stats.get("followers", 0))))
        + _stat("Siguiendo", str(int(stats.get("following", 0))))
        + _stat("Me gusta", str(int(stats.get("likes", 0))), tone="gold")
        + "</div>"
        + f'<div class="pfactions">{follow}</div>'
        + "</section>"
        + '<h2 class="gx-sub">Publicaciones</h2>'
        + f'<div class="gx-posts">{cards}</div>'
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = [
    "MAX_DIRECTORY",
    "directory_page",
    "history_page",
    "profile_public_page",
    "support_page",
    "verified_accounts",
]
