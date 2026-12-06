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
from typing import Callable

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
from .event_trace import EventKind, EventTracer, Provenance
from .evidence import DispatchEvidence, evidence_from_dispatch
from .operation_state import transition_request
from .providers import ProviderError, dispatch_allowed, get_provider
from .providers.base import LikeProvider
from .providers.gateway import ErrorClass, can_confirm, classify_error
from .validation import (
    ValidationError,
    normalize_amount,
    normalize_region,
    normalize_region_optional,
    normalize_uid,
    redact,
)


class BillingRejected(Exception):
    """A financial rule refused the operation before it was persisted.

    It is defined here (not in ``credits``) so the central pipeline can abort
    the same transaction without importing the credits module, which imports
    this one.
    """

    def __init__(self, code: str, message: str, status_code: int = 402) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass
class SubmitResult:
    request: LikeRequest
    accepted: bool
    rejection_code: str = ""
    rejection_message: str = ""
    #: Ordered, secret-free trace of the operation (see ``app.event_trace``).
    trace: tuple[dict, ...] = ()
    #: Where the data in this operation came from: ``sandbox``/``cache``/``real``.
    provenance: str = ""
    #: The typed evidence behind the dispatch, if any. Its *kind* decides
    #: whether the result could ever be confirmed.
    evidence: DispatchEvidence | None = None
    #: Safe to retry because the provider error is known to have had no effect.
    retryable: bool = False
    #: The external outcome is unknown; never retry automatically.
    uncertain: bool = False
    #: True only when the provider was deliberately simulated.
    simulated: bool = False
    #: True only when independent evidence confirms the delivery.
    confirmed: bool = False


def _provenance_for(provider: LikeProvider, dry_run: bool) -> Provenance:
    """Where the operation's data comes from.

    A dry run, or any provider that does not perform real side effects, is a
    sandbox: the trace must say so, so a simulated run is never read as a real
    integration.
    """
    if dry_run or not provider.performs_real_side_effects:
        return Provenance.SANDBOX
    return Provenance.REAL


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _dispatch_trace_for(outcome: ProviderOutcome) -> tuple[str, str]:
    """The trace state and note for a dispatch, per the provider's real outcome.

    ``enviado`` ("sent") is reserved for outcomes that actually reached the
    provider. A simulated run, a rejection or an error must not claim it.
    """
    if outcome is ProviderOutcome.SIMULADO:
        return RequestStatus.SIMULADO.value, "Modo simulacion: no se envio nada."
    if outcome is ProviderOutcome.ACEPTADO:
        return RequestStatus.ENVIADO.value, "El proveedor acepto la operacion."
    if outcome is ProviderOutcome.RECHAZADO:
        return RequestStatus.FALLIDO.value, "El proveedor rechazo la operacion."
    return RequestStatus.INCIERTO.value, "El proveedor no confirmo el resultado."


def _new_correlation_id() -> str:
    """A short, non-guessable id grouping one operation's trace events.

    It is a correlation label, not a secret: it names an operation, it does not
    authenticate anything.
    """
    import uuid

    return uuid.uuid4().hex[:16]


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
    """Append the historical compact transition.

    The synchronous path deliberately keeps its exact old trail. The worker
    uses the guarded transitions in :mod:`app.operation_state` instead.
    """
    transition_request(session, req, status, detail, enforce=False)


def _failure_status(error_code: str, http_status: int | None = None) -> RequestStatus:
    """Pick the lifecycle status for a provider/transport failure.

    An ``INCIERTO`` error (timeout, dropped connection, or a 5xx produced after
    the side effect may have been applied) means the operation may or may not
    have reached the provider. Recording it as ``fallido`` would state a
    confirmed failure the evidence does not support, so it becomes
    ``incierto`` instead. Every other failure is a confirmed ``fallido``.
    """
    if classify_error(error_code, http_status) is ErrorClass.INCIERTO:
        return RequestStatus.INCIERTO
    return RequestStatus.FALLIDO


