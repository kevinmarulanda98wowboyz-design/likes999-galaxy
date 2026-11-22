"""Sesiones y dispositivos de la cuenta (M96).

Que muestra y que **no** muestra
--------------------------------
Muestra la sesion abierta en este navegador: cuando caduca y un boton para
cerrarla. No muestra una lista de "dispositivos conectados" porque la sesion de
GRIID es un token firmado sin estado: el servidor puede verificar y revocar un
token, pero no tiene un registro de en que dispositivo se emitio, ni una IP, ni
un agente de usuario. Inventar esa lista (con nombres de ciudad, iconos de movil
y fechas) seria el dato fabricado que el resto del proyecto prohibe.

Lo que si se puede hacer, y se ofrece, es cerrar la sesion en este navegador. El
token se revoca en la tabla compartida, asi que la cookie deja de valer en todos
los procesos, no solo en el que atendio el cierre.

Cuando exista mas de un dispositivo de verdad (con un registro de sesiones por
dispositivo en la base) esta pantalla podra listarlos. Mientras tanto dice la
verdad sobre lo que hay.
"""

from __future__ import annotations

import datetime as dt

from . import chrome
from .html import esc


def _fmt_epoch(moment: int | None) -> str:
    """Fecha legible (UTC) de un epoch, o un guion si no lo hay."""
    if not moment:
        return "—"
    stamp = dt.datetime.fromtimestamp(int(moment), dt.timezone.utc)
    return stamp.strftime("%d/%m/%Y %H:%M UTC")


def sessions_page(
    *,
    nonce: str,
    csrf: str,
    user: dict,
    expires_at: int | None,
    issued_at: int | None = None,
) -> str:
    """Render de ``/cuenta/sesiones``. Requiere sesion: el llamante ya la verifico."""
    name = str(user.get("display_name") or user.get("email") or "Tu cuenta")
    ttl_note = (
        "Esta sesion caduca sola; al pasar esa fecha tendras que volver a entrar."
    )

    body = (
        '<section class="pcard">'
        + chrome.banner_art("cuenta", label="Sesiones")
        + "<h2>Sesion en este navegador</h2>"
        f'<p class="dim small">Sesion de <b>{esc(name)}</b>. {esc(ttl_note)}</p>'
        '<div class="ptable">'
        '<div class="prow"><span class="pk">Dispositivo</span>'
        '<span class="pval">Este navegador</span></div>'
        '<div class="prow"><span class="pk">Caduca</span>'
        f'<span class="pval">{esc(_fmt_epoch(expires_at))}</span></div>'
        "</div>"
        '<form method="post" action="/cuenta/salir" style="margin-top:14px">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<button class="btn" type="submit">Cerrar la sesion en este navegador</button>'
        "</form></section>"
        '<section class="pcard">'
        '<h2>Otros dispositivos</h2>'
        '<p class="dim small">GRIID no guarda un registro de dispositivos: la '
        "sesion es un token firmado, no una fila con tu movil o tu IP. Por eso no "
        "ves una lista aqui. Cerrar la sesion revoca el token en todos los "
        "procesos, asi que un token robado deja de servir en cuanto lo cierras."
        "</p></section>"
    )

    return (
        chrome.head(
            "GRIID.online — Sesiones y dispositivos",
            body_attrs=' data-noir="sesiones"',
        )
        + chrome.header(active="cuenta", user=user)
        + '<main class="wrap" style="max-width:640px">'
        + body
        + "</main>"
        + chrome.footer()
        + f'<script nonce="{esc(nonce)}"></script></body></html>'
    )


__all__ = ["sessions_page"]
