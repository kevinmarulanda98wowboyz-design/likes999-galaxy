"""M64 (Fase B) — orquestacion, repositorios y eventos.

Cubre los doce grupos pedidos. Todo offline: los almacenes son archivos
temporales y el transporte de webhook es inyectable, de modo que ninguna prueba
abre red ni toca datos existentes.
"""

from __future__ import annotations

import datetime as dt
import logging
import sqlite3
import threading

import pytest

from app.order_events import (
    EVENT_BY_TASK_STATE,
    OrderEventDispatcher,
    OutboxStore,
    derive_event_id,
)
from app.repository import (
    RepositoryError,
    RepositoryNotImplemented,
    SQLiteRepository,
    make_repository,
)
from app.target_cooldown import (
    CODE_COOLDOWN_ACTIVE,
    CooldownBusyError,
    CooldownError,
    TargetCooldown,
    format_stamp,
    normalise_utc,
    parse_stamp,
)
from app.task_queue import TaskQueue, TaskState
from app.providers.base import (
    RESPONSE_STATUSES,
    STATUS_INCONCLUSIVE,
    STATUS_INVALID_RESPONSE,
    STATUS_RATE_LIMITED,
    STATUS_SERVER_ERROR,
    STATUS_SIMULATED_SUCCESS,
    ResponseResult,
)
from app.providers.simulated import SimulatedProvider
from app.webhooks import (
    ORDER_COMPLETED,
    ORDER_FAILED,
    ORDER_QUEUED,
    ORDER_STARTED,
    RecordingTransport,
    WebhookDispatcher,
    WebhookStore,
)


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture()
def outbox(tmp_path):
    return OutboxStore(tmp_path / "order_events.db")


@pytest.fixture()
def dispatcher(outbox):
    """Despachador con webhooks DESHABILITADOS (estado por defecto del sistema)."""
    return OrderEventDispatcher(outbox, webhooks_enabled=False)


@pytest.fixture()
def queue(tmp_path):
    return TaskQueue(tmp_path / "tasks.db")


@pytest.fixture()
def cooldown(tmp_path):
    return TargetCooldown(tmp_path / "cooldowns.db", cooldown_seconds=24 * 60 * 60)


def _completed_payload(status="completada"):
    # Honestidad: simulada y no confirmada.
    return {"simulated": True, "confirmed": False, "status": status}


# --------------------------------------------------------------------------- #
# 1. Encolar una orden y registrar order.queued
# --------------------------------------------------------------------------- #


def test_enqueue_records_order_queued(queue, dispatcher):
    task, created = queue.enqueue("observe", idempotency_key="op-1")
    assert created is True
    result = dispatcher.emit_for_task(task, payload=_completed_payload("pendiente"))
    assert result is not None
    assert result.event.event == ORDER_QUEUED
    assert result.event.order_id == task.id
    assert result.event.correlation_id == task.id
    # UTC explicito
    assert result.event.at.endswith("+00:00")


def test_event_mapping_covers_every_lifecycle_state():
    assert EVENT_BY_TASK_STATE["pendiente"] == ORDER_QUEUED
    assert EVENT_BY_TASK_STATE["en_curso"] == ORDER_STARTED
    assert EVENT_BY_TASK_STATE["completada"] == ORDER_COMPLETED
    assert EVENT_BY_TASK_STATE["fallida"] == ORDER_FAILED


def test_cancelled_state_has_no_event(queue, dispatcher):
    task, _ = queue.enqueue("observe")
    queue.cancel(task.id)
    task = queue.get(task.id)
    assert dispatcher.emit_for_task(task) is None


# --------------------------------------------------------------------------- #
# 2. order.started al comenzar
# --------------------------------------------------------------------------- #


def test_claim_records_order_started(queue, dispatcher):
    task, _ = queue.enqueue("observe")
    claimed = queue.claim(task.id)
    assert claimed.state == TaskState.EN_CURSO.value
    result = dispatcher.emit_for_task(claimed)
    assert result.event.event == ORDER_STARTED


