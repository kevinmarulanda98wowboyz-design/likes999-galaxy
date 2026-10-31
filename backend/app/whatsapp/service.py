"""M66 — Interpretacion de comandos de WhatsApp y coordinacion con el dominio.

El controlador HTTP **no** toca la base de datos: llama a este servicio, que
reutiliza los servicios de dominio existentes:

* ``STATUS`` -> :func:`app.licenses.license_view` (licencia del cliente vinculado).
* ``LIKE``   -> :meth:`app.repository.BaseRepository.admit_order`, **el mismo**
  servicio canonico que ``POST /api/orders``. No existe una segunda logica de
  creacion de ordenes.

Semantica honesta: una orden aceptada por el simulador es ``simulated=true`` y
``confirmed=false``. El bot nunca afirma que se entregaron likes reales.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..brand import BRAND
from ..db import ApiClient
from ..licenses import LicenseError, check_license, license_view
from ..repository import BaseRepository
from ..validation import ValidationError, normalize_amount, normalize_region, normalize_uid
from .commands import parse_command, plan_command, render_reply

logger = logging.getLogger(__name__)

#: Comandos aceptados.
CMD_STATUS = "STATUS"
CMD_LIKE = "LIKE"


@dataclass
class CommandResult:
    """Resultado de procesar un comando, listo para renderizar."""

    #: Codigo estable para auditoria; sin datos personales.
    code: str = ""
    #: Texto a enviar (o que se habria enviado). Sin secretos.
    reply: str = ""
    #: True solo si la orden quedo admitida por el simulador. Nunca "likes reales".
    accepted: bool = False
    simulated: bool = True
    confirmed: bool = False
    #: Datos no sensibles utiles para pruebas (uid, region, cuota...).
    details: dict = field(default_factory=dict)


def _parse_status(message: str) -> bool:
    """True si el mensaje es el comando STATUS (case-insensitive, espacios)."""
    return message.strip().lower() == CMD_STATUS.lower()


def _parse_like(message: str) -> tuple[str, str, int] | None:
    """Extrae ``(uid, region, cantidad)`` de ``LIKE <uid> <region> [cantidad]``.

    Devuelve ``None`` si no es un comando LIKE bien formado. Reutiliza las mismas
    definiciones de UID/region que el resto del proyecto; no inventa reglas.
    """
    parts = message.strip().split()
    if not parts or parts[0].lower() != CMD_LIKE.lower():
        return None
    if len(parts) < 3 or len(parts) > 4:
        return None
    try:
        uid = normalize_uid(parts[1])
        region = normalize_region(parts[2])
        amount = normalize_amount(int(parts[3])) if len(parts) == 4 else 0
    except (ValidationError, ValueError):
        return None
    return uid, region, amount


def _format_license_reply(view, *, now: dt.datetime) -> str:
    """Render del panel de licencia. Nunca declara ACTIVA si no lo esta."""
    status_label = {
        "active": "ACTIVA",
        "expired": "VENCIDA",
        "revoked": "REVOCADA",
        "suspended": "SUSPENDIDA",
    }.get(view.status, view.status.upper())

    lines = [
        f"📱 {BRAND.full_name} — PANEL DE LICENCIA",
        f"🔑 Plan: {view.plan_tier}",
        f"📊 Estado: {status_label}",
    ]
    if view.expires_at:
        lines.append(f"🗓️ Expiración: {view.expires_at}")
        # Tiempo restante calculado desde el vencimiento real, no con 365 fijo.
        try:
            expiry = dt.datetime.fromisoformat(view.expires_at)
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=dt.timezone.utc)
            remaining = expiry - now
            days = max(0, remaining.days)
            lines.append(f"⏳ Restante: {days} días")
        except ValueError:
            pass
    lines.append(f"⚡ Cuota: {view.reserved_today} / {view.daily_limit}")
    lines.append("🧪 Modo: SIMULADO")
    return "\n".join(lines)


def handle_status(
    session: Session, client: ApiClient, *, now: dt.datetime | None = None
) -> CommandResult:
    """STATUS: devuelve **solo** la licencia del cliente vinculado."""
    moment = now or dt.datetime.now(dt.timezone.utc)
    try:
        check_license(client, now=moment)
    except LicenseError as exc:
        # Se informa el estado real sin declarar una licencia activa.
        view = license_view(client, now=moment)
        return CommandResult(
            code=exc.code.value if hasattr(exc.code, "value") else str(exc.code),
            reply=_format_license_reply(view, now=moment),
            details={"status": view.status},
        )
    view = license_view(client, now=moment)
    return CommandResult(
        code="STATUS_OK",
        reply=_format_license_reply(view, now=moment),
        details={
            "status": view.status,
            "plan_tier": view.plan_tier,
            "remaining_today": view.remaining_today,
        },
    )


def handle_like(
    session: Session,
    client: ApiClient,
    repo: BaseRepository,
    message: str,
    *,
    idempotency_key: str = "",
    now: dt.datetime | None = None,
) -> CommandResult:
    """LIKE: admite una orden a traves del servicio canonico de ordenes."""
    moment = now or dt.datetime.now(dt.timezone.utc)
    parsed = _parse_like(message)
    if parsed is None:
        return CommandResult(
            code="FORMATO_INVALIDO",
            reply="❌ Formato inválido. Usa: LIKE <UID> <REGION> [CANTIDAD]",
        )
    uid, region, amount = parsed

    try:
        check_license(client, now=moment)
    except LicenseError as exc:
        code = exc.code.value if hasattr(exc.code, "value") else str(exc.code)
        friendly = {
            "LICENSE_EXPIRED": "🔒 Tu licencia está vencida.",
            "LICENSE_REVOKED": "🔒 Tu licencia ha sido revocada.",
            "LICENSE_SUSPENDED": "⏸️ Tu licencia está suspendida.",
        }.get(code, "🔒 Licencia no válida.")
        return CommandResult(code=code, reply=friendly)

    admission = repo.admit_order(
        client=client,
        uid=uid,
        region=region,
        amount=amount,
        idempotency_key=idempotency_key,
        now=moment,
    )

    if admission.code == "IDEMPOTENCY_CONFLICT":
        return CommandResult(
            code=admission.code,
            reply="♻️ Esa solicitud ya se registró con datos distintos.",
        )
    if admission.replayed:
        return CommandResult(
            code="SOLICITUD_DUPLICADA",
            reply="♻️ Solicitud duplicada: ya estaba registrada, no se cobró de nuevo.",
            details={"order_id": admission.request.id if admission.request else None},
        )
    if not admission.accepted:
        friendly = {
            "TARGET_COOLDOWN_ACTIVE": "⏳ Cooldown activo para ese UID. Intenta más tarde.",
            "DAILY_QUOTA_EXCEEDED": "📉 Cuota diaria agotada.",
            "LICENSE_EXPIRED": "🔒 Tu licencia está vencida.",
            "LICENSE_REVOKED": "🔒 Tu licencia ha sido revocada.",
            "LICENSE_SUSPENDED": "⏸️ Tu licencia está suspendida.",
            "uid_longitud_invalida": "❌ UID inválido.",
            "region_no_soportada": "❌ Región no soportada.",
            "cantidad_invalida": "❌ Cantidad inválida.",
            "cantidad_excesiva": "❌ Cantidad por encima del máximo.",
            "uid_requerido": "❌ UID requerido.",
            "region_invalida": "❌ Región inválida.",
            "region_requerida": "❌ Región requerida.",
        }.get(admission.code, "⚠️ No se pudo aceptar la solicitud.")
        return CommandResult(code=admission.code or "RECHAZADA", reply=friendly)

    return CommandResult(
        code="ACEPTADA_SIMULADA",
        reply=(
            "✅ Solicitud aceptada por el simulador. "
            "No se han confirmado likes reales."
        ),
        accepted=True,
        simulated=True,
        confirmed=False,
        details={
            "order_id": admission.request.id if admission.request else None,
            "reserved_today": admission.reserved_today,
        },
    )


def handle_message(
    session: Session,
    client: ApiClient,
    repo: BaseRepository,
    message: str,
    *,
    idempotency_key: str = "",
    now: dt.datetime | None = None,
) -> CommandResult:
    """Punto de entrada: enruta el mensaje al comando correspondiente."""
    if _parse_status(message):
        return handle_status(session, client, now=now)
    if message.strip().lower().startswith(CMD_LIKE.lower()):
        return handle_like(
            session, client, repo, message, idempotency_key=idempotency_key, now=now
        )
    # El resto cae al parser/planificador historico (ayuda, /like, etc.).
    parsed = parse_command(message)
    plan = plan_command(parsed, resolver=None, send_enabled=False)
    return CommandResult(
        code=parsed.error_code or "COMANDO_NO_RECONOCIDO",
        reply=render_reply(plan),
    )


@dataclass
class WebhookStats:
    """Conteo de un POST del webhook. Sin datos personales."""

    received: int = 0
    processed: int = 0
    duplicated: int = 0
    rejected: int = 0


def process_webhook(
    session: Session,
    repo: BaseRepository,
    payload,
    sender,
    *,
    now: dt.datetime | None = None,
) -> WebhookStats:
    """Procesa un evento ya autenticado y validado con Pydantic.

    Para cada mensaje de texto:

    1. Resuelve el cliente autorizado por el numero (identidad explicita).
    2. Reclama el ``event_id`` para idempotencia **antes** de ejecutar.
    3. Ejecuta el comando a traves del servicio canonico.
    4. Registra el resultado y (en el adaptador simulado) "envia" la respuesta.

    Un remitente no autorizado no ejecuta ningun comando. Los eventos repetidos no
    vuelven a ejecutarse. **No se realiza ninguna llamada externa.**
    """
    from .idempotency import EventAlreadySeen, claim_event, finalize_event
    from .identity import resolve_client

    moment = now or dt.datetime.now(dt.timezone.utc)
    stats = WebhookStats()

    for entry in payload.entry:
        for change in entry.changes:
            value = change.value
            if value is None:
                continue
            for message in value.messages:
                stats.received += 1
                if message.type and message.type != "text":
                    stats.rejected += 1
                    continue
                event_id = message.id
                if not event_id:
                    # Sin id fiable no se deduce identidad del texto: se rechaza.
                    stats.rejected += 1
                    continue
                try:
                    claim_event(session, event_id)
                except EventAlreadySeen:
                    stats.duplicated += 1
                    continue

                client = resolve_client(session, message.from_)
                if client is None:
                    finalize_event(
                        session, event_id, outcome="rechazado", result_code="NO_AUTORIZADO"
                    )
                    stats.rejected += 1
                    continue

                text = (message.text.body if message.text else "") or ""
                result = handle_message(
                    session,
                    client,
                    repo,
                    text,
                    idempotency_key=event_id,
                    now=moment,
                )
                finalize_event(
                    session, event_id, outcome="procesado", result_code=result.code
                )
                stats.processed += 1
                # Adaptador simulado: registra la respuesta, no la envia.
                sender.send(message.from_, result.reply)

    return stats


__all__ = [
    "CMD_LIKE",
    "CMD_STATUS",
    "CommandResult",
    "WebhookStats",
    "handle_like",
    "handle_message",
    "handle_status",
    "process_webhook",
]
