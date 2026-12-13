"""M94 — Sistema de referidos.

Reglas del negocio, y por que cada una esta donde esta:

* **El codigo es unico y no adivinable en serie.** Se deriva del id con un
  hash con sal para que dos cuentas consecutivas no tengan codigos parecidos
  (un ``id + 1000`` permitiria probar el catalogo entero de codigos). El id se
  usa como entrada, pero el codigo no lo revela.
* **El bono va al invitado, la comision al referente.** Son dos hechos
  distintos y se pagan en momentos distintos: el bono al registrarse con un
  codigo valido, la comision cuando el invitado hace su primera interaccion
  real. Pagar la comision al registrar convertiria el sistema en una fabrica de
  cuentas vacias.
* **El anti-fraude es por dispositivo y por par.** Dos cuentas creadas desde el
  mismo dispositivo no se acreditan entre si, y una cuenta no puede ser
  invitada dos veces (lo impide el indice unico de ``referral_events``).

La concesion de creditos se apoya en :mod:`app.credits`, que ya lleva el libro
mayor. Aqui no se toca el saldo a mano.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import logging

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .config import settings
from .db import CreditLedger, ReferralEvent, User, begin_immediate

logger = logging.getLogger(__name__)

#: Cuantos creditos recibe el invitado al registrarse con un codigo valido.
SIGNUP_BONUS = 150
#: Cuantos recibe el referente cuando el invitado hace su primera interaccion.
REFERRER_COMMISSION = 50


class ReferralError(Exception):
    """Operacion de referido rechazada. ``code`` es apto para una URL."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def _code_for(user_id: int) -> str:
    """Codigo determinista para ``user_id``, sin revelar el id.

    Se usa HMAC con el secreto de sesion como clave: el codigo es estable para
    la misma instalacion (no cambia entre reinicios) y no se puede reproducir
    sin la clave. Un hash sin clave tambien seria determinista, pero cualquiera
    con el codigo podria confirmar un id probando el hash; con HMAC, no.
    """
    key = (settings.session_secret or "griid-referral").encode("utf-8")
    digest = hmac.new(key, str(int(user_id)).encode("utf-8"), hashlib.sha256).hexdigest()
    # 8 caracteres en mayusculas: corto para dictarlo por WhatsApp, y con
    # 16^8 combinaciones no se recorre probando.
    return digest[:8].upper()


def ensure_code(session: Session, user: User) -> str:
    """Devuelve el codigo del usuario, asignandolo si aun no lo tiene.

    Se asigna de forma perezosa y no en el alta: el registro no debe fallar (ni
    escribir de mas) solo para generar un codigo que quiza nadie use.
    """
    if user.referral_code:
        return user.referral_code
    user.referral_code = _code_for(user.id)
    session.flush()
    return user.referral_code


def find_referrer(session: Session, code: str) -> User | None:
    """Busca la cuenta duena de ``code``. ``None`` si no existe."""
    clean = (code or "").strip().upper()
    if not clean:
        return None
    return session.scalar(select(User).where(func.upper(User.referral_code) == clean))


def _credits(session: Session, user: User, *, amount: int, reason: str, ref: str) -> None:
    """Acredita ``amount`` y deja la fila del libro mayor.

    Se escribe el saldo y el asiento en la misma transaccion: un saldo sin
    asiento no seria auditable, y un asiento sin saldo mentiria.
    """
    user.credits_balance = int(user.credits_balance or 0) + int(amount)
    session.add(
        CreditLedger(
            user_id=user.id,
            reason=reason,
            amount=int(amount),
            balance_after=int(user.credits_balance),
            reference=ref,
        )
    )