# --------------------------------------------------------------------------- #
# 3. order.completed con simulated=true y confirmed=false
# --------------------------------------------------------------------------- #


def test_complete_records_honest_order_completed(queue, dispatcher):
    task, _ = queue.enqueue("observe")
    queue.claim(task.id)
    done = queue.complete(task.id, result={"readings": 3})
    result = dispatcher.emit_for_task(done, payload=_completed_payload())
    assert result.event.event == ORDER_COMPLETED
    payload = result.event.payload
    assert payload["simulated"] is True
    assert payload["confirmed"] is False
    # No se inventa una cantidad de likes acreditados.
    assert "likes" not in payload and "likes_credited" not in payload


def test_completed_is_not_a_confirmed_external_operation():
    # COMPLETADA en la cola = el trabajo corrio dentro del simulador.
    assert EVENT_BY_TASK_STATE["completada"] == ORDER_COMPLETED
    payload = _completed_payload()
    assert payload["confirmed"] is False


# --------------------------------------------------------------------------- #
# 4. order.failed tras fallo definitivo
# --------------------------------------------------------------------------- #


def test_definitive_failure_records_order_failed(queue, dispatcher):
    task, _ = queue.enqueue("observe", max_attempts=1)
    queue.claim(task.id)
    failed = queue.fail(task.id, "error definitivo")
    assert failed.state == TaskState.FALLIDA.value
    result = dispatcher.emit_for_task(failed)
    assert result.event.event == ORDER_FAILED


def test_uncertain_failure_is_inconclusive_not_failed(queue, dispatcher):
    task, _ = queue.enqueue("observe")
    queue.claim(task.id)
    uncertain = queue.fail(task.id, "timeout", uncertain=True)
    assert uncertain.state == TaskState.INCIERTA.value
    result = dispatcher.emit_for_task(uncertain)
    assert result.event.event == "order.inconclusive"


# --------------------------------------------------------------------------- #
# 5. Sin llamadas HTTP cuando webhooks_enabled=false
# --------------------------------------------------------------------------- #


def test_disabled_never_opens_network(tmp_path):
    store = WebhookStore(tmp_path / "wh.db")
    transport = RecordingTransport(status=200)
    webhook_dispatcher = WebhookDispatcher(
        store, enabled=True, transport=transport, resolver=lambda _h: ["93.184.216.34"]
    )
    outbox = OutboxStore(tmp_path / "ob.db")
    # El modulo de webhooks esta habilitado, pero el orquestador NO.
    disp = OrderEventDispatcher(
        outbox, webhooks_enabled=False, webhook_dispatcher=webhook_dispatcher
    )
    result = disp.emit(ORDER_COMPLETED, order_id="o1", payload=_completed_payload())
    assert transport.calls == []          # ninguna conexion
    assert result.skipped is True
    assert result.delivered is False
    assert outbox.get(result.event.event_id).delivered is False


# --------------------------------------------------------------------------- #
# 6. Proteccion frente a fallos del despachador de eventos
# --------------------------------------------------------------------------- #


class _ExplodingWebhookDispatcher:
    def deliver(self, *_a, **_k):
        raise RuntimeError("webhook caido")


def test_webhook_failure_does_not_propagate_nor_rerun_task(tmp_path, queue):
    outbox = OutboxStore(tmp_path / "ob.db")
    disp = OrderEventDispatcher(
        outbox, webhooks_enabled=True, webhook_dispatcher=_ExplodingWebhookDispatcher()
    )
    task, _ = queue.enqueue("observe")
    # La emision NO lanza, aunque el webhook explote.
    result = disp.emit_for_task(task, payload=_completed_payload())
    assert result is not None
    assert result.delivered is False
    assert "RuntimeError" in result.error
    # La tarea sigue en su estado: el fallo de entrega no la re-ejecuta.
    assert queue.get(task.id).state == TaskState.PENDIENTE.value


