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
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import clips
from . import sessions
from .config import settings
from .db import AdClaim, CreditLedger, LikeRequest, User, begin_immediate
from .domain import RequestSource, RequestStatus
from .operation_state import transition_request
from .service import BillingRejected, submit_request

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


def charge_pool_order(
    session: Session,
    user: User,
    *,
    cost: int,
    reference: str = "",
) -> int:
    """Cobra un pedido del pool en una sola seccion critica.

    El saldo se comprueba y se descuenta bajo ``BEGIN IMMEDIATE``: dos pedidos
    simultaneos no pueden gastar el mismo saldo. El precio es por pedido; el
    pedido entrega como maximo las cuentas disponibles para ese UID.
    """
    amount = max(0, int(cost))
    if amount <= 0:
        return 0
    begin_immediate(session)
    try:
        if int(user.credits_balance or 0) < amount:
            session.rollback()
            raise CreditError(
                "creditos_insuficientes",
                f"Necesitas {amount} creditos para pedir likes.",
                402,
            )
        user.credits_balance = int(user.credits_balance or 0) - amount
        _ledger(session, user, reason="pool_like", amount=-amount, reference=reference)
        session.commit()
    except CreditError:
        raise
    except Exception:
        session.rollback()
        raise
    return amount


def refund_pool_order(user_id: int, *, amount: int, reference: str = "") -> int:
    """Devuelve la parte no entregada de un pedido del pool.

    Se ejecuta desde el despacho en segundo plano, por eso abre su propia
    sesion. Si la cuenta desaparecio no inventa un abono. La referencia es la
    clave de idempotencia: reintentar el mismo cierre no duplica el abono.
    """
    credit = max(0, int(amount))
    if credit <= 0:
        return 0
    from .db import SessionLocal

    session = SessionLocal()
    try:
        user = session.get(User, int(user_id))
        if user is None:
            return 0
        begin_immediate(session)
        already = session.execute(
            select(CreditLedger.id).where(
                CreditLedger.user_id == int(user_id),
                CreditLedger.reason == "pool_like_refund",
                CreditLedger.reference == str(reference or "")[:64],
            )
        ).first()
        if already is not None:
            session.rollback()
            return 0
        user.credits_balance = int(user.credits_balance or 0) + credit
        _ledger(
            session,
            user,
            reason="pool_like_refund",
            amount=credit,
            reference=reference,
        )
        session.commit()
        return credit
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def pool_refunded_total(user_id: int, order_id: int) -> int:
    """Créditos ya devueltos por un pedido, incluidas referencias antiguas."""
    from .db import SessionLocal

    order_ref = f"pool:{int(order_id)}"
    session = SessionLocal()
    try:
        value = session.execute(
            select(func.coalesce(func.sum(CreditLedger.amount), 0)).where(
                CreditLedger.user_id == int(user_id),
                CreditLedger.reason == "pool_like_refund",
                or_(
                    CreditLedger.reference == order_ref,
                    CreditLedger.reference.like(f"{order_ref}:%"),
                ),
            )
        ).scalar_one()
        return abs(int(value or 0))
    finally:
        session.close()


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
    # Resolve the factory at call time: tests rebind ``db.SessionLocal`` to a
    # throwaway database, and a module-level import would keep the old engine.
    from .db import SessionLocal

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


class _CreditCharge:
    """Charge one web send inside the operation's transaction.

    The callback is invoked by :func:`app.service.submit_request` after the
    request row exists but before the transaction commits. Revalidating here
    (under ``BEGIN IMMEDIATE``) closes the pre-check/charge race.
    """

    def __init__(self, user: User, *, cost: int, moment: dt.datetime) -> None:
        self.user = user
        self.cost = cost
        self.moment = moment
        self.charged = False
        self.operation_id = ""
        self.previous_balance = int(user.credits_balance or 0)
        self.previous_last_send = user.last_send_at
        self.previous_sends = int(user.sends_today or 0)
        self.previous_day = user.send_day or ""

    def __call__(self, session: Session, request) -> None:
        remaining = cooldown_remaining(self.user, now=self.moment)
        if int(self.user.credits_balance or 0) < self.cost:
            raise BillingRejected(
                "creditos_insuficientes",
                f"Necesitas {self.cost} creditos para un envio.",
                402,
            )
        if remaining > 0:
            raise BillingRejected(
                "cooldown_activo",
                f"Debes esperar {remaining} segundos antes del proximo envio.",
                429,
            )
        if not clips.has_pass(self.user, now=self.moment) and sends_used_today(
            self.user, now=self.moment
        ) >= int(settings.max_sends_per_day):
            raise BillingRejected(
                "limite_diario",
                f"Has alcanzado el limite de {int(settings.max_sends_per_day)} envios hoy.",
                429,
            )

        self.operation_id = f"op-{request.id}"
        self.user.credits_balance = int(self.user.credits_balance or 0) - self.cost
        self.user.last_send_at = self.moment
        self.user.sends_today = sends_used_today(self.user, now=self.moment) + 1
        self.user.send_day = _today(self.moment)
        _ledger(
            session,
            self.user,
            reason="free_send",
            amount=-self.cost,
            reference=self.operation_id,
        )
        self.charged = True


