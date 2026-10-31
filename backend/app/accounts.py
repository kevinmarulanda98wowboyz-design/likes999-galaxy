"""Cuentas de usuario final de la web (M86).

Que resuelve
------------
Hasta ahora la web solo tenia dos identidades: el panel de administracion y el
panel B2B de vendedores (autenticado por API Key). La economia de creditos
necesita una tercera: la cuenta de un jugador que se registra con email y
contrasena, recibe un bono de bienvenida y gasta ese saldo en envios.

Decisiones de seguridad
-----------------------
* **La contrasena nunca se guarda.** Solo su hash PBKDF2-SHA256 (el mismo
  esquema que usa el panel de administracion, con sal aleatoria por usuario).
* **El hash no sale nunca del servicio.** ``User.to_dict`` no lo incluye, y
  ningun metodo de este modulo lo devuelve.
* **El bono es idempotente.** ``welcome_bonus_granted`` se marca en la misma
  transaccion que acredita los 20 creditos, asi que un doble POST de registro no
  puede entregar 40.
* **Mensajes de login genericos.** Un email inexistente y una contrasena
  incorrecta producen la misma respuesta, para no revelar que cuentas existen.
* **Sesion firmada, sin tabla.** Reutiliza :mod:`app.sessions`; el sujeto lleva
  solo el id interno (``user:<id>``), nunca el email ni el hash.
"""

from __future__ import annotations

import datetime as dt
import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import CreditLedger, User
from .security import hash_password, verify_password

#: Longitud maxima de un email almacenado.
MAX_EMAIL_LENGTH = 255

#: Longitud minima de contrasena. 8 es el minimo razonable sin imponer reglas
#: arbitrarias que empujan a la gente a reutilizar o a apuntar la contrasena.
MIN_PASSWORD_LENGTH = 8

#: Validacion deliberadamente laxa: exigimos forma de email, no que exista.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

#: Prefijo del sujeto de sesion. Nunca contiene datos personales.
USER_SUBJECT_PREFIX = "user:"


class AccountError(Exception):
    """Error de cuenta con un codigo estable para la capa HTTP."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def normalise_email(raw: object) -> str:
    """Normaliza y valida un email. Lanza ``AccountError`` si no sirve."""
    email = str(raw or "").strip().lower()
    if not email:
        raise AccountError("email_requerido", "Introduce tu email.", 400)
    if len(email) > MAX_EMAIL_LENGTH:
        raise AccountError("email_invalido", "El email es demasiado largo.", 400)
    if not _EMAIL_RE.match(email):
        raise AccountError("email_invalido", "El email no tiene un formato valido.", 400)
    return email


def validate_password(raw: object) -> str:
    """Valida una contrasena en claro. Devuelve la original sin transformar."""
    password = str(raw or "")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AccountError(
            "password_debil",
            f"La contrasena debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.",
            400,
        )
    if len(password) > 256:
        raise AccountError("password_invalida", "La contrasena es demasiado larga.", 400)
    return password


def _ledger(
    session: Session,
    user: User,
    *,
    reason: str,
    amount: int,
    reference: str = "",
) -> None:
    """Anota un movimiento de creditos. No modifica el saldo por si mismo."""
    session.add(
        CreditLedger(
            user_id=user.id,
            reason=reason,
            amount=int(amount),
            balance_after=int(user.credits_balance or 0),
            reference=str(reference or "")[:64],
        )
    )


def grant_welcome_bonus(session: Session, user: User) -> int:
    """Acredita el bono de bienvenida **una sola vez**.

    Idempotente por ``welcome_bonus_granted``: si ya se entrego, devuelve 0 sin
    tocar el saldo. La marca y el abono se escriben en la misma transaccion que
    el llamante controle, de modo que un fallo posterior revierte ambos.
    """
    if user.welcome_bonus_granted:
        return 0
    bonus = max(0, int(settings.welcome_bonus_credits))
    user.credits_balance = int(user.credits_balance or 0) + bonus
    user.welcome_bonus_granted = True
    _ledger(session, user, reason="welcome_bonus", amount=bonus)
    return bonus


def register(session: Session, *, email: object, password: object) -> tuple[User, int]:
    """Crea una cuenta y acredita el bono. Devuelve ``(user, bonus_otorgado)``.

    Un email ya registrado se rechaza con ``409``. La deteccion no se apoya solo
    en una consulta previa: la restriccion ``UNIQUE`` de la tabla es la que
    decide bajo concurrencia, y la ``IntegrityError`` se traduce al mismo error.
    """
    norm_email = normalise_email(email)
    norm_password = validate_password(password)

    user = User(
        email=norm_email,
        password_hash=hash_password(norm_password),
        credits_balance=0,
        welcome_bonus_granted=False,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise AccountError(
            "email_ya_registrado",
            "Ya existe una cuenta con ese email.",
            409,
        )

    bonus = grant_welcome_bonus(session, user)
    session.flush()
    return user, bonus


def authenticate(session: Session, *, email: object, password: object) -> User | None:
    """Devuelve el usuario si las credenciales son correctas, o ``None``.

    Devuelve ``None`` tanto para un email inexistente como para una contrasena
    incorrecta: el llamante no debe poder distinguir ambos casos.
    """
    try:
        norm_email = normalise_email(email)
    except AccountError:
        return None

    user = session.execute(
        select(User).where(User.email == norm_email)
    ).scalar_one_or_none()
    if user is None:
        return None
    if not verify_password(str(password or ""), user.password_hash):
        return None

    user.last_login_at = _utcnow()
    session.flush()
    return user


def get_user(session: Session, user_id: int) -> User | None:
    """Busca por id interno. Se usa con el id de una sesion ya verificada."""
    try:
        ident = int(user_id)
    except (TypeError, ValueError):
        return None
    return session.get(User, ident)


def subject_for(user: User) -> str:
    """Sujeto de sesion para ``app.sessions``. Solo el id, sin datos personales."""
    return f"{USER_SUBJECT_PREFIX}{user.id}"


def user_id_from_subject(subject: str | None) -> int | None:
    """Extrae el id de un sujeto de sesion, o ``None`` si no es de un usuario."""
    if not subject or not subject.startswith(USER_SUBJECT_PREFIX):
        return None
    raw = subject[len(USER_SUBJECT_PREFIX):]
    try:
        return int(raw)
    except ValueError:
        return None


def set_avatar(session: Session, user: User, key: str) -> bool:
    """Guarda el avatar elegido. Devuelve ``False`` si la clave no es valida.

    La validacion se hace aqui, no en la vista: es la unica puerta de escritura
    de ``users.avatar``, y asi ninguna ruta futura puede colar una clave
    arbitraria que acabaria pintada en la pagina.
    """
    from .profile_page import is_valid_avatar

    if not is_valid_avatar(key):
        return False
    user.avatar = key
    session.add(user)
    session.commit()
    return True


__all__ = [
    "AccountError",
    "MAX_EMAIL_LENGTH",
    "MIN_PASSWORD_LENGTH",
    "USER_SUBJECT_PREFIX",
    "authenticate",
    "get_user",
    "set_avatar",
    "grant_welcome_bonus",
    "normalise_email",
    "register",
    "subject_for",
    "user_id_from_subject",
    "validate_password",
]
