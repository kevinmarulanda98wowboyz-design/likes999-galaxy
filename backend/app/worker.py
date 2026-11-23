"""Durable worker for the wholesale order queue.

The worker is deliberately small: it reuses ``TaskQueue`` for atomic claims,
leases and recovery, and delegates the business operation to the *same*
``service.execute_request`` pipeline used by the web flow. It never invents a
second dispatch path.

Safety model
------------
* ``LIKES999_WORKER_ENABLED`` is false by default. Starting the process is an
  explicit deployment decision.
* Even when enabled, ``service.execute_request`` applies the provider
  authorization gate. A real adapter without a written authorization cannot be
  dispatched, regardless of this module's configuration.
* A task whose lease expires is marked uncertain unless it is explicitly
  synthetic (simulated) and can be safely re-queued.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import socket
import threading
from dataclasses import asdict, dataclass

from sqlalchemy.orm import Session

from . import db, service
from .config import settings
from .db import LikeRequest, OrderEventRow
from .domain import RequestStatus
from .operation_state import reset_for_retry, transition_request
from .order_events import derive_event_id
from .providers import get_provider
from .providers.gateway import ErrorClass, classify_error
from .task_queue import Task, TaskQueue

logger = logging.getLogger("likes999.worker")


class WorkerError(Exception):
    """Base class for handler errors."""


class TemporaryWorkerError(WorkerError):
    """The operation can be retried after a backoff."""


class PermanentWorkerError(WorkerError):
    """Retrying cannot help; the task must fail."""


@dataclass
class WorkerStats:
    worker_id: str
    started_at: str
    last_run_at: str = ""
    claimed: int = 0
    completed: int = 0
    simulated: int = 0
    confirmed: int = 0
    failed: int = 0
    retried: int = 0
    uncertain: int = 0
    skipped: int = 0
    last_task: str = ""
    last_error: str = ""
    recovered: int = 0
    requeued: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(moment: dt.datetime | None = None) -> str:
    return (moment or _utcnow()).astimezone(dt.timezone.utc).isoformat()


class OrderTaskHandler:
    """Turn one queued ``order`` task into one operation execution."""

    def __init__(self, *, session_factory=None, supply=None) -> None:
        self.session_factory = session_factory
        self.supply = supply

    def _session(self) -> Session:
        return (self.session_factory or db.SessionLocal)()

    def __call__(self, task: Task) -> dict:
        session: Session = self._session()
        try:
            return self.process(session, task)
        finally:
            session.close()

    def process(self, session: Session, task: Task) -> dict:
        if not task.id.startswith("ord"):
            raise PermanentWorkerError(f"tipo de tarea no soportado: {task.id}")
        try:
            request_id = int(task.id[3:])
        except ValueError as exc:
            raise PermanentWorkerError(f"id de orden invalido: {task.id}") from exc

        req = session.get(LikeRequest, request_id)
        if req is None:
            raise PermanentWorkerError(f"orden inexistente: {task.id}")

        self._record_event(session, req, "order.processing", status=req.status)

        status = req.status
        terminal = {
            RequestStatus.CONFIRMADO.value,
            RequestStatus.SIMULADO.value,
            RequestStatus.RECHAZADO.value,
            RequestStatus.CANCELADO.value,
            RequestStatus.REEMBOLSADO.value,
        }
        if status in terminal:
            return self._outcome(req, skipped=True, reason="estado_terminal")

        if status == RequestStatus.INCIERTO.value:
            return self._outcome(req, uncertain=True, reason="resultado_incierto")

        if status in {
            RequestStatus.ENVIADO.value,
            RequestStatus.ESPERANDO_VERIFICACION.value,
            RequestStatus.NO_CONFIRMADO.value,
        }:
            # It already reached the provider. Re-dispatching could duplicate it.
            return self._outcome(req, skipped=True, reason="ya_despachado")

        if status == RequestStatus.FALLIDO.value:
            error_class = classify_error(req.error_code, req.http_status)
            if error_class is not ErrorClass.TRANSITORIO_SEGURO:
                return self._outcome(req, permanent=True, reason="fallo_permanente")
            reset_for_retry(session, req, "Reintento del worker tras un fallo limpio.")
            session.commit()
            status = req.status

        if status == RequestStatus.PROCESANDO.value:
            # No provider call happened: the process died before the
            # ``despachando`` commit. Safe to reopen.
            transition_request(
                session,
                req,
                RequestStatus.SOLICITADO,
                "Recuperacion de lease antes del despacho; no hubo efecto externo.",
            )
            session.commit()
            status = req.status

        if status == RequestStatus.DESPACHANDO.value:
            if settings.dry_run:
                # The simulated provider has no external side effect.
                transition_request(
                    session,
                    req,
                    RequestStatus.SOLICITADO,
                    "Recuperacion de lease en modo simulado; sin efecto externo.",
                )
                session.commit()
                status = req.status
            else:
                transition_request(
                    session,
                    req,
                    RequestStatus.INCIERTO,
                    "El worker murio durante el despacho; resultado externo incierto.",
                )
                session.commit()
                self._record_event(session, req, "order.inconclusive", status=req.status)
                return self._outcome(req, uncertain=True, reason="lease_durante_despacho")

        if status != RequestStatus.SOLICITADO.value:
            return self._outcome(
                req,
                permanent=True,
                reason=f"estado_no_ejecutable:{status}",
            )

        assignment = self._assign(session, req)
        if assignment is None:
            return self._outcome(req, retryable=True, reason="sin_capacidad_autorizada")
        if assignment.get("assigned") is False:
            return self._outcome(req, retryable=True, reason=assignment.get("reason", "sin_capacidad"))

        provider_key = assignment.get("provider_adapter", "") or req.provider
        try:
            provider = get_provider(provider_key)
        except Exception as exc:
            self._fail_assignment(assignment, "proveedor_no_configurado", uncertain=False)
            raise PermanentWorkerError(str(exc)) from exc

        try:
            result = service.execute_request(
                session,
                req,
                provider=provider,
                dry_run=settings.dry_run,
                track_phases=True,
            )
        except Exception:
            self._fail_assignment(assignment, "excepcion_no_controlada", uncertain=not settings.dry_run)
            raise

        self._complete_assignment(assignment, req)
        self._record_event(
            session,
            req,
            "order.completed"
            if req.status
            in {RequestStatus.CONFIRMADO.value, RequestStatus.SIMULADO.value}
            else "order.failed",
            status=req.status,
            simulated=result.simulated,
            confirmed=result.confirmed,
            likes_added=req.likes_added,
        )
        return self._outcome(req, result=result)

    # ------------------------------------------------------------------ #
    # Supply assignment (optional; absent in isolated tests)
    # ------------------------------------------------------------------ #
    def _assign(self, session: Session, req: LikeRequest) -> dict | None:
        if self.supply is None:
            return {"assigned": True, "provider_adapter": req.provider, "assignment_id": ""}
        existing = self.supply.active_assignment(str(req.id))
        if existing is not None:
            self.supply.mark_assignment_processing(existing.id)
            provider = self.supply.get_provider(existing.provider_id)
            return {
                "assigned": True,
                "assignment_id": existing.id,
                "provider_adapter": (provider.adapter_key if provider else "") or req.provider,
            }
        service_id = "api-likes-custom" if req.source == "api_client" else "web-likes-80"
        decision = self.supply.assign_order(
            order_id=str(req.id),
            amount=int(req.requested_amount or 0),
            region=req.region,
            service_id=service_id,
            dry_run=settings.dry_run,
            now=_utcnow(),
        )
        if not decision.assigned or decision.assignment is None:
            return {"assigned": False, "reason": decision.reason}
        self.supply.mark_assignment_processing(decision.assignment.id)
        return {
            "assigned": True,
            "assignment_id": decision.assignment.id,
            "provider_adapter": decision.provider.adapter_key if decision.provider else req.provider,
        }

    def _complete_assignment(self, assignment: dict | None, req: LikeRequest) -> None:
        if self.supply is None or not assignment or not assignment.get("assignment_id"):
            return
        assignment_id = assignment["assignment_id"]
        if req.status == RequestStatus.CONFIRMADO.value:
            self.supply.complete_assignment(assignment_id, "confirmed")
        elif req.status == RequestStatus.SIMULADO.value:
            self.supply.complete_assignment(assignment_id, "simulated")
        elif req.status == RequestStatus.INCIERTO.value:
            self.supply.mark_assignment_uncertain(assignment_id, req.error_code or "incierto")
        elif req.status in {RequestStatus.NO_CONFIRMADO.value, RequestStatus.ENVIADO.value}:
            self.supply.complete_assignment(assignment_id, "awaiting_verification")
        else:
            self.supply.fail_assignment(assignment_id, req.error_code or req.status)

    def _fail_assignment(self, assignment: dict | None, reason: str, *, uncertain: bool) -> None:
        if self.supply is None or not assignment or not assignment.get("assignment_id"):
            return
        if uncertain:
            self.supply.mark_assignment_uncertain(assignment["assignment_id"], reason)
        else:
            self.supply.fail_assignment(assignment["assignment_id"], reason)

    # ------------------------------------------------------------------ #
    # Recovery / exhaustion hooks used by QueueWorker
    # ------------------------------------------------------------------ #
    def on_recovered(self, task: Task, *, uncertain: bool) -> None:
        if not uncertain:
            return
        session: Session = self._session()
        try:
            if not task.id.startswith("ord"):
                return
            req = session.get(LikeRequest, int(task.id[3:]))
            if req is None:
                return
            if req.status in {
                RequestStatus.PROCESANDO.value,
                RequestStatus.DESPACHANDO.value,
                RequestStatus.ENVIADO.value,
                RequestStatus.ESPERANDO_VERIFICACION.value,
            }:
                transition_request(
                    session,
                    req,
                    RequestStatus.INCIERTO,
                    "Lease vencido; el resultado externo es desconocido.",
                )
                session.commit()
            self._record_event(session, req, "order.inconclusive", status=req.status)
            if self.supply is not None:
                existing = self.supply.active_assignment(str(req.id))
                if existing is not None:
                    self.supply.mark_assignment_uncertain(existing.id, "lease_vencido")
        finally:
            session.close()

    def on_exhausted(self, task: Task, reason: str) -> None:
        session: Session = self._session()
        try:
            if not task.id.startswith("ord"):
                return
            req = session.get(LikeRequest, int(task.id[3:]))
            if req is None:
                return
            if req.status in {
                RequestStatus.SOLICITADO.value,
                RequestStatus.PROCESANDO.value,
                RequestStatus.DESPACHANDO.value,
            }:
                transition_request(
                    session,
                    req,
                    RequestStatus.FALLIDO,
                    f"Reintentos agotados: {reason}",
                )
                req.error_code = "reintentos_agotados"
                req.error_message = reason
                session.commit()
            self._record_event(session, req, "order.failed", status=req.status, error=reason)
            if self.supply is not None:
                existing = self.supply.active_assignment(str(req.id))
                if existing is not None:
                    self.supply.fail_assignment(existing.id, reason)
        finally:
            session.close()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _outcome(req: LikeRequest, **extra) -> dict:
        result = extra.pop("result", None)
        payload = {
            "order_id": req.id,
            "status": req.status,
            "simulated": req.status == RequestStatus.SIMULADO.value,
            "confirmed": req.is_confirmed,
            "likes_added": req.likes_added,
            "error_code": req.error_code,
        }
        if result is not None:
            payload["result"] = {
                "accepted": bool(getattr(result, "accepted", False)),
                "simulated": bool(getattr(result, "simulated", False)),
                "confirmed": bool(getattr(result, "confirmed", False)),
                "uncertain": bool(getattr(result, "uncertain", False)),
                "retryable": bool(getattr(result, "retryable", False)),
                "rejection_code": str(getattr(result, "rejection_code", "") or ""),
                "rejection_message": str(getattr(result, "rejection_message", "") or ""),
            }
        payload.update(extra)
        return payload

    def _record_event(
        self,
        session: Session,
        req: LikeRequest,
        event: str,
        **payload,
    ) -> None:
        correlation = req.idempotency_key or f"req-{req.id}"
        event_id = derive_event_id(correlation, str(req.id), event)
        if session.get(OrderEventRow, event_id) is not None:
            return
        data = {
            "order_id": req.id,
            "status": req.status,
            "simulated": bool(payload.get("simulated", False)),
            "confirmed": bool(payload.get("confirmed", False)),
        }
        data.update({k: v for k, v in payload.items() if v is not None})
        session.add(
            OrderEventRow(
                event_id=event_id,
                event=event,
                correlation_id=correlation,
                order_id=str(req.id),
                at=_iso(),
                payload=json.dumps(data, ensure_ascii=False, sort_keys=True),
                delivered=0,
                attempts=0,
                note="worker: persistido para auditoria",
            )
        )
        session.commit()


class QueueWorker:
    """Claim, execute and settle tasks with leases and bounded retries."""

    def __init__(
        self,
        queue: TaskQueue,
        *,
        handler: OrderTaskHandler | None = None,
        worker_id: str = "",
        lease_seconds: int | None = None,
        backoff_seconds: int | None = None,
        max_attempts: int | None = None,
        poll_seconds: float | None = None,
        supply=None,
    ) -> None:
        self.queue = queue
        self.handler = handler or OrderTaskHandler(supply=supply)
        self.worker_id = worker_id or settings.worker_id or (
            f"{socket.gethostname()}-{os.getpid()}"
        )
        self.lease_seconds = int(lease_seconds or settings.worker_lease_seconds)
        self.backoff_seconds = int(
            settings.worker_backoff_seconds if backoff_seconds is None else backoff_seconds
        )
        self.max_attempts = int(max_attempts or settings.worker_max_attempts)
        self.poll_seconds = float(
            settings.worker_poll_seconds if poll_seconds is None else poll_seconds
        )
        self._stop = threading.Event()
        self.stats = WorkerStats(worker_id=self.worker_id, started_at=_iso())

    def stop(self) -> None:
        self._stop.set()

    def recover(self) -> dict:
        summary = self.queue.recover(requeue_safe=bool(settings.dry_run))
        for task_id in summary.get("recovered", []):
            try:
                self.handler.on_recovered(self.queue.get(task_id), uncertain=True)
            except Exception:
                logger.exception("No se pudo reconciliar la tarea %s", task_id)
        self.stats.recovered += int(summary.get("count", 0))
        self.stats.requeued += int(summary.get("requeued_count", 0))
        return summary

    def run_once(self) -> dict:
        task = self.queue.claim_next(
            kind="order",
            worker_id=self.worker_id,
            lease_seconds=self.lease_seconds,
        )
        if task is None:
            return {"claimed": False, "stats": self.stats.to_dict()}

        self.stats.claimed += 1
        self.stats.last_task = task.id
        self.stats.last_run_at = _iso()
        try:
            outcome = self.handler(task)
        except TemporaryWorkerError as exc:
            self._retry_or_fail(task, str(exc), uncertain=False)
            return {"claimed": True, "task": task.id, "outcome": "temporary_error", "error": str(exc)}
        except PermanentWorkerError as exc:
            self.queue.fail(task.id, str(exc), lease_token=task.lease_token)
            self.handler.on_exhausted(task, str(exc))
            self.stats.failed += 1
            self.stats.last_error = str(exc)
            return {"claimed": True, "task": task.id, "outcome": "permanent_error", "error": str(exc)}
        except Exception as exc:  # noqa: BLE001 - an unknown crash must not duplicate work
            uncertain = not settings.dry_run
            self.queue.fail(
                task.id,
                f"{type(exc).__name__}: {exc}",
                uncertain=uncertain,
                lease_token=task.lease_token,
            )
            if uncertain:
                self.stats.uncertain += 1
            else:
                self.stats.failed += 1
            self.stats.last_error = f"{type(exc).__name__}: {exc}"
            logger.exception("Tarea %s fallo de forma inesperada", task.id)
            return {"claimed": True, "task": task.id, "outcome": "uncertain" if uncertain else "error"}

        if outcome.get("uncertain"):
            self.queue.fail(
                task.id,
                outcome.get("reason", "resultado incierto"),
                uncertain=True,
                lease_token=task.lease_token,
            )
            self.stats.uncertain += 1
            return {"claimed": True, "task": task.id, "outcome": "uncertain"}

        if outcome.get("retryable"):
            self._retry_or_fail(task, outcome.get("reason", "reintentable"), uncertain=False)
            return {"claimed": True, "task": task.id, "outcome": "retry"}

        self.queue.complete(task.id, outcome, lease_token=task.lease_token)
        self.stats.completed += 1
        if outcome.get("simulated"):
            self.stats.simulated += 1
        if outcome.get("confirmed"):
            self.stats.confirmed += 1
        return {"claimed": True, "task": task.id, "outcome": "completed", "result": outcome}

    def _retry_or_fail(self, task: Task, reason: str, *, uncertain: bool) -> None:
        if task.attempts >= task.max_attempts:
            self.queue.fail(
                task.id, reason, uncertain=uncertain, lease_token=task.lease_token
            )
            self.handler.on_exhausted(task, reason)
            self.stats.failed += 1
            self.stats.last_error = reason
            return
        delay = self.backoff_seconds * max(1, task.attempts)
        self.queue.retry(task.id, delay_seconds=delay, lease_token=task.lease_token)
        self.stats.retried += 1
        self.stats.last_error = reason

    def run_forever(self, *, max_tasks: int = 0) -> None:
        self.recover()
        processed = 0
        while not self._stop.is_set():
            result = self.run_once()
            if result.get("claimed"):
                processed += 1
                if max_tasks and processed >= max_tasks:
                    break
            else:
                self._stop.wait(self.poll_seconds)
        logger.info("worker %s detenido: %s", self.worker_id, self.stats.to_dict())


def _queue_path() -> str:
    home = settings.state_home or "."
    return os.path.join(home, "tasks.db")


def build_worker(*, supply=None, worker_id: str = "") -> QueueWorker:
    from .supply import get_supply_store

    store = supply if supply is not None else get_supply_store()
    return QueueWorker(
        TaskQueue(_queue_path()),
        handler=OrderTaskHandler(supply=store),
        worker_id=worker_id,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Worker durable de ordenes LIKES999")
    parser.add_argument("--once", action="store_true", help="procesa como maximo una tarea")
    parser.add_argument("--max-tasks", type=int, default=0)
    parser.add_argument("--worker-id", default="")
    parser.add_argument("--force", action="store_true", help="ignora LIKES999_WORKER_ENABLED")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if not settings.worker_enabled and not args.force:
        logger.error(
            "worker deshabilitado: define LIKES999_WORKER_ENABLED=true para arrancarlo"
        )
        return 2

    worker = build_worker(worker_id=args.worker_id)
    if args.once:
        print(json.dumps(worker.run_once(), ensure_ascii=False, sort_keys=True))
        return 0
    worker.run_forever(max_tasks=max(0, args.max_tasks))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
