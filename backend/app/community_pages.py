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
from .profile_page import avatar_svg, frame_style, nickname_for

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
            f'<h3>{esc(name)}</h3>'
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


__all__ = [
    "MAX_DIRECTORY",
    "directory_page",
    "history_page",
    "support_page",
    "verified_accounts",
]