def _check_limits(
    session: Session,
    uid: str,
    region: str,
    client_ip: str,
    *,
    uid_cooldown_seconds: int = 0,
) -> tuple[str, str]:
    """Return ("", "") if allowed, else a (code, message) rejection pair.

    Only requests that were actually accepted (not rejected) count towards the
    limits, so a flood of invalid input cannot lock out legitimate users.

    ``uid_cooldown_seconds`` > 0 adds the strict per-UID cooldown the public
    route advertises: one accepted request per UID per window, whatever the
    region. It runs inside the caller's ``BEGIN IMMEDIATE`` section, so two
    concurrent callers cannot both read "free" and both write.
    """
    now = _utcnow()
    #: Every accepted request counts, whatever its final outcome. A request that
    #: was merely accepted (even if the provider later failed) consumed a slot,
    #: so counting only "successful" states would let a client retry forever.
    accepted_states = [
        RequestStatus.SOLICITADO.value,
        RequestStatus.PROCESANDO.value,
        RequestStatus.DESPACHANDO.value,
        RequestStatus.ENVIADO.value,
        RequestStatus.ESPERANDO_VERIFICACION.value,
        RequestStatus.CONFIRMADO.value,
        RequestStatus.NO_CONFIRMADO.value,
        RequestStatus.SIMULADO.value,
        RequestStatus.FALLIDO.value,
        RequestStatus.INCIERTO.value,
        RequestStatus.CANCELADO.value,
        RequestStatus.REEMBOLSADO.value,
    ]

    # Strict per-UID cooldown (public route): UID-only, so changing the region
    # cannot sidestep it. Checked first because it is the strongest control.
    if uid_cooldown_seconds > 0:
        uid_cutoff = now - dt.timedelta(seconds=uid_cooldown_seconds)
        recent_uid = session.execute(
            select(func.count(LikeRequest.id)).where(
                LikeRequest.uid == uid,
                LikeRequest.created_at >= uid_cutoff,
                LikeRequest.status.in_(accepted_states),
            )
        ).scalar()
        if recent_uid:
            hours = uid_cooldown_seconds // 3600
            return (
                "TARGET_COOLDOWN_ACTIVE",
                "Este UID ya tiene una solicitud reciente. "
                f"Espera {hours} horas ({uid_cooldown_seconds} segundos). "
                "(Proteccion propia contra duplicados y abuso.)",
            )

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
    uid_cooldown_seconds: int | None = None,
    region_optional: bool = False,
    billing: Callable[[Session, LikeRequest], None] | None = None,
    provider: LikeProvider | None = None,
) -> SubmitResult:
    """Run the full pipeline for one like request.

    ``region_optional`` (default ``False``) keeps the strict contract for every
    existing caller: a missing region is a rejection. The account "potenciar"
    flow opts in, because there the user only has to give a UID; an empty region
    is stored as "no declarada" and is never replaced by a guessed one.

    ``uid_cooldown_seconds`` overrides the strict per-UID cooldown for this
    call. ``None`` (the default) means "no extra cooldown beyond the configured
    dedup window", which keeps the direct API path unchanged. The public route
    passes the configured 24 h value explicitly.

    ``billing`` runs inside the same ``BEGIN IMMEDIATE`` transaction, after the
    request row is flushed and before it is committed. It is how the web flow
    deducts credits atomically with the operation: if the callback raises
    :class:`BillingRejected`, the operation is rolled back and nothing is
    charged. API and portal callers pass ``None`` because their commercial
    model is license/quota based, not account credits.
    """

    dry_run = settings.dry_run if force_dry_run is None else force_dry_run
    try:
        provider = provider or get_provider(settings.active_provider)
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

    # A trace of this operation, with explicit provenance. It is created once
    # the provider is known: a dry run or a non-side-effecting provider is a
    # *sandbox*, and the trace must say so.
    idem = str(idempotency_key or "").strip()[:64]
    tracer = EventTracer(correlation_id=idem or f"op-{_new_correlation_id()}")
    prov = _provenance_for(provider, dry_run)
    evidence: DispatchEvidence | None = None

    def _finish(req: LikeRequest, *, accepted: bool, code: str = "", message: str = "") -> SubmitResult:
        return SubmitResult(
            request=req,
            accepted=accepted,
            rejection_code=code,
            rejection_message=message,
            trace=tuple(tracer.to_list()),
            provenance=prov.value,
            evidence=evidence,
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
        #    collapsed rather than recorded twice. ``idem`` is normalised above,
        #    before the lock, so the tracer's correlation id agrees with it.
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
            norm_region = (
                normalize_region_optional(region)
                if region_optional
                else normalize_region(region)
            )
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
        code, message = _check_limits(
            session,
            norm_uid,
            norm_region,
            client_ip,
            uid_cooldown_seconds=int(uid_cooldown_seconds or 0),
        )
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
            if not allowed and _pool_gate_ok(provider):
                # El pool interno ya paso su propia puerta (fail-closed).
                allowed, reason = True, ""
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
            # Billing runs before the commit: the charge and the operation row
            # are one atomic unit. A rejected charge rolls back the row too.
            if billing is not None:
                billing(session, req)
            # Commit *inside* the lock. A flush alone is invisible to another
            # connection, so the next caller would still read the old counts and
            # admit a duplicate. Committing here makes the row visible to the
            # dedup/limit queries that the following caller runs under the lock.
            session.commit()
        except BillingRejected as exc:
            session.rollback()
            return SubmitResult(
                request=req,
                accepted=False,
                rejection_code=exc.code,
                rejection_message=exc.message,
            )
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

    return execute_request(
        session,
        req,
        provider=provider,
        dry_run=dry_run,
        tracer=tracer,
    )


def _pool_gate_ok(provider) -> bool:
    """T-10: el pool interno tiene su **propia** puerta, tambien fail-closed.

    No se relaja ``dispatch_allowed``: un adaptador con efectos reales sigue
    necesitando autorizacion. El pool declara ``authorization='tolerated'`` y
    solo pasa si su puerta (endpoints, clave, canario verde, cortacircuitos e
    interruptor) responde que si.
    """
    if getattr(provider, "kind", "") != "guest_pool":
        return False
    gate = getattr(provider, "gate", None)
    if not callable(gate):
        return False
    try:
        return bool(gate()[0])
    except Exception:
        return False


def execute_request(
    session: Session,
    req: LikeRequest,
    *,
    provider: LikeProvider | None = None,
    dry_run: bool | None = None,
    track_phases: bool = False,
    tracer: EventTracer | None = None,
) -> SubmitResult:
    """Execute an already-admitted operation.

    This is the single dispatch/verification pipeline shared by the synchronous
    web flow and the durable worker. It never creates a second ``LikeRequest``:
    the worker already admitted one in its own transaction.

    ``track_phases`` makes the intermediate states durable before and during the
    provider call. That is what lets a restart distinguish "never dispatched"
    from "the process died while dispatching" and therefore decide safely
    whether a retry is allowed.
    """
    if provider is None:
        try:
            provider = get_provider(req.provider or settings.active_provider)
        except ProviderError as exc:
            req.status = RequestStatus.FALLIDO.value
            req.error_code = "proveedor_no_configurado"
            req.error_message = str(exc)
            session.commit()
            return SubmitResult(
                request=req,
                accepted=True,
                rejection_code="proveedor_no_configurado",
                rejection_message=str(exc),
            )

    dry_run = settings.dry_run if dry_run is None else dry_run
    idem = str(req.idempotency_key or "").strip()[:64]
    operation_id = idem or f"op-{req.id}"
    tracer = tracer or EventTracer(correlation_id=operation_id)
    prov = _provenance_for(provider, dry_run)
    evidence: DispatchEvidence | None = None
    retryable = False
    uncertain = False

    def _finish(
        request: LikeRequest,
        *,
        accepted: bool,
        code: str = "",
        message: str = "",
    ) -> SubmitResult:
        return SubmitResult(
            request=request,
            accepted=accepted,
            rejection_code=code,
            rejection_message=message,
            trace=tuple(tracer.to_list()),
            provenance=prov.value,
            evidence=evidence,
            retryable=retryable,
            uncertain=uncertain,
            simulated=request.status == RequestStatus.SIMULADO.value,
            confirmed=request.is_confirmed,
        )

    terminal = {
        RequestStatus.CONFIRMADO.value,
        RequestStatus.SIMULADO.value,
        RequestStatus.RECHAZADO.value,
        RequestStatus.CANCELADO.value,
        RequestStatus.REEMBOLSADO.value,
    }
    if req.status in terminal:
        return _finish(req, accepted=True)
    if req.status == RequestStatus.INCIERTO.value:
        uncertain = True
        return _finish(req, accepted=True)
    if req.status in {
        RequestStatus.ENVIADO.value,
        RequestStatus.ESPERANDO_VERIFICACION.value,
        RequestStatus.NO_CONFIRMADO.value,
    }:
        # It may already have reached the provider. Verification or manual
        # reconciliation is required; re-dispatching would risk a duplicate.
        return _finish(req, accepted=True)
    if req.status not in {
        RequestStatus.SOLICITADO.value,
        RequestStatus.PROCESANDO.value,
        RequestStatus.DESPACHANDO.value,
    }:
        return _finish(
            req,
            accepted=False,
            code="estado_no_ejecutable",
            message=f"El estado {req.status!r} no admite despacho.",
        )

    norm_uid = req.uid
    norm_region = req.region
    norm_amount = int(req.requested_amount or 0)

    if track_phases and req.status == RequestStatus.SOLICITADO.value:
        _transition(
            session,
            req,
            RequestStatus.PROCESANDO,
            "Operacion reclamada por el worker.",
        )
        session.commit()

    if not dry_run:
        allowed, reason = dispatch_allowed(provider)
        if not allowed and _pool_gate_ok(provider):
            allowed, reason = True, ""
        if not allowed:
            _transition(
                session,
                req,
                RequestStatus.FALLIDO,
                f"Proveedor no autorizado: {reason}",
            )
            req.error_code = "proveedor_no_autorizado"
            req.error_message = reason
            session.commit()
            return _finish(
                req,
                accepted=True,
                code="proveedor_no_autorizado",
                message=reason,
            )

    before = None
    if provider.supports_reading and not dry_run:
        try:
            before = provider.read_counter(norm_uid, norm_region).likes
        except ProviderError as exc:
            _add_event(session, req, req.status, f"Lectura previa fallo: {exc.code}")
            tracer.record(
                EventKind.ERROR,
                provenance=prov,
                result=exc.code,
                detail="Lectura previa del contador fallo.",
                labels={"region": norm_region},
            )
    req.likes_before = before
    tracer.record(
        EventKind.COUNTER_READ,
        provenance=prov,
        to_state=req.status,
        result="ok" if before is not None else "sin_lectura",
        detail="Lectura del contador antes del envio.",
        labels={"region": norm_region, "likes": str(before) if before is not None else ""},
    )

    if track_phases and req.status == RequestStatus.PROCESANDO.value:
        _transition(
            session,
            req,
            RequestStatus.DESPACHANDO,
            "Llamada al proveedor en curso.",
        )
        session.commit()

    try:
        result = provider.request_likes(
            norm_uid,
            norm_region,
            norm_amount,
            dry_run=dry_run,
            operation_id=operation_id,
        )
    except ProviderError as exc:
        req.provider_outcome = ProviderOutcome.ERROR.value
        req.error_code = exc.code
        req.error_message = exc.message
        req.latency_ms = None
        error_class = classify_error(exc.code)
        retryable = error_class is ErrorClass.TRANSITORIO_SEGURO
        uncertain = error_class is ErrorClass.INCIERTO
        status = _failure_status(exc.code)
        _transition(session, req, status, f"Proveedor: {exc.code}")
        session.commit()
        tracer.record(
            EventKind.DISPATCH,
            provenance=prov,
            to_state=status.value,
            result=exc.code,
            detail="El proveedor fallo antes de aceptar la operacion.",
            labels={"region": norm_region},
        )
        return _finish(req, accepted=True)

    req.provider_outcome = result.outcome.value
    req.http_status = result.http_status
    req.latency_ms = result.latency_ms
    req.error_code = result.error_code
    req.error_message = result.error_message
    req.provider_request_id = result.provider_request_id
    req.reported_likes = result.reported_likes
    req.response_excerpt = json.dumps(redact(result.raw_response), ensure_ascii=False)[:2000]

    evidence = evidence_from_dispatch(
        provider_request_id=result.provider_request_id,
        uid=norm_uid,
        region=norm_region,
        provider=provider.key,
        accepted=result.outcome is ProviderOutcome.ACEPTADO,
        received_at=_utcnow(),
    )
    dispatch_state, dispatch_detail = _dispatch_trace_for(result.outcome)
    tracer.record(
        EventKind.DISPATCH,
        provenance=prov,
        to_state=dispatch_state,
        result=result.outcome.value,
        detail=dispatch_detail,
        labels={
            "region": norm_region,
            "evidence_kind": evidence.kind.value,
            "provider_ref": evidence.reference,
        },
    )
    req.evidence_kind = evidence.kind.value
    req.provenance = prov.value

    if result.outcome == ProviderOutcome.SIMULADO:
        _transition(
            session,
            req,
            RequestStatus.SIMULADO,
            "Modo simulacion: no se envio nada.",
        )
        session.commit()
        return _finish(req, accepted=True)

    if result.outcome is ProviderOutcome.RECHAZADO:
        error_class = classify_error(result.error_code or "", result.http_status)
        retryable = error_class is ErrorClass.TRANSITORIO_SEGURO
        uncertain = error_class is ErrorClass.INCIERTO
        _transition(
            session,
            req,
            RequestStatus.FALLIDO,
            f"Proveedor: {result.error_code}",
        )
        session.commit()
        return _finish(req, accepted=True)

    if result.outcome is ProviderOutcome.ERROR:
        error_class = classify_error(result.error_code or "", result.http_status)
        retryable = error_class is ErrorClass.TRANSITORIO_SEGURO
        uncertain = error_class is ErrorClass.INCIERTO
        status = _failure_status(result.error_code or "", result.http_status)
        _transition(session, req, status, f"Proveedor: {result.error_code}")
        session.commit()
        return _finish(req, accepted=True)

    _transition(
        session,
        req,
        RequestStatus.ENVIADO,
        "El proveedor acepto la operacion.",
    )
    if track_phases:
        _transition(
            session,
            req,
            RequestStatus.ESPERANDO_VERIFICACION,
            "Esperando lectura independiente del contador.",
        )
        session.commit()

    after = None
    if provider.supports_reading and not dry_run:
        try:
            after = provider.read_counter(norm_uid, norm_region).likes
        except ProviderError as exc:
            _add_event(session, req, req.status, f"Lectura posterior fallo: {exc.code}")
            tracer.record(
                EventKind.ERROR,
                provenance=prov,
                result=exc.code,
                detail="Lectura posterior del contador fallo.",
            )
    req.likes_after = after
    tracer.record(
        EventKind.COUNTER_READ,
        provenance=prov,
        from_state=RequestStatus.ENVIADO.value,
        result="ok" if after is not None else "sin_lectura",
        detail="Lectura del contador despues del envio.",
        labels={"region": norm_region, "likes": str(after) if after is not None else ""},
    )

    confirmation = can_confirm(provider.declared_capabilities())
    evidence_ok, evidence_reason = (
        evidence.validate(uid=norm_uid, region=norm_region, now=_utcnow())
        if evidence is not None
        else (False, "No hay evidencia del proveedor.")
    )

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
    elif after > before and not evidence_ok:
        req.likes_added = after - before
        req.verification_outcome = VerificationOutcome.NO_INDEPENDIENTE.value
        _transition(
            session,
            req,
            RequestStatus.NO_CONFIRMADO,
            f"El contador aumento ({before} -> {after}) pero {evidence_reason.lower()}",
        )
    elif after > before:
        req.likes_added = after - before
        req.verification_outcome = VerificationOutcome.CONFIRMADO.value
        _transition(
            session,
            req,
            RequestStatus.CONFIRMADO,
            f"Verificado: +{after - before} likes ({before} -> {after}). "
            f"{evidence_reason}",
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

    tracer.record(
        EventKind.VERIFICATION,
        provenance=prov,
        to_state=req.status,
        result=req.verification_outcome or "sin_clasificar",
        detail="Clasificacion final a partir de la evidencia medida.",
        labels={
            "region": norm_region,
            "delta": str(req.likes_added) if req.likes_added is not None else "",
            "evidence_kind": evidence.kind.value,
        },
    )

    session.commit()
    return _finish(req, accepted=True)
