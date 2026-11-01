"""Antifraude de registro: tope por IP, por dispositivo y cuentas activas.

Que resuelve
------------
La economia de creditos y las misiones de referidos/seguidores son un incentivo
para crear cuentas. Sin freno, ese incentivo se convierte en una granja: un
script crea cuentas en serie desde el mismo host, se auto-invita como referido y
se auto-sigue para cobrar las misiones sin aportar nada.

Las tres reglas, y por que cada una esta aqui
---------------------------------------------
* **Tope por IP y dia.** Un numero maximo de altas por direccion IP y dia UTC.
  Frena la creacion masiva desde un mismo host. Es un tope, no un bloqueo: una
  familia o una red compartida pueden registrar unas pocas cuentas legitimas.
* **Tope por huella de dispositivo.** La huella (``X-Device-Id``) es opaca y la
  manda el cliente. Si dos altas comparten huella y el tope es 1, la segunda se
  rechaza: cierra el auto-referido y el auto-seguimiento desde el mismo telefono.
  Sin huella la regla **no** se aplica, porque no se puede distinguir "no la
  mando" de "no la tiene", y bloquear por eso dejaria fuera a todo el mundo.
* **Actividad de la contraparte.** Un referido o un seguidor solo cuenta si la
  cuenta es real: antiguedad minima y al menos una accion. Esa regla no vive
  aqui sino en :mod:`app.missions`, porque solo afecta al progreso de las
  misiones; aqui se aplica la parte que decide si una **alta** procede.

Fail-closed
-----------
La invariante del proyecto es que una mala configuracion falle **cerrada**. Si
la comprobacion antifraude no puede evaluarse (la consulta a la base revienta),
el registro se rechaza: un error del guardia no puede convertirse en via libre.
Los topes con valor 0 significan "sin limite" y son una decision explicita, no
un fallo.
"""

from __future__ import annotations

import datetime as dt
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import User

logger = logging.getLogger(__name__)


class AntifraudError(Exception):
    """Alta rechazada por la capa antifraude, con codigo estable."""

    def __init__(self, code: str, message: str, status_code: int = 429) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _start_of_day(now: dt.datetime | None = None) -> dt.datetime:
    moment = now or dt.datetime.now(dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )


def signups_today_from_ip(session: Session, ip: str, *, now: dt.datetime | None = None) -> int:
    """Altas registradas hoy desde ``ip``. 0 cuando la IP no se conoce."""
    clean = (ip or "").strip()
    if not clean:
        return 0
    return int(
        session.execute(
            select(func.count())
            .select_from(User)
            .where(User.signup_ip == clean, User.created_at >= _start_of_day(now))
        ).scalar_one()
    )


def signups_for_device(session: Session, device_fingerprint: str) -> int:
    """Cuentas ya creadas con la misma huella de dispositivo."""
    clean = (device_fingerprint or "").strip()
    if not clean:
        return 0
    return int(
        session.execute(
            select(func.count())
            .select_from(User)
            .where(User.device_fingerprint == clean)
        ).scalar_one()
    )


def guard_registration(
    session: Session,
    *,
    ip: str = "",
    device_fingerprint: str = "",
    now: dt.datetime | None = None,
) -> None:
    """Comprueba los topes de alta. Lanza :class:`AntifraudError` si no procede.

    Se llama **antes** de crear la cuenta, con el email ya validado. Cualquier
    fallo al evaluar los topes se traduce en un rechazo (fail-closed): es
    preferible negar un alta legitima a abrir la puerta a una granja.
    """
    ip_cap = max(0, int(settings.signups_per_ip_per_day))
    device_cap = max(0, int(settings.signups_per_device))
    try:
        if ip_cap > 0 and ip:
            if signups_today_from_ip(session, ip, now=now) >= ip_cap:
                logger.warning("Alta rechazada: tope de IP alcanzado (%s).", ip)
                raise AntifraudError(
                    "limite_ip",
                    "Se alcanzo el limite de registros desde esta conexion hoy. "
                    "Intentalo manana.",
                    429,
                )
        if device_cap > 0 and device_fingerprint:
            if signups_for_device(session, device_fingerprint) >= device_cap:
                logger.warning("Alta rechazada: tope de dispositivo alcanzado.")
                raise AntifraudError(
                    "limite_dispositivo",
                    "Este dispositivo ya tiene una cuenta registrada.",
                    429,
                )
    except AntifraudError:
        raise
    except Exception:  # noqa: BLE001 — fail-closed: un guardia roto no deja pasar
        logger.exception("Antifraude no pudo evaluarse; se rechaza el alta.")
        raise AntifraudError(
            "antifraude_no_disponible",
            "No se pudo verificar el registro en este momento. Intentalo de nuevo.",
            503,
        )


__all__ = [
    "AntifraudError",
    "guard_registration",
    "signups_for_device",
    "signups_today_from_ip",
]
