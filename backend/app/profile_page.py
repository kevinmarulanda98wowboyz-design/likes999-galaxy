"""Pagina "Mi perfil" (M88): la identidad de la cuenta dentro de la web.

Que resuelve
------------
La cuenta de usuario ya existia (M86) para la economia de creditos, pero no
tenia una cara: al entrar solo se veia el saldo y el historial. Esta pagina
reune, en un solo sitio, lo que el usuario reconoce como suyo: quien es, desde
cuando, que ha hecho y que puede cambiar.

Decisiones
----------
* **El avatar es una clave, no un fichero.** Se elige de una coleccion dibujada
  en SVG dentro del tema. No hay subida de imagenes: subir ficheros exigiria
  almacenamiento persistente, validacion de contenido y una superficie de abuso
  que este despliegue (FS efimero en Render) no puede sostener. La clave se
  guarda en ``users.avatar`` y se valida contra la coleccion antes de escribir.
* **Nada se inventa.** Los numeros salen del usuario y de su libro de creditos.
  Cuando un dato no existe (por ejemplo un perfil que nunca se ha usado) se
  dice, en lugar de rellenarlo con una cifra decorativa.
* **Sin script obligatorio.** El cambio de avatar y el cierre de sesion son
  formularios POST normales, con CSRF. La pagina funciona sin JavaScript.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from . import chrome
from .html import esc
from .plans import PLANS

#: Longitud de la clave de avatar aceptada. Corta a proposito: es un nombre de
#: una coleccion cerrada, no texto libre que el usuario escriba.
MAX_AVATAR_KEY = 32


@dataclass(frozen=True)
class Avatar:
    """Un avatar de la coleccion: clave, etiqueta y dos colores del degradado."""

    key: str
    label: str
    c1: str
    c2: str
    #: Motivo interior, dibujado sobre el degradado.
    glyph: str


#: Coleccion de avatares. Trazos minimalistas de un solo color sobre un
#: degradado propio: legibles a 34 px y sin depender de ningun fichero externo.
AVATARS: tuple[Avatar, ...] = (
    Avatar(
        "nova",
        "Nova",
        "#5FB0FF",
        "#2A6BC4",
        '<path d="M32 16l3.6 8.4L44 28l-8.4 3.6L32 40l-3.6-8.4L20 28l8.4-3.6L32 16Z" '
        'fill="#fff" fill-opacity=".92"/>',
    ),
    Avatar(
        "pulse",
        "Pulse",
        "#FF6B8A",
        "#B93B5B",
        '<path d="M16 32h7l4-9 6 18 5-13 3 4h7" fill="none" stroke="#fff" '
        'stroke-opacity=".92" stroke-width="2.6" stroke-linecap="round" '
        'stroke-linejoin="round"/>',
    ),
    Avatar(
        "vex",
        "Vex",
        "#4FD1A5",
        "#2A8C6C",
        '<path d="M20 20h24L32 44 20 20Z" fill="#fff" fill-opacity=".9"/>'
        '<path d="M26 26h12l-6 12-6-12Z" fill="#0d1115" fill-opacity=".55"/>',
    ),
    Avatar(
        "orion",
        "Orion",
        "#FFC94D",
        "#B8862A",
        '<circle cx="32" cy="32" r="12" fill="none" stroke="#fff" '
        'stroke-opacity=".92" stroke-width="2.6"/>'
        '<circle cx="32" cy="32" r="4.5" fill="#fff" fill-opacity=".92"/>',
    ),
    Avatar(
        "flux",
        "Flux",
        "#B58CFF",
        "#6C43C9",
        '<path d="M22 18h14l-5 12h10L28 46l4-14H22l6-14Z" fill="#fff" '
        'fill-opacity=".92"/>',
    ),
    Avatar(
        "kilo",
        "Kilo",
        "#FF9F5A",
        "#C2622A",
        '<path d="M22 42V24l10-8 10 8v18H22Z" fill="#fff" fill-opacity=".9"/>'
        '<path d="M29 42V32h6v10h-6Z" fill="#0d1115" fill-opacity=".5"/>',
    ),
)

_BY_KEY = {a.key: a for a in AVATARS}

#: Avatar por defecto cuando la cuenta no ha elegido ninguno.
DEFAULT_AVATAR = AVATARS[0].key


def _num(value: int) -> str:
    """Miles con punto, como se escribe en espanol: ``1500`` -> ``1.500``."""
    return f"{value:,}".replace(",", ".")


def is_valid_avatar(key: str) -> bool:
    """True si la clave pertenece a la coleccion. Unico guardia de escritura."""
    return key in _BY_KEY


def resolve_avatar(key: str) -> Avatar:
    """Avatar de ``key``, o el de por defecto si la clave no existe.

    Una clave desconocida se resuelve en vez de fallar: una base editada a mano
    no debe romper la pagina, y el avatar es decorativo, no un dato de negocio.
    """
    return _BY_KEY.get(key, _BY_KEY[DEFAULT_AVATAR])


def avatar_svg(key: str, *, size: int = 44) -> str:
    """Dibuja un avatar de la coleccion, autocontenido y sin peticion."""
    a = resolve_avatar(key)
    gid = f"avg-{a.key}"
    return (
        f'<svg class="avsvg" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'aria-hidden="true"><defs><linearGradient id="{gid}" x1="0" y1="0" '
        f'x2="1" y2="1"><stop offset="0" stop-color="{a.c1}"/>'
        f'<stop offset="1" stop-color="{a.c2}"/></linearGradient></defs>'
        f'<rect width="64" height="64" rx="20" fill="url(#{gid})"/>'
        f"{a.glyph}</svg>"
    )


def _fmt_date(value: object) -> str:
    """Fecha legible, o cadena vacia si el dato no existe.

    No se rellena con la fecha de hoy: una antiguedad inventada seria peor que
    un hueco, porque el usuario la leeria como un hecho de su cuenta.
    """
    if not value:
        return ""
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str(value)
    return parsed.strftime("%d/%m/%Y")


def _days_since(value: object) -> int | None:
    """Dias completos desde una fecha ISO, o ``None`` si no hay fecha usable."""
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    delta = dt.datetime.now(dt.timezone.utc) - parsed
    return max(0, delta.days)


#: Escalones de progresion. El nivel se calcula con movimientos reales del libro
#: de creditos, no con una cifra decorativa: si el usuario no ha movido nada,
#: esta en el primer escalon y la barra lo dice.
_LEVELS: tuple[tuple[int, str], ...] = (
    (0, "Recluta"),
    (3, "Explorador"),
    (8, "Veterano"),
    (20, "Comandante"),
    (45, "Leyenda"),
)


def _level_for(movements: int) -> tuple[int, str, int, int]:
    """Devuelve ``(indice, nombre, actual, siguiente)`` del escalon alcanzado."""
    idx = 0
    for i, (need, _) in enumerate(_LEVELS):
        if movements >= need:
            idx = i
    name = _LEVELS[idx][1]
    current = _LEVELS[idx][0]
    nxt = _LEVELS[idx + 1][0] if idx + 1 < len(_LEVELS) else current
    return idx, name, current, nxt


def _level_card(movements: int, *, days: int | None) -> str:
    """Progresion de la cuenta, con la barra del escalon en curso."""
    idx, name, current, nxt = _level_for(movements)
    top = idx + 1 >= len(_LEVELS)
    if top:
        pct, hint = 100, "Escalon maximo alcanzado."
    else:
        span = max(1, nxt - current)
        pct = min(100, int(round((movements - current) * 100 / span)))
        hint = f"Faltan {nxt - movements} movimientos para el siguiente nivel."
    since = f"{days} dias en Galaxy" if days is not None else "Cuenta nueva"
    return (
        '<section class="pcard"><div class="phead"><h2>Nivel Galaxy</h2>'
        f'<span class="ptag">{esc(name)}</span></div>'
        f'<div class="pbar" role="progressbar" aria-valuenow="{pct}" '
        f'aria-valuemin="0" aria-valuemax="100" aria-label="Progreso de nivel">'
        f'<span style="width:{pct}%"></span></div>'
        f'<p class="pdim" style="margin:8px 0 0">{esc(hint)} · {esc(since)}</p>'
        "</section>"
    )


def _plan_card(*, can_send: bool, reason: str, remaining: str) -> str:
    """Estado del plan: hoy todas las cuentas de la web son gratuitas.

    No se inventa una membresia activa. ``users`` no guarda ninguna suscripcion
    ni compra, asi que el plan real de una cuenta es el gratuito, con sus
    limites publicados; los planes VIP se muestran como lo que son, la via de
    pago, y el enlace lleva a ``/planes``.
    """
    free = ("gift", "Bono de bienvenida", "20 creditos al registrarte")
    free2 = ("clock", "Envio gratuito", "1 cada hora, con tope diario")
    free3 = ("chart", "Consultas UID", "Limitadas por dia en el plan gratis")
    rows = "".join(
        f'<div class="prow"><span class="pk" style="display:flex;align-items:center;'
        f'gap:8px">{chrome.icon(icon)}{esc(label)}</span>'
        f'<span class="pval">{esc(value)}</span></div>'
        for icon, label, value in (free, free2, free3)
    )
    state = "Envio disponible" if can_send else esc(reason)
    if remaining:
        state = f"{state} · {esc(remaining)}"
    tiers = "".join(
        f'<a class="ptier" href="/planes"><b>{esc(p.name)}</b>'
        f"<span>${p.price_usd}</span>"
        f'<i>{_num(p.likes_per_day)} likes/dia</i></a>'
        for p in PLANS
    )
    return (
        '<section class="pcard"><div class="phead"><h2>Tu plan</h2>'
        '<span class="ptag free">Gratis</span></div>'
        f'<div class="ptable">{rows}</div>'
        f'<p class="pdim" style="margin:10px 0 8px">{state}</p>'
        '<p class="pdim" style="margin:0 0 8px">Sube a VIP cuando quieras: los '
        "planes se pagan por separado y no cambian tu saldo de creditos.</p>"
        f'<div class="ptiers">{tiers}</div></section>'
    )


def describe_send_state(can_send: bool, reason: str, remaining: int) -> str:
    """Frase de estado del envio, con el mismo vocabulario que el panel.

    Se centraliza aqui para que ``/cuenta/perfil`` y ``/cuenta`` no puedan describir el
    mismo cooldown con dos textos distintos.
    """
    if can_send:
        return "Envio gratuito disponible ahora mismo."
    if reason == "cooldown_activo":
        mins = max(1, remaining // 60)
        return f"Cooldown activo: vuelve en unos {mins} min."
    if reason == "limite_diario":
        return "Limite diario de envios alcanzado."
    if reason == "creditos_insuficientes":
        return "Sin creditos suficientes para el proximo envio."
    return "Envio no disponible en este momento."


def _stat(label: str, value: str, *, tone: str = "") -> str:
    cls = f"pv {tone}" if tone else "pv"
    return (
        f'<div class="pstat"><span class="pk">{esc(label)}</span>'
        f'<span class="{cls}">{esc(value)}</span></div>'
    )


def _avatar_picker(current: str, *, csrf: str) -> str:
    """Rejilla de avatares. Cada uno es un boton POST que guarda su clave."""
    cells = []
    for a in AVATARS:
        on = " on" if a.key == current else ""
        cells.append(
            f'<form method="post" action="/cuenta/perfil/avatar" class="avcell{on}">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<input type="hidden" name="avatar" value="{esc(a.key)}">'
            f'<button type="submit" title="{esc(a.label)}" '
            f'aria-label="Elegir avatar {esc(a.label)}"'
            f'{" aria-current=\"true\"" if on else ""}>'
            f"{avatar_svg(a.key, size=44)}"
            f'<span class="avnm">{esc(a.label)}</span></button></form>'
        )
    return (
        '<section class="pcard"><div class="phead"><h2>Tu avatar</h2>'
        '<span class="ptag">6 estilos</span></div>'
        '<p class="pdim">Elige como quieres aparecer. Se guarda en tu cuenta al '
        "instante.</p>"
        f'<div class="avg grid">{ "".join(cells) }</div></section>'
    )


def _info_card(user: dict, *, balance: int, movements: int) -> str:
    """Ficha de identidad: correo, alta, ultimo acceso y actividad."""
    email = str(user.get("email", ""))
    created = _fmt_date(user.get("created_at"))
    last_login = _fmt_date(user.get("last_login_at"))
    rows = [
        ("Correo", email),
        ("Miembro desde", created or "Sin registro"),
        ("Ultimo acceso", last_login or "Primera sesion"),
        ("Movimientos", str(movements)),
    ]
    body = "".join(
        f'<div class="prow"><span class="pk">{esc(k)}</span>'
        f'<span class="pval">{esc(v)}</span></div>'
        for k, v in rows
    )
    return (
        '<section class="pcard"><div class="phead"><h2>Tu cuenta</h2>'
        f'<span class="ptag">{esc(str(balance))} creditos</span></div>'
        f'<div class="ptable">{body}</div></section>'
    )


def _actions(*, csrf: str) -> str:
    """Accesos rapidos a lo que el usuario puede hacer con su cuenta."""
    links = (
        ("crown", "Planes VIP", "/planes"),
        ("chart", "Consultar un UID", "/consulta"),
        ("cart", "Tienda / API", "/vendedores"),
        ("shield", "Privacidad", "/privacidad"),
    )
    cells = "".join(
        f'<a class="pact" href="{esc(href)}">'
        f'<span class="pic" aria-hidden="true">{chrome.icon(icon)}</span>'
        f"<span>{esc(label)}</span></a>"
        for icon, label, href in links
    )
    return (
        '<section class="pcard"><div class="phead"><h2>Accesos</h2></div>'
        f'<div class="pacts">{cells}</div></section>'
    )


def _logout(csrf: str) -> str:
    return (
        '<section class="pcard pout"><div class="phead"><h2>Sesion</h2></div>'
        '<p class="pdim">Cerrar la sesion borra la cookie de esta cuenta en este '
        "navegador. Tu saldo y tu historial se conservan.</p>"
        '<form method="post" action="/cuenta/salir">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<button class="pbtn danger" type="submit">'
        + chrome.icon("logout")
        + "Salir de la seccion</button></form></section>"
    )


def profile_page(
    *,
    csrf: str,
    user: dict,
    balance: int,
    movements: int,
    ledger: list[dict],
    can_send: bool = True,
    reason: str = "",
    remaining: str = "",
    message: str = "",
    message_kind: str = "",
) -> str:
    """Render de ``/cuenta/perfil``. Requiere sesion: el llamante ya la ha verificado."""
    current = str(user.get("avatar", "")) or DEFAULT_AVATAR
    avatar = resolve_avatar(current)
    nick = str(user.get("email", "")).split("@")[0].upper()
    days = _days_since(user.get("created_at"))

    recent = ""
    for entry in ledger[:6]:
        amount = int(entry.get("amount", 0))
        sign = "+" if amount >= 0 else ""
        recent += (
            '<li class="plit">'
            f'<span class="plr">{esc(entry.get("reason", ""))}</span>'
            f'<span class="pla {"ok" if amount >= 0 else "warn"}">'
            f"{sign}{amount}</span></li>"
        )
    if not recent:
        recent = (
            '<li class="plit empty">Sin movimientos todavia. Gana monedas para '
            "empezar.</li>"
        )

    notice = (
        f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    )

    return (
        chrome.head(
            "LIKES999 GALAXY — Mi perfil",
            description="Tu perfil en LIKES999 GALAXY: identidad, actividad y ajustes.",
        )
        + chrome.header(active="cuenta")
        + '<div class="wrap" style="max-width:680px">'
        + notice
        # Cabecera de identidad
        + '<section class="phero">'
        + f'<div class="pav">{avatar_svg(current, size=76)}</div>'
        + '<div class="pwho"><div class="pkick">Tu perfil</div>'
        + f'<h1 class="ptitle">{esc(nick)}</h1>'
        + f'<p class="psub">{esc(avatar.label)} · {esc(str(balance))} creditos</p>'
        + "</div></section>"
        + '<div class="pstats">'
        + _stat("Creditos", str(balance), tone="gold")
        + _stat("Movimientos", str(movements))
        + _stat("Alta", _fmt_date(user.get("created_at")) or "—")
        + "</div>"
        + _avatar_picker(current, csrf=csrf)
        + _plan_card(can_send=can_send, reason=reason, remaining=remaining)
        + _level_card(movements, days=days)
        + _info_card(user, balance=balance, movements=movements)
        + '<section class="pcard"><div class="phead"><h2>Actividad reciente</h2>'
        '<a class="plink" href="/cuenta">Ver todo</a></div>'
        f'<ul class="plist">{recent}</ul></section>'
        + _actions(csrf=csrf)
        + _logout(csrf)
        + "</div>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = [
    "AVATARS",
    "DEFAULT_AVATAR",
    "avatar_svg",
    "is_valid_avatar",
    "profile_page",
    "resolve_avatar",
]
