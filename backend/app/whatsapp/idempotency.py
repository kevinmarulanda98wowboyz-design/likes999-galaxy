"""M66 — Idempotencia de eventos del webhook de WhatsApp.

El ``event_id`` fiable es el id de mensaje que asigna el proveedor
(``entry[].changes[].value.messages[].id``). Se registra **antes** de ejecutar el
comando; un reenvio con el mismo id no vuelve a ejecutarlo.

Limite honesto: si un evento llega **sin** id de mensaje, no se deduce una
identidad a partir del texto (dos mensajes iguales son eventos distintos). En ese
caso no se puede garantizar idempotencia y se marca como no deducible; el
llamante decide y se documenta.

Alcance: el registro vive en la tabla ``whatsapp_events`` de la base compartida,
asi que es visible para todos los workers del mismo host y sobrevive a un
reinicio. No se guarda el texto del mensaje ni el numero.
"""

from __future__ import annotations

import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import WhatsappEvent

logger = logging.getLogger(__name__)

#: Resultados posibles de un evento.
OUTCOME_PROCESSED = "procesado"
OUTCOME_REJECTED = "rechazado"
OUTCOME_DUPLICATE = "duplicado"


class EventAlreadySeen(Exception):
    """El evento ya estaba registrado (reenvio). No se vuelve a ejecutar."""


def claim_event(session: Session, event_id: str, *, result_code: str = "") -> None:
    """Reserva el ``event_id``. Lanza :class:`EventAlreadySeen` si ya existe.

    La insercion es la que decide: la clave primaria es el ``event_id``, de modo
    que dos reenvios concurrentes no pueden registrar el mismo evento dos veces.
    Se hace ``commit`` de inmediato para que la reserva sea visible a los demas
    workers antes de ejecutar el comando (evita el doble efecto con concurrencia).
    """
    if not event_id:
        raise ValueError("event_id requerido para la idempotencia.")
    session.add(WhatsappEvent(event_id=event_id, outcome=OUTCOME_PROCESSED, result_code=result_code))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise EventAlreadySeen(event_id) from None


def finalize_event(session: Session, event_id: str, *, outcome: str, result_code: str = "") -> None:
    """Actualiza el resultado del evento ya reservado."""
    row = session.get(WhatsappEvent, event_id)
    if row is None:
        return
    row.outcome = outcome
    row.result_code = result_code
    session.commit()


__all__ = [
    "EventAlreadySeen",
    "OUTCOME_DUPLICATE",
    "OUTCOME_PROCESSED",
    "OUTCOME_REJECTED",
    "claim_event",
    "finalize_event",
]
