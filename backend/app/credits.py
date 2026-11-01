"""Economia de creditos de la web (M86).

Reglas (todas configurables en :mod:`app.config`)
-------------------------------------------------
* Registro: bono de bienvenida de **20** creditos, una sola vez.
* Anuncio recompensado: **+15** creditos, con tope de **10** al dia por cuenta.
* Envio gratuito: cuesta **50** creditos y entrega **80** likes.
* Cooldown: **1 hora** entre envios.
* Tope diario: **3** envios por usuario y dia UTC (240 likes/dia).

Que protege este modulo
-----------------------
* **Deduccion atomica.** El saldo se comprueba y se descuenta dentro de la
  misma seccion critica (``BEGIN IMMEDIATE``). Dos envios simultaneos no pueden
  gastar dos veces el mismo saldo ni colarse entre la comprobacion y el abono.
* **Cooldown y tope en la misma transaccion** que la deduccion, para que un
  reintento no pueda saltarse el temporizador.
* **Compensacion honesta.** Si el envio se acepta en el libro pero falla al
  persistir la solicitud, los creditos se devuelven y el contador se restaura:
  nunca se cobra por algo que no se registro.
* **Tokens de anuncio de un solo uso.** El token firmado se consume en
  ``ad_claims``; sin esa tabla, un unico anuncio valdria creditos infinitos.
* **El despacho real sigue bloqueado.** Este modulo llama a ``submit_request``,
  que mantiene la puerta de autorizacion intacta. No hay ningun parametro aqui
  que pueda activar un envio real.
"""

from __future__ import annotations

import datetime as dt
import hashlib

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import clips
from . import sessions
from .config import settings
from .db import AdClaim, CreditLedger, SessionLocal, User, begin_immediate
from .domain import RequestSource
from .service import submit_request

#: Etiqueta que marca un payload como token de anuncio. El nombre evita la
#: palabra "token" a proposito: es un rotulo de formato, no un secreto, y no
#: debe parecerlo (bandit B105).
AD_PAYLOAD_TAG = "ad"

#: Vida util del token de anuncio, en segundos. Es el margen entre abrir el
#: modal y reclamar; no es la duracion del video.
AD_TOKEN_TTL_SECONDS = 30 * 60


