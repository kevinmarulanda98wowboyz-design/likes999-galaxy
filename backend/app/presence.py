"""Presencia de cuentas: quien esta en linea en este momento.

No se guarda un booleano ``online``: se guarda ``users.last_seen_at`` y se
considera en linea mientras la marca este dentro de ``ONLINE_WINDOW``. Asi el
estado caduca solo, sin trabajos de limpieza ni flags que se queden pegados.

La marca se actualiza al autenticar una peticion y con el latido del cliente.
``TOUCH_INTERVAL`` evita escribir en la base en cada lectura: una rafaga de
peticiones del mismo usuario solo actualiza la primera.
"""

from __future__ import annotations

import datetime as dt
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import SpaceMember, User

logger = logging.getLogger(__name__)

#: Una cuenta sigue "en linea" este tiempo despues de su ultima senal. El
#: cliente late cada minuto, asi que cinco minutos toleran pestanas en segundo
#: plano sin mentir durante horas.
ONLINE_WINDOW = dt.timedelta(minutes=5)

#: No se reescribe ``last_seen_at`` mas seguido que esto.
TOUCH_INTERVAL = dt.timedelta(seconds=45)


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _as_aware(value: dt.datetime | None) -> dt.datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc)


def is_online(user: User | None, *, now: dt.datetime | None = None) -> bool:
    """``True`` si la ultima senal de ``user`` cae dentro de la ventana."""
    if user is None:
        return False
    seen = _as_aware(user.last_seen_at)
    if seen is None:
        return False
    return (now or utcnow()) - seen <= ONLINE_WINDOW


def touch(
    session: Session,
    user: User,
    *,
    force: bool = False,
    now: dt.datetime | None = None,
) -> bool:
    """Actualiza la presencia si toca. Devuelve ``True`` si escribio.

    ``force`` se usa al iniciar sesion o al registrarse: ahi interesa que la
    respuesta ya traiga ``is_online=true`` aunque la marca anterior sea reciente.
    """
    moment = now or utcnow()
    seen = _as_aware(user.last_seen_at)
    if not force and seen is not None and moment - seen < TOUCH_INTERVAL:
        return False
    user.last_seen_at = moment
    try:
        session.commit()
    except Exception:  # pragma: no cover - la presencia nunca tumba la peticion
        session.rollback()
        logger.warning("No se pudo actualizar la presencia de la cuenta %s.", user.id)
        return False
    return True


def online_members_count(session: Session, space_id: int, *, now: dt.datetime | None = None) -> int:
    """Cuenta miembros del espacio con presencia vigente.

    Se resuelve en Python y no con un ``WHERE last_seen_at >= ...`` porque
    SQLite guarda los ``DATETIME`` sin zona y comparar texto contra un instante
    consciente de zona da resultados inconsistentes entre SQLite y Postgres.
    El roster visible esta acotado, asi que el coste es bajo.
    """
    moment = now or utcnow()
    rows = session.execute(
        select(User.last_seen_at)
        .join(SpaceMember, SpaceMember.user_id == User.id)
        .where(SpaceMember.space_id == int(space_id))
    ).scalars()
    return sum(1 for seen in rows if _seen_recently(seen, moment))


def _seen_recently(seen: dt.datetime | None, now: dt.datetime) -> bool:
    value = _as_aware(seen)
    return bool(value is not None and now - value <= ONLINE_WINDOW)


__all__ = [
    "ONLINE_WINDOW",
    "TOUCH_INTERVAL",
    "is_online",
    "online_members_count",
    "touch",
    "utcnow",
]
