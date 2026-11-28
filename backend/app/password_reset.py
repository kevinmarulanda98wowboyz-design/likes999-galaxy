"""Recuperación de contraseña por correo con código de un solo uso.

Flujo:
1. ``request_reset`` genera un código de seis dígitos con ``secrets``, guarda
   solo un HMAC con pepper y lo envía por SMTP.
2. ``verify_code`` compara el código, limita intentos y emite un token temporal
   de alta entropía (guardado como SHA-256).
3. ``confirm_reset`` consume el token una sola vez y cambia el hash PBKDF2.

Reglas de seguridad:
* Las respuestas de solicitud son généricas: no revelan si el correo existe.
* Un código/token vencido, reutilizado o consumido no sirve.
* No se guarda código ni token en claro; no se registran en logs.
* Si el transporte de correo no está configurado, se falla en cerrado.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from . import accounts, mailer
from .config import settings
from .db import PasswordResetChallenge, User
from .security import hash_password

logger = logging.getLogger(__name__)

_GENERIC_MESSAGE = (
    "Si el correo está registrado, recibirás un código de recuperación."
)


class ResetError(Exception):
    """Error de recuperación con código estable para la capa HTTP."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class ResetUnavailable(ResetError):
    """No hay transporte real o falta el pepper de hashing."""

    def __init__(self, message: str = "La recuperación por correo no está disponible.") -> None:
        super().__init__("recuperacion_no_disponible", message, 503)


@dataclass(frozen=True)
class RequestResult:
    user_id: int | None
    sent: bool
    expires_in: int
    resend_after: int
    message: str = _GENERIC_MESSAGE


@dataclass(frozen=True)
class VerifyResult:
    token: str
    user_id: int
    expires_in: int


@dataclass(frozen=True)
class ConfirmResult:
    user_id: int


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _aware(value: dt.datetime | None) -> dt.datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)


def _pepper() -> bytes:
    value = settings.password_reset_pepper or settings.session_secret or settings.api_key_pepper
    if not value:
        raise ResetUnavailable("Falta LIKES999_PASSWORD_RESET_PEPPER o LIKES999_SESSION_SECRET.")
    return value.encode("utf-8")


def _code_hash(public_id: str, code: str) -> str:
    return hmac.new(_pepper(), f"{public_id}:{code}".encode("utf-8"), hashlib.sha256).hexdigest()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_code() -> str:
    # randbelow es el generador criptográfico de la biblioteca estándar.
    return f"{secrets.randbelow(1_000_000):06d}"


def _normalise_email(raw: object) -> str:
    try:
        return accounts.normalise_email(raw)
    except accounts.AccountError:
        return ""


def _purge_expired(session: Session, now: dt.datetime) -> None:
    days = max(0, int(settings.password_reset_retention_days))
    if not days:
        return
    cutoff = now - dt.timedelta(days=days)
    session.execute(
        delete(PasswordResetChallenge).where(PasswordResetChallenge.created_at < cutoff)
    )


def _recent_count(session: Session, user_id: int, since: dt.datetime) -> int:
    return int(
        session.scalar(
            select(func.count(PasswordResetChallenge.id)).where(
                PasswordResetChallenge.user_id == user_id,
                PasswordResetChallenge.created_at >= since,
            )
        )
        or 0
    )


def _send_code(*, to: str, code: str, ttl_minutes: int) -> None:
    text = (
        "Hola,\n\n"
        "Recibimos una solicitud para restablecer la contraseña de tu cuenta en GRIID.online.\n\n"
        f"Tu código de recuperación es: {code}\n\n"
        f"Vence en {ttl_minutes} minutos y solo sirve una vez. "
        "Si no fuiste tú, ignora este mensaje: tu contraseña no cambia.\n\n"
        "GRIID.online\n"
    )
    mailer.send_email(
        to=to,
        subject="Tu código de recuperación de GRIID.online",
        text=text,
    )