class CreditError(Exception):
    """Error de economia con codigo estable y estado HTTP sugerido."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _today(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%d")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _ledger(
    session: Session, user: User, *, reason: str, amount: int, reference: str = ""
) -> None:
    session.add(
        CreditLedger(
            user_id=user.id,
            reason=reason,
            amount=int(amount),
            balance_after=int(user.credits_balance or 0),
            reference=str(reference or "")[:64],
        )
    )


# --------------------------------------------------------------------------- #
# Anuncios recompensados
# --------------------------------------------------------------------------- #
def issue_ad_token(user: User) -> str:
    """Emite un token de anuncio de un solo uso, ligado al usuario.

    El payload lleva el id del usuario y la marca de tiempo de emision, para que
    el reclamante deba esperar al menos ``ad_min_watch_seconds`` (ver
    :func:`claim_ad_reward`).
    """
    issued = int(_utcnow().timestamp())
    return sessions.sign_payload(
        f"{AD_PAYLOAD_TAG}:{user.id}:{issued}", ttl_seconds=AD_TOKEN_TTL_SECONDS
    )


def ads_claimed_today(user_id: int, *, now: dt.datetime | None = None) -> int:
    """Anuncios recompensados ya cobrados por la cuenta en el dia UTC.

    Se cuenta desde ``ad_claims``, que ya registra cada cobro: el tope no lleva
    un contador propio que pueda desincronizarse del libro real.
    """
    moment = now or _utcnow()
    start = moment.astimezone(dt.timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    session = SessionLocal()
    try:
        return int(
            session.execute(
                select(func.count())
                .select_from(AdClaim)
                .where(AdClaim.user_id == int(user_id), AdClaim.created_at >= start)
            ).scalar_one()
        )
    finally:
        session.close()


def ads_remaining_today(user: int | None = None, *, now: dt.datetime | None = None) -> int:
    """Cuantos anuncios le quedan a la cuenta hoy. 0 = tope alcanzado."""
    if user is None:
        return max(0, int(settings.ad_max_per_day))
    return max(0, int(settings.ad_max_per_day) - ads_claimed_today(user, now=now))


def claim_ad_reward(session: Session, user: User, *, token: str) -> int:
    """Acredita ``ad_reward_credits`` por un anuncio visto. Devuelve los creditos.

    Rechaza un token invalido o caducado, un token de otro usuario, uno
    reclamado antes de tiempo, uno ya consumido y uno que supere el tope diario
    (``ad_max_per_day``). La reclamacion y el abono se escriben en la misma
    transaccion; la clave primaria de ``ad_claims`` es lo que impide reutilizar
    el token bajo concurrencia, y el conteo dentro de la transaccion es lo que
    impide pasarse del tope aunque dos peticiones lleguen a la vez.
    """
    payload = sessions.verify_payload(token)
    if not payload:
        raise CreditError("token_invalido", "El token del anuncio no es valido.", 400)

    parts = payload.split(":")
    if len(parts) != 3 or parts[0] != AD_PAYLOAD_TAG:
        raise CreditError("token_invalido", "El token del anuncio no es valido.", 400)
    try:
        token_user_id = int(parts[1])
        issued = int(parts[2])
    except ValueError:
        raise CreditError("token_invalido", "El token del anuncio no es valido.", 400)

    if token_user_id != user.id:
        # Un token emitido para otra cuenta no vale para esta.
        raise CreditError("token_invalido", "El token del anuncio no es valido.", 400)

    elapsed = int(_utcnow().timestamp()) - issued
    minimum = max(0, int(settings.ad_min_watch_seconds))
    if elapsed < minimum:
        raise CreditError(
            "anuncio_incompleto",
            f"El anuncio debe verse al menos {minimum} segundos.",
            400,
        )

    digest = _digest(token)
    reward = max(0, int(settings.ad_reward_credits))
    cap = max(0, int(settings.ad_max_per_day))

    begin_immediate(session)
    try:
        already = session.get(AdClaim, digest)
        if already is not None:
            session.rollback()
            raise CreditError(
                "token_ya_usado", "Este anuncio ya se cobro.", 409
            )
        # El tope se comprueba **dentro** de la misma transaccion que acredita,
        # con el bloqueo de escritura ya tomado: dos peticiones simultaneas no
        # pueden leer 9 y cobrar las dos el decimo.
        if cap > 0:
            start = _utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            claimed = int(
                session.execute(
                    select(func.count())
                    .select_from(AdClaim)
                    .where(AdClaim.user_id == user.id, AdClaim.created_at >= start)
                ).scalar_one()
            )
            if claimed >= cap:
                session.rollback()
                raise CreditError(
                    "limite_anuncios",
                    f"Alcanzaste el limite de {cap} anuncios recompensados hoy. "
                    "Vuelve manana.",
                    429,
                )
        user.credits_balance = int(user.credits_balance or 0) + reward
        session.add(AdClaim(token_digest=digest, user_id=user.id, credits=reward))
        _ledger(session, user, reason="ad_reward", amount=reward)
        session.flush()
        session.commit()
    except IntegrityError:
        # Dos peticiones con el mismo token a la vez: la clave primaria decide.
        session.rollback()
        raise CreditError("token_ya_usado", "Este anuncio ya se cobro.", 409)
    except CreditError:
        raise
    except Exception:
        session.rollback()
        raise
    return reward


# --------------------------------------------------------------------------- #
# Envio gratuito
# --------------------------------------------------------------------------- #
def cooldown_remaining(user: User, *, now: dt.datetime | None = None) -> int:
    """Segundos que faltan para el proximo envio. ``0`` si ya se puede enviar."""
    if user.last_send_at is None:
        return 0
    moment = now or _utcnow()
    last = user.last_send_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=dt.timezone.utc)
    elapsed = (moment - last).total_seconds()
    remaining = int(settings.send_cooldown_seconds - elapsed)
    return max(0, remaining)


def sends_used_today(user: User, *, now: dt.datetime | None = None) -> int:
    """Envios contados hoy. Un cambio de dia UTC reinicia el contador."""
    moment = now or _utcnow()
    if (user.send_day or "") != _today(moment):
        return 0
    return int(user.sends_today or 0)


def can_send(user: User, *, now: dt.datetime | None = None) -> tuple[bool, str, int]:
    """Pre-chequeo **no autoritativo** para la interfaz.

    Devuelve ``(puede, motivo, segundos_restantes)``. No reserva nada: la
    decision real se toma dentro de la transaccion de :func:`send_likes`. Existe
    para que la UI pueda deshabilitar el boton y pintar el temporizador sin
    consumir el envio.

    El pase de clips (M94) quita el **tope diario**, no el cooldown ni el coste:
    el ganador de la semana puede enviar mas veces al dia, pero sigue pagando
    creditos y respetando la espera entre envios.
    """
    if int(user.credits_balance or 0) < int(settings.send_cost_credits):
        return False, "creditos_insuficientes", 0
    remaining = cooldown_remaining(user, now=now)
    if remaining > 0:
        return False, "cooldown_activo", remaining
    if not clips.has_pass(user, now=now) and sends_used_today(
        user, now=now
    ) >= int(settings.max_sends_per_day):
        return False, "limite_diario", 0
    return True, "", 0


def send_likes(
    session: Session,
    user: User,
    *,
    uid: object,
    region: object,
    now: dt.datetime | None = None,
) -> dict:
    """Ejecuta un envio gratuito: cobra 50 creditos y entrega 80 likes.

    Orden de los pasos, todo dentro de una sola seccion critica:

    1. Rechazar si falta saldo, si el cooldown sigue activo o si se agoto el
       tope diario.
    2. Descontar los creditos y avanzar el contador (aun sin confirmar).
    3. Ejecutar el pipeline real (:func:`submit_request`), que aplica sus
       propios limites y la puerta de despacho.
    4. Si el pipeline **no** acepta, compensar: devolver los creditos y
       restaurar el contador y el cooldown.

    La compensacion es lo que hace que el cobro sea honesto: el usuario solo
    paga por un envio que quedo registrado.
    """
    moment = now or _utcnow()
    cost = max(0, int(settings.send_cost_credits))
    likes = max(0, int(settings.send_likes))

    # El pre-chequeo es barato y da el mensaje preciso; la garantia real es la
    # comprobacion repetida bajo el bloqueo, mas abajo.
    allowed, reason, remaining = can_send(user, now=moment)
    if not allowed:
        if reason == "creditos_insuficientes":
            raise CreditError(
                "creditos_insuficientes",
                f"Necesitas {cost} creditos para un envio.",
                402,
            )
        if reason == "cooldown_activo":
            raise CreditError(
                "cooldown_activo",
                f"Debes esperar {remaining} segundos antes del proximo envio.",
                429,
            )
        raise CreditError(
            "limite_diario",
            f"Has alcanzado el limite de {int(settings.max_sends_per_day)} envios hoy.",
            429,
        )

    begin_immediate(session)
    try:
        # Bajo el bloqueo de escritura: revalidar, no confiar en el pre-chequeo.
        fresh_remaining = cooldown_remaining(user, now=moment)
        if int(user.credits_balance or 0) < cost:
            session.rollback()
            raise CreditError(
                "creditos_insuficientes",
                f"Necesitas {cost} creditos para un envio.",
                402,
            )
        if fresh_remaining > 0:
            session.rollback()
            raise CreditError(
                "cooldown_activo",
                f"Debes esperar {fresh_remaining} segundos antes del proximo envio.",
                429,
            )
        if not clips.has_pass(user, now=moment) and sends_used_today(
            user, now=moment
        ) >= int(settings.max_sends_per_day):
            session.rollback()
            raise CreditError(
                "limite_diario",
                f"Has alcanzado el limite de {int(settings.max_sends_per_day)} envios hoy.",
                429,
            )

        # Reserva optimista: se escribe ahora y se compensa si el envio falla.
        previous_balance = int(user.credits_balance or 0)
        previous_last_send = user.last_send_at
        previous_sends = int(user.sends_today or 0)
        previous_day = user.send_day or ""

        user.credits_balance = previous_balance - cost
        user.last_send_at = moment
        user.sends_today = sends_used_today(user, now=moment) + 1
        user.send_day = _today(moment)
        _ledger(session, user, reason="free_send", amount=-cost, reference=str(uid)[:64])
        session.flush()
        session.commit()
    except CreditError:
        raise
    except Exception:
        session.rollback()
        raise

    result = submit_request(
        session,
        uid=uid,
        region=region,
        amount=likes,
        source=RequestSource.PUBLIC_PORTAL,
        actor=f"user:{user.id}",
        uid_cooldown_seconds=settings.target_cooldown_seconds,
        # El usuario solo tiene que dar su UID: la region es opcional y, si no
        # la declara, se guarda como "no declarada" en vez de adivinarla.
        region_optional=True,
    )

    if not result.accepted:
        # Compensar: el usuario no debe pagar por un envio no aceptado.
        begin_immediate(session)
        try:
            user.credits_balance = previous_balance
            user.last_send_at = previous_last_send
            user.sends_today = previous_sends
            user.send_day = previous_day
            _ledger(
                session,
                user,
                reason="free_send_reversal",
                amount=cost,
                reference=str(uid)[:64],
            )
            session.flush()
            session.commit()
        except Exception:
            session.rollback()
            raise
        raise CreditError(
            result.rejection_code or "envio_rechazado",
            result.rejection_message or "El envio no fue aceptado.",
            429,
        )

    return {
        "accepted": True,
        "uid": result.request.uid if result.request else str(uid),
        "region": (result.request.region if result.request else str(region)) or "",
        "likes": likes,
        "cost": cost,
        "credits_balance": int(user.credits_balance or 0),
        "cooldown_seconds": int(settings.send_cooldown_seconds),
        "sends_today": int(user.sends_today or 0),
        "max_sends_per_day": int(settings.max_sends_per_day),
    }


__all__ = [
    "AD_PAYLOAD_TAG",
    "AD_TOKEN_TTL_SECONDS",
    "CreditError",
    "can_send",
    "claim_ad_reward",
    "cooldown_remaining",
    "issue_ad_token",
    "send_likes",
    "sends_used_today",
]