def test_webhook_failure_is_recorded_in_outbox(tmp_path):
    outbox = OutboxStore(tmp_path / "ob.db")
    disp = OrderEventDispatcher(
        outbox, webhooks_enabled=True, webhook_dispatcher=_ExplodingWebhookDispatcher()
    )
    result = disp.emit(ORDER_COMPLETED, order_id="o1", payload=_completed_payload())
    stored = outbox.get(result.event.event_id)
    assert stored.delivered is False
    assert stored.attempts >= 1
    assert "RuntimeError" in stored.note


# --------------------------------------------------------------------------- #
# 7. Idempotencia de eventos y trabajos
# --------------------------------------------------------------------------- #


def test_event_id_is_deterministic():
    a = derive_event_id("c1", "o1", ORDER_COMPLETED)
    b = derive_event_id("c1", "o1", ORDER_COMPLETED)
    c = derive_event_id("c1", "o1", ORDER_QUEUED)
    assert a == b and a != c


def test_emit_is_idempotent(dispatcher, outbox):
    first = dispatcher.emit(ORDER_COMPLETED, order_id="o1", correlation_id="c1", payload=_completed_payload())
    second = dispatcher.emit(ORDER_COMPLETED, order_id="o1", correlation_id="c1", payload=_completed_payload())
    assert first.created is True and second.created is False
    assert len(outbox.list()) == 1


def test_enqueue_is_idempotent(queue):
    t1, c1 = queue.enqueue("observe", idempotency_key="same")
    t2, c2 = queue.enqueue("observe", idempotency_key="same")
    assert c1 is True and c2 is False and t1.id == t2.id


# --------------------------------------------------------------------------- #
# 8. Dos solicitudes concurrentes para la misma UID
# --------------------------------------------------------------------------- #


def test_concurrent_emit_single_event(outbox):
    disp = OrderEventDispatcher(outbox, webhooks_enabled=False)
    results: list[bool] = []
    lock = threading.Lock()

    def worker():
        r = disp.emit(ORDER_COMPLETED, order_id="o1", correlation_id="c1", payload=_completed_payload())
        with lock:
            results.append(r.created)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    # Exactamente un hilo crea el evento; el resto es replay.
    assert results.count(True) == 1
    assert len(outbox.list()) == 1


# --------------------------------------------------------------------------- #
# 9. Solo una solicitud adquiere el cooldown
# --------------------------------------------------------------------------- #


def test_only_one_request_acquires_the_cooldown(cooldown):
    decisions: list[bool] = []
    lock = threading.Lock()

    def worker():
        d = cooldown.acquire("uid-concurrente")
        with lock:
            decisions.append(d.acquired)

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert decisions.count(True) == 1
    assert decisions.count(False) == 9


def test_cooldown_active_returns_structured_error(cooldown):
    assert cooldown.acquire("uid-1").acquired is True
    second = cooldown.acquire("uid-1")
    assert second.acquired is False
    assert second.code == CODE_COOLDOWN_ACTIVE
    assert second.remaining_seconds > 0
    assert "no es una garantia" in second.message.lower() or "sanciones" in second.message.lower()


def test_cooldown_expires(cooldown):
    now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    assert cooldown.acquire("uid-2", now=now).acquired is True
    later = now + dt.timedelta(hours=25)
    assert cooldown.acquire("uid-2", now=later).acquired is True


def test_peek_does_not_acquire(cooldown):
    assert cooldown.peek("uid-3").acquired is True
    assert cooldown.peek("uid-3").acquired is True  # no escribio nada
    assert cooldown.acquire("uid-3").acquired is True


def test_cooldown_rejects_naive_datetime(cooldown):
    with pytest.raises(CooldownError):
        cooldown.acquire("uid-4", now=dt.datetime(2026, 1, 1))


