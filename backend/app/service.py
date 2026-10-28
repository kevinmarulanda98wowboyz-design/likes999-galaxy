"""Request orchestration.

Pipeline for every submission:

1. Validate input (uid, region, amount).
2. Enforce deduplication and rate limits.
3. Persist the request as ``solicitado``.
4. Read the counter *before* (best effort; ``None`` if unreadable).
5. Dispatch to the active provider (dry run unless explicitly enabled).
6. Read the counter *after*.
7. Decide the final status from evidence, never from the provider's claim.

Step 7 is the whole point: ``ACEPTADO`` from a provider only ever yields
``enviado`` or ``no_confirmado``. ``confirmado`` requires a measured increase.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import LikeRequest, AuditEvent, begin_immediate
from .domain import (
    ProviderOutcome,
    RequestSource,
    RequestStatus,
    VerificationOutcome,
)
from .providers import ProviderError, dispatch_allowed, get_provider
from .providers.gateway import can_confirm
from .validation import (
    ValidationError,
    normalize_amount,
    normalize_region,
    normalize_uid,
    redact,
)


@dataclass
class SubmitResult:
    request: LikeRequest
    accepted: bool
    rejection_code: str = ""
    rejection_message: str = ""


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


#: Serialises the "read limits, then insert" section of ``submit_request``.
#:
#: The idempotency lookup and every rate-limit check are read-then-write: they
#: count existing rows and then insert a new one. Under concurrency (two
#: workers, or two threads in one process) both callers can read the same
#: count, both pass, and both insert, which duplicates a request and defeats
#: the cooldown.
#:
#: This lock is now only an *optimisation*, not the guarantee. The database is
#: the authority: ``BEGIN IMMEDIATE`` (see ``db._harden_sqlite``) serialises the
#: read-then-write section across connections and processes, and the partial
#: unique index on ``idempotency_key`` rejects a duplicate outright. The lock
#: stays because it avoids a retry under load and keeps a single process from
#: contending with itself, but correctness no longer depends on it.
_DISPATCH_LOCK = threading.Lock()


def _add_event(session: Session, req: LikeRequest, to_status: str, detail: str = "") -> None:
    session.add(
        AuditEvent(
            request_id=req.id,
            from_status=req.status,
            to_status=to_status,
            detail=detail,
        )
    )


def _transition(session: Session, req: LikeRequest, status: RequestStatus, detail: str = "") -> None:
    previous = req.status
    req.status = status.value
    req.updated_at = _utcnow()
    session.add(
        AuditEvent(
            request_id=req.id,
            from_status=previous,
            to_status=status.value,
            detail=detail,
        )
    )


def _check_limits(session: Session, uid: str, region: str, client_ip: str) -> tuple[str, str]:
    """Return ("", "") if allowed, else a (code, message) rejection pair.

    Only requests that were actually accepted (not rejected) count towards the
    limits, so a flood of invalid input cannot lock out legitimate users.
    """
    now = _utcnow()
    #: Every accepted request counts, whatever its final outcome. A request that
    #: was merely accepted (even if the provider later failed) consumed a slot,
    #: so counting only "successful" states would let a client retry forever.
    accepted_states = [
        RequestStatus.SOLICITADO.value,
        RequestStatus.ENVIADO.value,
        RequestStatus.CONFIRMADO.value,
        RequestStatus.NO_CONFIRMADO.value,
        RequestStatus.SIMULADO.value,
        RequestStatus.FALLIDO.value,
    ]

    # Cooldown between two accepted requests for the same uid+region.
    if settings.dedup_cooldown_seconds > 0:
        cooldown_start = now - dt.timedelta(seconds=settings.dedup_cooldown_seconds)
        recent = session.execute(
            select(func.count(LikeRequest.id)).where(
                LikeRequest.uid == uid,
                LikeRequest.region == region,
                LikeRequest.created_at >= cooldown_start,
                LikeRequest.status.in_(accepted_states),
            )
        ).scalar()
        if recent:
            return (
                "duplicado_en_espera",
                "Ya existe una solicitud reciente para este UID y region. "
                f"Espera {settings.dedup_cooldown_seconds} segundos.",
            )

    day_start = now - dt.timedelta(hours=24)
    per_uid = session.execute(
        select(func.count(LikeRequest.id)).where(
            LikeRequest.uid == uid,
            LikeRequest.created_at >= day_start,
            LikeRequest.status.in_(accepted_states),
        )
    ).scalar()
    if per_uid >= settings.max_requests_per_uid_per_day:
        return (
            "limite_uid",
            f"Se alcanzo el limite de {settings.max_requests_per_uid_per_day} "
            "solicitudes por UID en 24h.",
        )

    hour_start = now - dt.timedelta(hours=1)
    if client_ip:
        per_ip = session.execute(
            select(func.count(LikeRequest.id)).where(
                LikeRequest.client_ip == client_ip,
                LikeRequest.created_at >= hour_start,
                LikeRequest.status.in_(accepted_states),
            )
        ).scalar()
        if per_ip >= settings.max_requests_per_ip_per_hour:
            return (
                "limite_ip",
                f"Se alcanzo el limite de {settings.max_requests_per_ip_per_hour} "
                "solicitudes por hora desde esta direccion.",
            )

    global_count = session.execute(
        select(func.count(LikeRequest.id)).where(
            LikeRequest.created_at >= hour_start,
            LikeRequest.status.in_(accepted_states),
        )
    ).scalar()
    if global_count >= settings.max_requests_global_per_hour:
        return (
            "limite_global",
            "El servicio alcanzo su limite global de solicitudes por hora.",
        )

    return ("", "")


def _record_rejection(
    session: Session,
    uid: str,
    region: str,
    client_ip: str,
    code: str,
    message: str,
    actor: str = "",
    source: RequestSource = RequestSource.API_CLIENT,
) -> LikeRequest:
    provider = None
    try:
        provider = get_provider(settings.active_provider)
    except ProviderError:
        provider = None
    req = LikeRequest(
        uid=uid,
        region=region,
        status=RequestStatus.RECHAZADO.value,
        provider=provider.key if provider else settings.active_provider,
        provider_version=provider.version if provider else "",
        source=source.value,
        client_ip=client_ip,
        actor=actor,
        error_code=code,
        error_message=message,
    )
    session.add(req)
    session.flush()
    _add_event(session, req, RequestStatus.RECHAZADO.value, f"{code}: {message}")
    session.commit()
    return req


def submit_request(
    session: Session,
    *,
    uid: object,
    region: object,
    amount: object = 0,
    client_ip: str = "",
    source: RequestSource = RequestSource.API_CLIENT,
    force_dry_run: bool | None = None,
    actor: str = "",
    idempotency_key: str = "",
) -> SubmitResult:
    """Run the full pipeline for one like request."""

    dry_run = settings.dry_run if force_dry_run is None else force_dry_run
    try:
        provider = get_provider(settings.active_provider)
    except ProviderError as exc:
        # A misconfigured active provider is a deployment problem, not a client
        # error. Reject the request cleanly instead of letting the exception
        # escape as a 500.
        req = _record_rejection(
            session,
            str(uid)[:32] if uid is not None else "",
            str(region).upper()[:8] if region else "",
            client_ip,
            "proveedor_no_configurado",
            str(exc),
            actor=actor,
            source=source,
        )
        return SubmitResult(
            request=req,
            accepted=False,
            rejection_code="proveedor_no_configurado",
            rejection_message=str(exc),
        )

    # Everything from the idempotency lookup to the insert is read-then-write.
    # Two independent guarantees keep it correct:
    #   * ``begin_immediate`` takes SQLite's write lock up front, so concurrent
    #     admissions serialise across connections *and* processes;
    #   * the partial unique index on ``idempotency_key`` rejects a duplicate
    #     outright if anything still slips through.
    # The process lock below is a cheap extra so one process does not contend
    # with itself. It is taken *before* the database lock so a thread never
    # holds the write lock while waiting on the process lock. Correctness does
    # not depend on it.
    with _DISPATCH_LOCK:
        begin_immediate(session)
        # 0. Idempotency: a repeated key returns the original request untouched.
        #    Checked before validation so a retry of a malformed request is also
        #    collapsed rather than recorded twice.
        idem = str(idempotency_key or "").strip()[:64]
        if idem:
            prior = session.execute(
                select(LikeRequest).where(LikeRequest.idempotency_key == idem)
            ).scalars().first()
            if prior is not None:
                # Release the IMMEDIATE write lock before returning; nothing
                # was written, so this just closes the transaction. With
                # ``expire_on_commit=False`` the returned row stays usable.
                session.commit()
                return SubmitResult(
                    request=prior,
                    accepted=False,
                    rejection_code="idempotencia_duplicada",
                    rejection_message=(
                        "Ya existe una solicitud con esta clave de idempotencia; "
                        "se devuelve la original."
                    ),
                )

        # 1. Validate.
        try:
            norm_uid = normalize_uid(uid)
            norm_region = normalize_region(region)
            norm_amount = normalize_amount(amount)
        except ValidationError as exc:
            # Record the attempt for abuse auditing, with values truncated to the
            # column sizes so malformed input cannot break persistence.
            req = _record_rejection(
                session,
                uid=str(uid)[:32] if uid is not None else "",
                region=str(region).upper()[:8] if region else "",
                client_ip=client_ip,
                code=exc.code,
                message=exc.message,
                actor=actor,
                source=source,
            )
            return SubmitResult(
                request=req,
                accepted=False,
                rejection_code=exc.code,
                rejection_message=exc.message,
            )

        # 2. Limits and dedup.
        code, message = _check_limits(session, norm_uid, norm_region, client_ip)
        if code:
            req = _record_rejection(
                session, norm_uid, norm_region, client_ip, code, message, actor=actor, source=source
            )
            return SubmitResult(
                request=req, accepted=False, rejection_code=code, rejection_message=message
            )

        # Phase 3 safety gate: a *real* side effect requires an explicitly
        # authorized adapter with a verifiable reference. Fail closed. The gate
        # only applies when we are actually about to send something.
        if not dry_run:
            allowed, reason = dispatch_allowed(provider)
            if not allowed:
                req = _record_rejection(
                    session,
                    norm_uid,
                    norm_region,
                    client_ip,
                    "proveedor_no_autorizado",
                    reason,
                    actor=actor,
                    source=source,
                )
                return SubmitResult(
                    request=req,
                    accepted=False,
                    rejection_code="proveedor_no_autorizado",
                    rejection_message=reason,
                )

        # 3. Persist as solicitado.
        req = LikeRequest(
            uid=norm_uid,
            region=norm_region,
            status=RequestStatus.SOLICITADO.value,
            provider=provider.key,
            provider_version=provider.version,
            source=source.value,
            requested_amount=norm_amount,
            client_ip=client_ip,
            actor=actor,
            idempotency_key=idem,
        )
        session.add(req)
        try:
            session.flush()
            _add_event(
                session, req, RequestStatus.SOLICITADO.value, "Solicitud validada y aceptada."
            )
            # Commit *inside* the lock. A flush alone is invisible to another
            # connection, so the next caller would still read the old counts and
            # admit a duplicate. Committing here makes the row visible to the
            # dedup/limit queries that the following caller runs under the lock.
            session.commit()
        except IntegrityError:
            # The partial unique index is the authority, not the process lock.
            # This fires when another process (which the lock cannot see) won
            # the race for the same key. Roll back and return the winner, the
            # same result a sequential duplicate would produce.
            session.rollback()
            prior = session.execute(
                select(LikeRequest).where(LikeRequest.idempotency_key == idem)
            ).scalars().first()
            if prior is None:
                raise
            return SubmitResult(
                request=prior,
                accepted=False,
                rejection_code="idempotencia_duplicada",
                rejection_message=(
                    "Ya existe una solicitud con esta clave de idempotencia; "
                    "se devuelve la original."
                ),
            )

    # 4. Read counter before (best effort).
    before = None
    if provider.supports_reading and not dry_run:
        try:
            before = provider.read_counter(norm_uid, norm_region).likes
        except ProviderError as exc:
            _add_event(session, req, RequestStatus.SOLICITADO.value, f"Lectura previa fallo: {exc.code}")
    req.likes_before = before

    # 5. Dispatch.
    try:
        result = provider.request_likes(norm_uid, norm_region, norm_amount, dry_run=dry_run)
    except ProviderError as exc:
        req.provider_outcome = ProviderOutcome.ERROR.value
        req.error_code = exc.code
        req.error_message = exc.message
        req.latency_ms = None
        _transition(session, req, RequestStatus.FALLIDO, f"Proveedor: {exc.code}")
        session.commit()
        return SubmitResult(request=req, accepted=True)

    req.provider_outcome = result.outcome.value
    req.http_status = result.http_status
    req.latency_ms = result.latency_ms
    req.error_code = result.error_code
    req.error_message = result.error_message
    req.response_excerpt = json.dumps(redact(result.raw_response), ensure_ascii=False)[:2000]

    if result.outcome == ProviderOutcome.SIMULADO:
        _transition(session, req, RequestStatus.SIMULADO, "Modo simulacion: no se envio nada.")
        session.commit()
        return SubmitResult(request=req, accepted=True)

    if result.outcome in {ProviderOutcome.RECHAZADO, ProviderOutcome.ERROR}:
        _transition(session, req, RequestStatus.FALLIDO, f"Proveedor: {result.error_code}")
        session.commit()
        return SubmitResult(request=req, accepted=True)

    # 6. Accepted -> dispatched. Read counter after.
    _transition(session, req, RequestStatus.ENVIADO, "El proveedor acepto la operacion.")

    after = None
    if provider.supports_reading and not dry_run:
        try:
            after = provider.read_counter(norm_uid, norm_region).likes
        except ProviderError as exc:
            _add_event(session, req, RequestStatus.ENVIADO.value, f"Lectura posterior fallo: {exc.code}")
    req.likes_after = after

    # 7. Decide from evidence only.
    #
    # The counter reading above comes from `provider.read_counter`, i.e. the
    # same adapter that just dispatched. That is a self-report unless the
    # provider declares INDEPENDENT_VERIFICATION. The gateway decides whether
    # the reading may be treated as independent; when it may not, the delta is
    # recorded but the request cannot be confirmed.
    confirmation = can_confirm(provider.declared_capabilities())

    if before is None or after is None:
        req.verification_outcome = VerificationOutcome.NO_VERIFICABLE.value
        _transition(
            session,
            req,
            RequestStatus.NO_CONFIRMADO,
            "No fue posible verificar el contador antes/despues.",
        )
    elif after > before and not confirmation.allowed:
        req.likes_added = after - before
        req.verification_outcome = VerificationOutcome.NO_INDEPENDIENTE.value
        _transition(
            session,
            req,
            RequestStatus.NO_CONFIRMADO,
            "El contador aumento, pero la unica lectura proviene del proveedor "
            f"que despacho ({confirmation.reason}); no cuenta como verificacion "
            "independiente.",
        )
    elif after > before:
        req.likes_added = after - before
        req.verification_outcome = VerificationOutcome.CONFIRMADO.value
        _transition(
            session,
            req,
            RequestStatus.CONFIRMADO,
            f"Verificado: +{after - before} likes ({before} -> {after}).",
        )
    else:
        req.likes_added = 0
        req.verification_outcome = VerificationOutcome.SIN_CAMBIO.value
        _transition(
            session,
            req,
            RequestStatus.NO_CONFIRMADO,
            f"El proveedor reporto exito pero el contador no cambio ({before} -> {after}).",
        )

    session.commit()
    return SubmitResult(request=req, accepted=True)
