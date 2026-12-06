"""Historial de transacciones del usuario (M95).

Que se lista aqui
-----------------
Las solicitudes de likes que **esa** cuenta registro, no todas las del sitio. El
vinculo es ``like_requests.actor == "user:<id>"``, que es lo que escribe
:func:`app.credits.send_likes` cuando un usuario con sesion envia. Asi cada fila
del historial tiene un dueno y no se puede leer el de nadie mas.

Cada fila trae lo que el usuario necesita para reclamar: cuando, cuanto, en que
UID de Free Fire y en que estado quedo. El estado se traduce al vocabulario
publico (:func:`app.domain.public_status_for`) porque ``solicitado`` o
``simulado`` no significan nada para quien no conoce el motor, y porque la
traduccion es total: ningun estado interno puede leerse como una entrega
confirmada que no lo este.

Lo que no hay
-------------
No hay una columna de "importe pagado" que inventar: hoy el envio cuesta
creditos, y el coste real de cada fila se lee del libro mayor
(``credit_ledger``) por su referencia de UID, no de un numero decorativo.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import CreditLedger, LikeRequest, User
from .domain import RequestStatus, public_status_for

#: Cuantas filas se pintan. Es un panel, no un archivo: mas de esto no se lee.
MAX_HISTORY = 50

#: Texto publico de cada estado. El valor interno nunca se muestra crudo.
_STATUS_TEXT: dict[str, str] = {
    "recibida": "Recibida",
    "en_cola": "En cola",
    "no_disponible": "Sin proveedor",
    "enviada_por_proveedor": "Enviada al proveedor",
    "incierta": "Incierta",
    "confirmada": "Confirmada",
    "rechazada": "Rechazada",
    "error": "Error",
    "reembolsada": "Reembolsada",
}

#: Tono visual por estado: lo confirmado en verde, lo dudoso en ambar, lo
#: fallido en rojo. Un estado incierto jamas se pinta como exito.
_STATUS_TONE: dict[str, str] = {
    "confirmada": "ok",
    "recibida": "info",
    "en_cola": "info",
    "enviada_por_proveedor": "info",
    "no_disponible": "dim",
    "incierta": "warn",
    "rechazada": "bad",
    "error": "bad",
    "reembolsada": "warn",
}


def status_label(public_status: str) -> str:
    """Texto en espanol de un estado publico, o el propio valor si es nuevo."""
    return _STATUS_TEXT.get(str(public_status), str(public_status).replace("_", " "))


def status_tone(public_status: str) -> str:
    """Tono visual del estado. Desconocido -> neutro, nunca verde."""
    return _STATUS_TONE.get(str(public_status), "dim")


def _cost_for_uid(session: Session, user_id: int, uid: str) -> int | None:
    """Creditos gastados por un UID segun el libro mayor, o ``None`` sin dato.

    Se lee del libro y no de una columna de la solicitud: el libro es la fuente
    auditable, y sumar ahi evita duplicar un importe que podria desincronizarse.
    """
    rows = session.execute(
        select(CreditLedger.amount).where(
            CreditLedger.user_id == int(user_id),
            CreditLedger.reason == "free_send",
            CreditLedger.reference == str(uid)[:64],
        )
    ).scalars()
    total = 0
    seen = False
    for amount in rows:
        seen = True
        total += int(amount or 0)
    return abs(total) if seen else None


def for_user(
    session: Session,
    user: User,
    *,
    limit: int = MAX_HISTORY,
    offset: int = 0,
) -> list[dict]:
    """Solicitudes propias, mas recientes primero, listas para pintar."""
    cap = max(1, min(int(limit), MAX_HISTORY))
    start = max(0, int(offset))
    rows = (
        session.execute(
            select(LikeRequest)
            .where(LikeRequest.actor == f"user:{int(user.id)}")
            .order_by(LikeRequest.created_at.desc(), LikeRequest.id.desc())
            .offset(start)
            .limit(cap)
        )
        .scalars()
        .all()
    )
    out: list[dict] = []
    for req in rows:
        public = public_status_for(req.status).value
        out.append(
            {
                "id": req.id,
                "uid": req.uid,
                "region": req.region or "",
                "amount": int(req.requested_amount or 0),
                "likes_added": req.likes_added,
                "status": public,
                "status_text": status_label(public),
                "tone": status_tone(public),
                "simulated": req.status == RequestStatus.SIMULADO.value,
                "cost": _cost_for_uid(session, user.id, req.uid),
                "created_at": (
                    req.created_at.strftime("%Y-%m-%d %H:%M") if req.created_at else ""
                ),
            }
        )
    return out


__all__ = [
    "MAX_HISTORY",
    "for_user",
    "status_label",
    "status_tone",
]
