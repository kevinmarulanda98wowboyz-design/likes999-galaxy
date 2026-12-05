"""T-06 — contador de entrega verificable sobre el motor existente.

No introduce un segundo motor: toda lectura pasa por
:func:`app.verification_service.record_observation` (procedencia obligatoria,
deduplicacion) y todo veredicto por ``evaluate_request`` (misma politica de
frescura y mismas reglas). Este modulo solo responde dos preguntas de la
solicitud: *que se midio* y *cuanto se entrego de verdad*.

Regla dura: ``delivered_likes`` devuelve un entero **solo** cuando el veredicto
es ``confirmado`` (lecturas independientes y aumento medido). Sin medicion, o
con una lectura del propio proveedor, devuelve ``None``: nunca ``0``.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import verification_service
from .db import CounterObservation
from .verification import INDEPENDENT_SOURCES, VerificationVerdict

_INDEPENDENT = frozenset(source.value for source in INDEPENDENT_SOURCES)


def record_reading(
    session: Session,
    *,
    uid: str,
    region: str,
    likes: int,
    source: str,
    source_detail: str = "",
    request_id: int | None = None,
    observed_at: dt.datetime | None = None,
    partial: bool = False,
) -> CounterObservation:
    """Guarda una lectura con su procedencia. Delega en el servicio canonico."""
    return verification_service.record_observation(
        session,
        uid=uid,
        region=region,
        likes=likes,
        source=source,
        source_detail=source_detail,
        request_id=request_id,
        observed_at=observed_at,
        partial=partial,
    )


def readings(session: Session, *, request_id: int) -> list[CounterObservation]:
    """Lecturas de una solicitud, en orden de observacion."""
    rows = session.execute(
        select(CounterObservation)
        .where(CounterObservation.request_id == request_id)
        .order_by(CounterObservation.observed_at, CounterObservation.id)
    ).scalars()
    return list(rows)


def _independent(rows: list[CounterObservation]) -> list[CounterObservation]:
    return [row for row in rows if row.source in _INDEPENDENT]


def measure(session: Session, *, request_id: int) -> tuple[VerificationVerdict, int | None]:
    """Veredicto y delta medido de la solicitud.

    Con menos de dos lecturas independientes no hay comparacion posible:
    ``no_verificable``. Una lectura de ``provider_dispatch`` se guarda pero no
    entra en la comparacion, aunque sea la unica disponible.
    """
    rows = _independent(readings(session, request_id=request_id))
    if len(rows) < 2:
        return VerificationVerdict.NO_VERIFICABLE, None
    before, after = rows[0], rows[-1]
    result = verification_service.evaluate_request(
        session, uid=before.uid, before_id=before.id, after_id=after.id
    )
    return result.verdict, result.delta


def delivered_likes(session: Session, *, request_id: int) -> int | None:
    """Likes entregados segun medicion, o ``None`` si no hay medicion valida."""
    verdict, delta = measure(session, request_id=request_id)
    if verdict is VerificationVerdict.CONFIRMADO:
        return delta
    return None


def is_confirmed(session: Session, *, request_id: int) -> bool:
    return measure(session, request_id=request_id)[0] is VerificationVerdict.CONFIRMADO
