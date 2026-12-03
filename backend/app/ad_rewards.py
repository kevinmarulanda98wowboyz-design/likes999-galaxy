"""Contrato fail-closed para anuncios recompensados verificados por proveedor.

Adsterra no documenta un callback de finalización para publishers: sus formatos
web son banners, Social Bar, Native, Popunder, Smartlink e Interstitials, y el
video se sirve como VAST dentro de un reproductor. El postback documentado es
para que un anunciante reporte conversiones a Adsterra, no para que el publisher
reciba una prueba de que un usuario terminó un video.

Por eso este módulo define el contrato que un proveedor debe cumplir antes de
que Wallet 2.0 acredite monedas. ``app.rewarded_ads`` lo conecta solo cuando el
operador configura un intermediario con secreto HMAC; sin esa configuración el
endpoint responde 503. Un temporizador del navegador no es una prueba y no puede
producir un evento válido aquí.

La acreditación reutiliza ``AdClaim`` y ``CreditLedger`` de Wallet 2.0: no hay
una segunda economía ni una tabla paralela.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import credits
from .config import settings
from .db import AdClaim, User, begin_immediate

#: Etiqueta del namespace de eventos de proveedor. Evita colisiones con los
#: tokens de anuncio emitidos por ``credits.issue_ad_token``.
PROVIDER_EVENT_TAG = "ad_event"

_EVENT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
_UNIT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
_MAX_SIGNATURE_LENGTH = 128


class AdEventError(Exception):
    """Evento de anuncio rechazado con un código estable."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class AdCompletionEvent:
    """Evento que un proveedor debe entregar por un canal autenticado.

    ``signature`` debe ser un HMAC calculado por el proveedor (o por un
    intermediario autorizado) sobre ``canonical_payload``. El navegador no puede
    fabricarlo sin el secreto compartido.
    """

    provider: str
    event_id: str
    user_id: int
    unit_id: str
    completed_at: dt.datetime
    signature: str


def canonical_payload(event: AdCompletionEvent) -> str:
    """Cadena exacta que el proveedor firma. No cambiar sin versionar el contrato."""
    completed = event.completed_at
    if completed.tzinfo is None:
        completed = completed.replace(tzinfo=dt.timezone.utc)
    completed = completed.astimezone(dt.timezone.utc)
    return "\n".join(
        (
            "ad-completion-v1",
            event.provider.strip().lower(),
            event.event_id.strip(),
            str(int(event.user_id)),
            event.unit_id.strip(),
            str(int(completed.timestamp())),
        )
    )