def register_signup(
    session: Session,
    *,
    user: User,
    code: str,
    device_fingerprint: str = "",
) -> bool:
    """Aplica el codigo de referido a una cuenta recien creada.

    Devuelve ``True`` si se acredito el bono. No lanza cuando el codigo es
    invalido o el referido no procede: el registro ya ocurrio y no debe
    revertirse por un codigo mal escrito. El motivo se registra en el log.
    """
    clean = (code or "").strip().upper()
    if not clean:
        return False

    referrer = find_referrer(session, clean)
    if referrer is None:
        logger.info("Referido ignorado: codigo inexistente.")
        return False
    if referrer.id == user.id:
        logger.info("Referido ignorado: una cuenta no puede invitarse a si misma.")
        return False

    # Anti-fraude por dispositivo: si el invitado comparte huella con quien lo
    # invita, se ignora el bono. Sin huella no se aplica la regla (no se puede
    # distinguir "no la mando" de "no la tiene"), pero queda registrado.
    if device_fingerprint and referrer.device_fingerprint:
        if device_fingerprint == referrer.device_fingerprint:
            logger.warning("Referido ignorado: mismo dispositivo que el referente.")
            return False

    # Un invitado solo puede registrarse una vez. El indice unico lo respalda,
    # pero se comprueba antes para no depender de capturar el IntegrityError.
    already = session.scalar(
        select(ReferralEvent).where(
            ReferralEvent.referred_id == user.id, ReferralEvent.kind == "signup"
        )
    )
    if already is not None:
        return False

    session.add(
        ReferralEvent(
            referrer_id=referrer.id,
            referred_id=user.id,
            kind="signup",
            credits=SIGNUP_BONUS,
        )
    )
    user.referred_by_id = referrer.id
    if device_fingerprint:
        user.device_fingerprint = device_fingerprint
    _credits(session, user, amount=SIGNUP_BONUS, reason="referral_bonus", ref=clean)
    session.flush()
    return True


def activate(session: Session, *, user: User) -> bool:
    """Marca la primera interaccion real del invitado y paga la comision.

    Se llama tras una accion que **cuesta** algo (reaccionar, comentar,
    publicar o enviar). Devuelve ``True`` si esta llamada pago la comision.
    Es idempotente: el flag ``referral_credited`` y el indice unico del libro
    hacen que un reintento no pague dos veces.
    """
    if user.referred_by_id is None or user.referral_credited:
        return False

    # La bandera se reclama con un UPDATE condicional: dos primeras
    # interacciones simultaneas no pueden pagar dos veces. No se usa
    # ``begin_immediate`` porque esta funcion corre dentro de la transaccion de
    # la interaccion que la dispara y no puede hacer rollback de ella.
    claimed = session.execute(
        update(User)
        .where(
            User.id == user.id,
            User.referral_credited.is_(False),
            User.referred_by_id.is_not(None),
        )
        .values(referral_activated=True, referral_credited=True)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        return False
    user.referral_activated = True
    user.referral_credited = True

    referrer = session.get(User, int(user.referred_by_id))
    if referrer is None:
        # El referente desaparecio: no se puede pagar a quien no esta.
        session.flush()
        return False

    session.add(
        ReferralEvent(
            referrer_id=referrer.id,
            referred_id=user.id,
            kind="commission",
            credits=REFERRER_COMMISSION,
        )
    )
    _credits(
        session,
        referrer,
        amount=REFERRER_COMMISSION,
        reason="referral_commission",
        ref=str(user.id),
    )
    session.flush()
    return True


def stats_for(session: Session, user: User) -> dict:
    """Metricas del programa de referidos de ``user``, para su panel."""
    generated = not user.referral_code
    code = ensure_code(session, user)
    # ``ensure_code`` asigna el codigo de forma perezosa. Se confirma solo cuando
    # se acaba de crear para que el enlace sea canjeable desde otra sesion, sin
    # confirmar cambios ajenos que el llamador tuviera pendientes.
    if generated:
        session.commit()
    rows = session.execute(
        select(
            ReferralEvent.kind,
            func.count(),
            func.coalesce(func.sum(ReferralEvent.credits), 0),
        )
        .where(ReferralEvent.referrer_id == user.id)
        .group_by(ReferralEvent.kind)
    ).all()
    by_kind = {str(kind): (int(count), int(credits)) for kind, count, credits in rows}
    invited = by_kind.get("signup", (0, 0))[0]
    activated = by_kind.get("commission", (0, 0))[0]
    earned = by_kind.get("commission", (0, 0))[1]
    return {
        "code": code,
        "invited": invited,
        "pending": max(0, invited - activated),
        "activated": activated,
        "earned": earned,
    }