def test_timestamp_normalisation_round_trip():
    moment = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
    stamp = format_stamp(moment)
    assert stamp.endswith("+00:00")
    assert parse_stamp(stamp) == moment


# --------------------------------------------------------------------------- #
# 10. Rollback y recuperacion de errores SQLite
# --------------------------------------------------------------------------- #


def test_acquire_rolls_back_on_busy(tmp_path, monkeypatch):
    cd = TargetCooldown(tmp_path / "cd.db", busy_timeout_ms=1)
    # Se fuerza el error de bloqueo del driver en el BEGIN IMMEDIATE.
    real_connect = cd._connect

    class _BusyConn:
        def __init__(self, conn):
            self._conn = conn

        def execute(self, sql, *a):
            if sql.strip().upper().startswith("BEGIN IMMEDIATE"):
                raise sqlite3.OperationalError("database is locked")
            return self._conn.execute(sql, *a)

        def __getattr__(self, name):
            return getattr(self._conn, name)

    monkeypatch.setattr(cd, "_connect", lambda: _BusyConn(real_connect()))
    with pytest.raises(CooldownBusyError):
        cd.acquire("uid-busy")


def test_outbox_survives_reopen(tmp_path):
    path = tmp_path / "ob.db"
    store = OutboxStore(path)
    disp = OrderEventDispatcher(store, webhooks_enabled=False)
    result = disp.emit(ORDER_COMPLETED, order_id="o1", payload=_completed_payload())
    # Reabrir el almacen: el evento sigue ahi (persistencia real, no en memoria).
    reopened = OutboxStore(path)
    assert reopened.get(result.event.event_id) is not None
    assert len(reopened.pending()) == 1


def test_outbox_pending_cleared_after_delivery(tmp_path):
    store = WebhookStore(tmp_path / "wh.db")
    sub = store.create_subscription(
        client_id="c1", url="https://93.184.216.34/hook", secret="s3cr3t",
        events=[ORDER_COMPLETED], resolver=lambda _h: ["93.184.216.34"],
    )
    transport = RecordingTransport(status=200)
    wd = WebhookDispatcher(store, enabled=True, transport=transport, resolver=lambda _h: ["93.184.216.34"])
    outbox = OutboxStore(tmp_path / "ob.db")
    disp = OrderEventDispatcher(outbox, webhooks_enabled=True, webhook_dispatcher=wd)
    result = disp.emit(ORDER_COMPLETED, order_id="o1", payload=_completed_payload())
    assert result.delivered is True
    assert outbox.pending() == []
    assert outbox.get(result.event.event_id).delivered is True


# --------------------------------------------------------------------------- #
# 11. Formato de ResponseResult
# --------------------------------------------------------------------------- #


def test_lab_response_dry_run_is_simulated_success():
    r = SimulatedProvider().lab_response("123456789", "BR", 100, dry_run=True)
    assert r.status == STATUS_SIMULATED_SUCCESS
    assert r.simulated is True and r.confirmed is False
    assert r.retryable is False


@pytest.mark.parametrize(
    "fail_mode,expected,retryable",
    [
        ("error", STATUS_SERVER_ERROR, True),
        ("reject", STATUS_RATE_LIMITED, True),
        ("timeout", STATUS_INCONCLUSIVE, True),
        ("read_unavailable", STATUS_SERVER_ERROR, True),
    ],
)
def test_lab_response_failure_modes(fail_mode, expected, retryable):
    r = SimulatedProvider(fail_mode=fail_mode).lab_response("1", "BR", 10)
    assert r.status == expected
    assert r.retryable is retryable
    assert r.simulated is True and r.confirmed is False


def test_lab_response_serialisation_round_trip():
    r = SimulatedProvider().lab_response("1", "BR", 10)
    d = r.to_dict()
    assert d["status"] in RESPONSE_STATUSES
    assert set(d) == {
        "status", "message", "http_status", "provider_code",
        "confirmed", "simulated", "retryable", "raw",
    }