def expected_signature(event: AdCompletionEvent, secret: str) -> str:
    """HMAC-SHA256 hex del payload canónico."""
    return hmac.new(
        secret.encode("utf-8"),
        canonical_payload(event).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_event(
    event: AdCompletionEvent,
    *,
    secret: str,
    now: dt.datetime | None = None,
    max_age_seconds: int = 300,
    allowed_providers: tuple[str, ...] = ("adsterra",),
) -> None:
    """Valida forma, proveedor, frescura y firma. No escribe nada.

    El orden importa: primero se rechaza lo que no tiene forma de evento, luego
    la ventana temporal y por último la firma. Un evento firmado pero caducado
    tampoco vale: una firma antigua no prueba una visualización reciente.
    """
    if not secret:
        raise AdEventError(
            "verificacion_no_configurada",
            "El proveedor de anuncios no tiene verificación configurada.",
            503,
        )

    provider = str(event.provider or "").strip().lower()
    if provider not in allowed_providers:
        raise AdEventError("proveedor_no_soportado", "Proveedor de anuncios no soportado.", 400)
    if not _EVENT_ID_RE.fullmatch(str(event.event_id or "")):
        raise AdEventError("evento_invalido", "El identificador del evento no es válido.", 400)
    if not _UNIT_ID_RE.fullmatch(str(event.unit_id or "")):
        raise AdEventError("evento_invalido", "La unidad del anuncio no es válida.", 400)
    if int(event.user_id) <= 0:
        raise AdEventError("evento_invalido", "El evento no identifica un usuario.", 400)

    signature = str(event.signature or "").strip().lower()
    if not signature or len(signature) > _MAX_SIGNATURE_LENGTH:
        raise AdEventError("firma_invalida", "La firma del evento no es válida.", 400)

    if event.completed_at.tzinfo is None:
        raise AdEventError(
            "evento_invalido",
            "El evento debe declarar la zona horaria de finalización.",
            400,
        )
    moment = now or dt.datetime.now(dt.timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    completed = event.completed_at.astimezone(dt.timezone.utc)
    # Un pequeño margen cubre desfase de reloj entre proveedor y servidor; una
    # finalización muy futura no es un evento completado.
    if completed > moment + dt.timedelta(seconds=30):
        raise AdEventError("evento_futuro", "El evento aún no ha ocurrido.", 400)
    age = (moment - completed).total_seconds()
    if age > max(0, int(max_age_seconds)):
        raise AdEventError("evento_caducado", "El evento ha caducado.", 400)

    if not hmac.compare_digest(signature, expected_signature(event, secret)):
        raise AdEventError("firma_invalida", "La firma del evento no es válida.", 400)


def claim_verified_ad_reward(
    session: Session,
    user: User,
    event: AdCompletionEvent,
    *,
    secret: str,
    now: dt.datetime | None = None,
    max_age_seconds: int = 300,
) -> int:
    """Acredita una sola vez un evento de proveedor verificado.

    Reutiliza ``ad_claims`` (clave primaria = digest del evento) y el ledger de
    Wallet 2.0. La comprobación del tope y el abono ocurren dentro de
    ``BEGIN IMMEDIATE``, igual que en el flujo de anuncio simulado.
    """
    verify_event(
        event,
        secret=secret,
        now=now,
        max_age_seconds=max_age_seconds,
    )
    if int(event.user_id) != int(user.id):
        raise AdEventError("usuario_no_coincide", "El evento no pertenece a esta cuenta.", 400)

    provider = event.provider.strip().lower()
    event_id = event.event_id.strip()
    digest = hashlib.sha256(
        f"{PROVIDER_EVENT_TAG}:{provider}:{event_id}".encode("utf-8")
    ).hexdigest()
    reward = max(0, int(settings.ad_reward_credits))
    cap = max(0, int(settings.ad_max_per_day))
    moment = now or dt.datetime.now(dt.timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    start = moment.astimezone(dt.timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    begin_immediate(session)
    try:
        if session.get(AdClaim, digest) is not None:
            session.rollback()
            raise AdEventError("evento_ya_usado", "Este anuncio ya se cobró.", 409)
        if cap > 0:
            claimed = int(
                session.execute(
                    select(func.count())
                    .select_from(AdClaim)
                    .where(AdClaim.user_id == user.id, AdClaim.created_at >= start)
                ).scalar_one()
            )
            if claimed >= cap:
                session.rollback()
                raise AdEventError(
                    "limite_anuncios",
                    f"Alcanzaste el límite de {cap} anuncios recompensados hoy.",
                    429,
                )
        user.credits_balance = int(user.credits_balance or 0) + reward
        session.add(AdClaim(token_digest=digest, user_id=user.id, credits=reward))
        credits._ledger(
            session,
            user,
            reason="ad_reward",
            amount=reward,
            reference=f"{provider}:{event_id}",
        )
        session.flush()
        session.commit()
    except IntegrityError:
        session.rollback()
        raise AdEventError("evento_ya_usado", "Este anuncio ya se cobró.", 409)
    except AdEventError:
        raise
    except Exception:
        session.rollback()
        raise
    return reward


__all__ = [
    "AdCompletionEvent",
    "AdEventError",
    "canonical_payload",
    "claim_verified_ad_reward",
    "expected_signature",
    "verify_event",
]