def _result_for_request(
    user: User,
    request,
    *,
    cost: int,
    likes: int,
    replayed: bool = False,
) -> dict:
    """Honest view of a persisted operation for the account page."""
    status = str(getattr(request, "status", "") or "")
    confirmed = bool(getattr(request, "is_confirmed", False))
    observed = getattr(request, "likes_added", None)
    return {
        "accepted": status not in {RequestStatus.RECHAZADO.value, RequestStatus.CANCELADO.value},
        "uid": getattr(request, "uid", ""),
        "region": getattr(request, "region", "") or "",
        "likes": likes,
        "cost": cost,
        "credits_balance": int(user.credits_balance or 0),
        "cooldown_seconds": int(settings.send_cooldown_seconds),
        "sends_today": int(user.sends_today or 0),
        "max_sends_per_day": int(settings.max_sends_per_day),
        "operation_id": f"op-{getattr(request, 'id', '')}",
        "status": status,
        "simulated": status == RequestStatus.SIMULADO.value,
        "confirmed": confirmed,
        "delivered_likes": int(observed or 0) if confirmed else 0,
        "observed_likes": int(observed or 0) if observed is not None else None,
        "uncertain": status == RequestStatus.INCIERTO.value,
        "refunded": status == RequestStatus.REEMBOLSADO.value,
        "measured_likes": int(observed or 0) if observed is not None else None,
        "replayed": replayed,
    }


def _active_pool_provider():
    """T-10: proveedor de medicion solo si su puerta propia lo permite."""
    from .guests.adapter import dispatch_enabled
    from .guests.provider import GuestPoolProvider

    if not dispatch_enabled():
        return None
    provider = GuestPoolProvider()
    try:
        allowed, _ = provider.gate()
    except Exception:
        return None
    return provider if allowed else None


def _settle_pool_refund(session: Session, user: User, request, *, cost: int, likes: int) -> dict:
    """T-17: si la medicion no cubre el pedido, reembolsa la fraccion no medida.

    El servicio ya clasifico la operacion leyendo el contador: ``confirmado``
    solo si el contador subio. Aqui solo se liquida el dinero de un
    ``no_confirmado`` con lectura disponible. Sin lectura no se reembolsa a
    ciegas: el barrido canonico (``refund_sweep``) decidira con su politica.
    """
    from .refunds import refund_partial

    requested = int(getattr(request, "requested_amount", 0) or likes)
    measured = getattr(request, "likes_added", None)
    result = _result_for_request(user, request, cost=cost, likes=likes)
    if measured is None:
        result["refund"] = {"refunded": False, "reason": "sin_medicion", "amount": 0}
        return result
    delivered = max(0, min(int(measured), requested))
    refund = refund_partial(
        session, int(request.id), entregados=delivered, solicitados=requested
    )
    session.refresh(request)
    result["refund"] = refund
    result["measured_likes"] = delivered
    result["status"] = str(request.status)
    result["confirmed"] = bool(request.is_confirmed)
    result["refunded"] = str(request.status) == RequestStatus.REEMBOLSADO.value
    result["credits_balance"] = int(user.credits_balance or 0)
    return result


def _refund_definite_failure(
    session: Session,
    user: User,
    request,
    charge: _CreditCharge,
) -> None:
    """Compensate a clean, definite failure with an immutable ledger reversal."""
    begin_immediate(session)
    try:
        user.credits_balance = int(user.credits_balance or 0) + charge.cost
        user.last_send_at = charge.previous_last_send
        user.sends_today = charge.previous_sends
        user.send_day = charge.previous_day
        _ledger(
            session,
            user,
            reason="free_send_reversal",
            amount=charge.cost,
            reference=charge.operation_id,
        )
        transition_request(
            session,
            request,
            RequestStatus.REEMBOLSADO,
            "Reembolso automatico: el proveedor confirmo un fallo definitivo.",
            enforce=True,
        )
        session.flush()
        session.commit()
    except Exception:
        session.rollback()
        raise


