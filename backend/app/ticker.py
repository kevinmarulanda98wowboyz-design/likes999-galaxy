"""Avisos flotantes del feed: pedidos recientes, sin filtrar datos personales.

Que muestra y que **no**
------------------------
Muestra, en la esquina inferior izquierda, hasta tres pedidos recientes: la
region, el UID enmascarado y la hora. Nada mas.

Lo que no muestra es quien los pidio. Un aviso del tipo "Ana acaba de pedir
6000 likes" publicaria la actividad de una persona concreta en la pantalla de
inicio, visible para cualquiera que pase: es un dato personal que el visitante
no ha consentido compartir. El UID va enmascarado por el mismo motivo, y el
nombre del cliente no se incluye nunca.

El texto que se pinta es de la plataforma (regiones y numeros), no del usuario,
asi que no hay superficie de inyeccion: aun asi todo pasa por ``esc``.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import LikeRequest
from .html import esc

#: Cuantos avisos se pintan a la vez. Tres, como maximo, para que la esquina no
#: se convierta en un muro: el resto rota al recargar.
MAX_TOASTS = 3


def _mask_uid(uid: str) -> str:
    """Enmascara un UID dejando visibles solo los dos ultimos digitos.

    Basta para dar sensacion de actividad reciente sin publicar el identificador
    completo de la cuenta de nadie.
    """
    text = "".join(ch for ch in str(uid) if ch.isdigit())
    if len(text) <= 2:
        return "***"
    return "*" * (len(text) - 2) + text[-2:]


def _when(created: dt.datetime | None) -> str:
    if created is None:
        return "hace un momento"
    if created.tzinfo is None:
        created = created.replace(tzinfo=dt.timezone.utc)
    delta = dt.datetime.now(dt.timezone.utc) - created
    secs = max(0, int(delta.total_seconds()))
    if secs < 60:
        return "hace un momento"
    if secs < 3600:
        return f"hace {secs // 60} min"
    return f"hace {secs // 3600} h"


def recent_toasts(session: Session, *, limit: int = MAX_TOASTS) -> list[dict]:
    """Los ultimos pedidos, ya anonimizados, listos para pintar."""
    limit = max(1, min(int(limit), MAX_TOASTS))
    stmt = select(LikeRequest).order_by(LikeRequest.id.desc()).limit(limit)
    rows = list(session.execute(stmt).scalars())
    return [
        {
            "region": (row.region or "").upper(),
            "uid": _mask_uid(row.uid or ""),
            "amount": int(row.requested_amount or 0),
            "when": _when(row.created_at),
        }
        for row in rows
    ]


def toasts_html(rows: list[dict]) -> str:
    """Marcado del panel de avisos. Vacio cuando no hay pedidos que anunciar."""
    if not rows:
        return ""
    items = ""
    for row in rows:
        region = esc(row.get("region") or "")
        region_html = f"<b>{region}</b> " if region else ""
        items += (
            '<div class="gx-toast">'
            '<span class="gx-toast-dot" aria-hidden="true"></span>'
            f'<span>{region_html}pedido de {int(row.get("amount", 0)):,} likes</span>'
            f'<span class="gx-toast-uid">UID {esc(row.get("uid", ""))}</span>'
            f'<span class="gx-toast-when">{esc(row.get("when", ""))}</span>'
            "</div>"
        ).replace(",", ".")
    return (
        '<aside class="gx-toasts" aria-live="polite" aria-label="Pedidos recientes">'
        + items
        + "</aside>"
    )