def test_response_result_rejects_simulated_confirmation():
    with pytest.raises(ValueError):
        ResponseResult(status=STATUS_SIMULATED_SUCCESS, simulated=True, confirmed=True)


def test_response_result_rejects_unknown_status():
    with pytest.raises(ValueError):
        ResponseResult(status="NO_EXISTE")


def test_response_result_allows_real_confirmation():
    r = ResponseResult(status="SUCCESS_CONFIRMED", simulated=False, confirmed=True)
    assert r.confirmed is True and r.simulated is False


def test_lab_response_never_confirms_even_live():
    r = SimulatedProvider(fail_mode="no_change").lab_response("1", "BR", 10, dry_run=False)
    assert r.confirmed is False and r.simulated is True


# --------------------------------------------------------------------------- #
# 12. Los adaptadores de repositorio y la seleccion de backend
# --------------------------------------------------------------------------- #


def test_make_repository_sqlite_uses_existing_stores(tmp_path, session):
    repo = make_repository("sqlite", session=session, home=tmp_path)
    assert isinstance(repo, SQLiteRepository)
    assert repo.backend == "sqlite"


def test_make_repository_postgres_fails_explicitly():
    with pytest.raises(RepositoryNotImplemented):
        make_repository("postgres")


def test_make_repository_unknown_backend_fails():
    with pytest.raises(RepositoryError):
        make_repository("mysql")


def test_repository_never_falls_back_silently():
    # postgres no debe devolver un SQLiteRepository.
    with pytest.raises(RepositoryNotImplemented):
        make_repository("postgres", session=None, home=".")


def test_sqlite_repository_records_task_and_audit(tmp_path, session):
    repo = make_repository("sqlite", session=session, home=tmp_path)
    task, created = repo.record_task("observe", idempotency_key="r-1")
    assert created is True
    assert repo.get_task(task.id) is not None
    assert repo.get_task("inexistente") is None


def test_sqlite_repository_cooldown_is_atomic(tmp_path, session):
    repo = make_repository("sqlite", session=session, home=tmp_path)
    assert repo.check_and_apply_cooldown("uid-repo").acquired is True
    assert repo.check_and_apply_cooldown("uid-repo").acquired is False


def test_repository_client_round_trip(tmp_path, session, api_keys):
    api_keys()  # crea clientes
    repo = make_repository("sqlite", session=session, home=tmp_path)
    from app.db import ApiClient
    from sqlalchemy import select

    client = session.execute(select(ApiClient)).scalars().first()
    record = repo.get_client(client.id)
    assert record is not None and record.role
    updated = repo.set_client_active(client.id, False)
    assert updated.active is False
    assert repo.get_client(999999) is None


# --------------------------------------------------------------------------- #
# Extra: auditoria local y log estructurado
# --------------------------------------------------------------------------- #


def test_emit_writes_structured_log(outbox, caplog):
    disp = OrderEventDispatcher(outbox, webhooks_enabled=False)
    with caplog.at_level(logging.INFO, logger="likes999.order_events"):
        disp.emit(ORDER_COMPLETED, order_id="o1", payload=_completed_payload())
    joined = " ".join(r.getMessage() for r in caplog.records)
    assert "order_event" in joined
    assert "order.completed" in joined
    assert '"confirmed": false' in joined


def test_config_rejects_unimplemented_database_type(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("LIKES999_DATABASE_TYPE", "postgres")
    s = Settings()
    problems = s.validate_for_environment()
    assert any("DATABASE_TYPE" in p for p in problems)


def test_config_accepts_sqlite_database_type(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("LIKES999_DATABASE_TYPE", "sqlite")
    s = Settings()
    assert not any("DATABASE_TYPE" in p for p in s.validate_for_environment())