def send_likes(
    session: Session,
    user: User,
    *,
    uid: object,
    region: object,
    now: dt.datetime | None = None,
    idempotency_key: str = "",
    require_delivery: bool = False,
) -> dict:
    """Execute one free send: charge the policy cost and request its likes.

    The charge and the ``LikeRequest`` row commit together. The provider call
    happens afterwards; only a *definite* provider failure is refunded.
    An uncertain outcome is never refunded automatically because it may have
    been delivered.
    """
    moment = now or _utcnow()
    cost = max(0, int(settings.send_cost_credits))
    likes = max(0, int(settings.send_likes))

    key = str(idempotency_key or "").strip()[:40]
    operation_key = (
        f"web:{user.id}:{key}"
        if key
        else f"web:{user.id}:{moment.timestamp()}:{uuid.uuid4().hex[:12]}"
    )
    # Replay before the limits. A retry with the same key must return the
    # original outcome: if the cooldown were checked first, a request that did
    # commit but whose response was lost would come back as "wait an hour",
    # which looks like a failure and invites the user to retry again.
    if key:
        prior = (
            session.execute(
                select(LikeRequest).where(LikeRequest.idempotency_key == operation_key)
            )
            .scalars()
            .first()
        )
        if prior is not None and str(prior.actor or "") == f"user:{user.id}":
            return _result_for_request(
                user, prior, cost=cost, likes=likes, replayed=True
            )

    if require_delivery:
        # T-18: la puerta del pool se comprueba DESPUES del replay. Un reintento
        # con la misma clave devuelve su resultado original aunque la puerta se
        # haya cerrado; cobrar otra vez es lo unico que no puede pasar.
        from .boost import delivery_reason_text, pool_ready

        ready, why = pool_ready()
        if not ready:
            raise CreditError(
                "entrega_no_disponible",
                f"Entrega no disponible: {delivery_reason_text(why)}. "
                "No se ha cobrado nada.",
                409,
            )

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

    charge = _CreditCharge(user, cost=cost, moment=moment)
    pool_provider = _active_pool_provider()
    # Un simulador no puede producir una entrega: el flujo web jamas confirma
    # sobre el. Solo el pool de medicion (o un proveedor autorizado) despacha.
    force_dry = (
        True
        if pool_provider is None and str(settings.active_provider or "") == "simulated"
        else None
    )
    result = submit_request(
        session,
        uid=uid,
        region=region,
        amount=likes,
        source=RequestSource.PUBLIC_PORTAL,
        actor=f"user:{user.id}",
        idempotency_key=operation_key,
        uid_cooldown_seconds=settings.target_cooldown_seconds,
        region_optional=True,
        billing=charge,
        provider=pool_provider,
        force_dry_run=force_dry,
    )

    if result.rejection_code == "idempotencia_duplicada":
        return _result_for_request(
            user,
            result.request,
            cost=cost,
            likes=likes,
            replayed=True,
        )

    if not result.accepted:
        raise CreditError(
            result.rejection_code or "envio_rechazado",
            result.rejection_message or "El envio no fue aceptado.",
            429,
        )

    request = result.request
    status = str(getattr(request, "status", "") or "")
    if status == RequestStatus.FALLIDO.value and not result.uncertain:
        _refund_definite_failure(session, user, request, charge)
        raise CreditError(
            "envio_fallido",
            "El proveedor confirmo un fallo definitivo; los creditos fueron reembolsados.",
            502,
        )

    if pool_provider is not None and status in {
        RequestStatus.CONFIRMADO.value,
        RequestStatus.NO_CONFIRMADO.value,
    }:
        return _settle_pool_refund(session, user, request, cost=cost, likes=likes)

    return _result_for_request(user, request, cost=cost, likes=likes)


__all__ = [
    "AD_PAYLOAD_TAG",
    "AD_TOKEN_TTL_SECONDS",
    "CreditError",
    "can_send",
    "charge_pool_order",
    "claim_ad_reward",
    "cooldown_remaining",
    "issue_ad_token",
    "refund_pool_order",
    "send_likes",
    "sends_used_today",
]