def request_reset(
    session: Session,
    *,
    email: object,
    now: dt.datetime | None = None,
    deliver=None,
) -> RequestResult:
    """Solicita un código. Responde igual exista o no la cuenta."""
    if not settings.email_configured:
        raise ResetUnavailable()
    _pepper()  # falla en cerrado si no hay pepper estable
    moment = now or _now()
    expires_in = max(60, int(settings.password_reset_code_ttl_seconds))
    resend_after = max(0, int(settings.password_reset_request_cooldown_seconds))
    normalised = _normalise_email(email)
    user = None
    if normalised:
        user = session.scalar(select(User).where(User.email == normalised))

    # Aun con un correo inexistente se hashea un código desechable: el coste de
    # hashing no depende de si la cuenta existe.
    dummy_public = secrets.token_hex(16)
    dummy_code = _new_code()
    _code_hash(dummy_public, dummy_code)
    if user is None:
        return RequestResult(None, False, expires_in, resend_after)

    _purge_expired(session, moment)
    since = moment - dt.timedelta(hours=1)
    if _recent_count(session, int(user.id), since) >= max(
        1, int(settings.password_reset_requests_per_hour)
    ):
        return RequestResult(int(user.id), False, expires_in, resend_after)

    latest = session.scalar(
        select(PasswordResetChallenge)
        .where(PasswordResetChallenge.user_id == int(user.id))
        .order_by(PasswordResetChallenge.id.desc())
        .limit(1)
    )
    last_sent = _aware(latest.created_at) if latest else None
    if last_sent and (moment - last_sent).total_seconds() < resend_after:
        return RequestResult(int(user.id), False, expires_in, resend_after)

    # Solicitar un código nuevo invalida cualquier código/token anterior.
    session.execute(
        update(PasswordResetChallenge)
        .where(
            PasswordResetChallenge.user_id == int(user.id),
            PasswordResetChallenge.consumed_at.is_(None),
        )
        .values(consumed_at=moment)
    )
    public_id = secrets.token_hex(16)
    code = _new_code()
    challenge = PasswordResetChallenge(
        user_id=int(user.id),
        public_id=public_id,
        code_hash=_code_hash(public_id, code),
        attempts=0,
        max_attempts=max(1, int(settings.password_reset_max_attempts)),
        created_at=moment,
        expires_at=moment + dt.timedelta(seconds=expires_in),
        last_sent_at=moment,
        send_count=1,
    )
    session.add(challenge)
    session.commit()

    delivered = False
    sender = deliver or _send_code
    try:
        sender(to=user.email, code=code, ttl_minutes=max(1, expires_in // 60))
        delivered = True
        challenge.last_sent_at = _now()
        session.commit()
    except Exception:  # noqa: BLE001 — el fallo de correo no revela la cuenta
        session.rollback()
        logger.exception(
            "No se pudo enviar el código de recuperación al usuario %s", int(user.id)
        )
    return RequestResult(int(user.id), delivered, expires_in, resend_after)


def verify_code(
    session: Session,
    *,
    email: object,
    code: object,
    now: dt.datetime | None = None,
) -> VerifyResult:
    """Verifica un código y devuelve un token temporal de un solo uso."""
    moment = now or _now()
    normalised = _normalise_email(email)
    user = (
        session.scalar(select(User).where(User.email == normalised))
        if normalised
        else None
    )
    presented = str(code or "").strip()
    if user is None:
        _code_hash(secrets.token_hex(16), presented or "000000")
        raise ResetError("codigo_invalido", "El código no es válido o venció.")

    challenge = session.scalar(
        select(PasswordResetChallenge)
        .where(
            PasswordResetChallenge.user_id == int(user.id),
            PasswordResetChallenge.consumed_at.is_(None),
            PasswordResetChallenge.verified_at.is_(None),
        )
        .order_by(PasswordResetChallenge.id.desc())
        .limit(1)
    )
    if challenge is None:
        _code_hash(secrets.token_hex(16), presented or "000000")
        raise ResetError("codigo_invalido", "El código no es válido o venció.")

    expires_at = _aware(challenge.expires_at)
    if expires_at is None or expires_at <= moment:
        challenge.consumed_at = moment
        session.commit()
        raise ResetError("codigo_invalido", "El código no es válido o venció.")

    if int(challenge.attempts or 0) >= int(challenge.max_attempts or 0):
        challenge.consumed_at = moment
        session.commit()
        raise ResetError("codigo_invalido", "El código no es válido o venció.")

    if len(presented) != 6 or not presented.isdigit() or not hmac.compare_digest(
        _code_hash(challenge.public_id, presented), challenge.code_hash
    ):
        challenge.attempts = int(challenge.attempts or 0) + 1
        if challenge.attempts >= int(challenge.max_attempts or 0):
            challenge.consumed_at = moment
        session.commit()
        raise ResetError("codigo_invalido", "El código no es válido o venció.")

    token = secrets.token_urlsafe(32)
    challenge.verified_at = moment
    challenge.token_hash = _token_hash(token)
    challenge.token_expires_at = moment + dt.timedelta(
        seconds=max(60, int(settings.password_reset_token_ttl_seconds))
    )
    session.commit()
    return VerifyResult(
        token=token,
        user_id=int(user.id),
        expires_in=max(60, int(settings.password_reset_token_ttl_seconds)),
    )


def confirm_reset(
    session: Session,
    *,
    token: object,
    new_password: object,
    now: dt.datetime | None = None,
) -> ConfirmResult:
    """Consume el token y cambia la contraseña una sola vez."""
    moment = now or _now()
    try:
        password = accounts.validate_password(new_password)
    except accounts.AccountError as exc:
        raise ResetError(exc.code, exc.message, exc.status_code) from exc

    raw = str(token or "").strip()
    if not raw:
        raise ResetError("token_invalido", "El enlace de recuperación no es válido o venció.")
    digest = _token_hash(raw)
    challenge = session.scalar(
        select(PasswordResetChallenge).where(
            PasswordResetChallenge.token_hash == digest,
            PasswordResetChallenge.consumed_at.is_(None),
        )
    )
    if challenge is None or challenge.verified_at is None:
        raise ResetError("token_invalido", "El enlace de recuperación no es válido o venció.")

    token_expires = _aware(challenge.token_expires_at)
    if token_expires is None or token_expires <= moment:
        challenge.consumed_at = moment
        session.commit()
        raise ResetError("token_invalido", "El enlace de recuperación no es válido o venció.")

    user = session.get(User, int(challenge.user_id))
    if user is None:
        challenge.consumed_at = moment
        session.commit()
        raise ResetError("token_invalido", "El enlace de recuperación no es válido o venció.")

    user.password_hash = hash_password(password)
    challenge.consumed_at = moment
    # Un token de recuperación consume también cualquier otro código pendiente.
    session.execute(
        update(PasswordResetChallenge)
        .where(
            PasswordResetChallenge.user_id == int(user.id),
            PasswordResetChallenge.consumed_at.is_(None),
        )
        .values(consumed_at=moment)
    )
    session.commit()
    return ConfirmResult(user_id=int(user.id))


__all__ = [
    "ConfirmResult",
    "GENERIC_MESSAGE",
    "RequestResult",
    "ResetError",
    "ResetUnavailable",
    "VerifyResult",
    "confirm_reset",
    "request_reset",
    "verify_code",
]
