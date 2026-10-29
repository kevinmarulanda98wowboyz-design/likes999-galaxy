"""M59 — task queue tests: idempotency, safe retry, restart recovery, no blind retries."""

from __future__ import annotations

import datetime as dt

import pytest

from app.task_queue import TERMINAL_STATES, TaskQueue, TaskState


@pytest.fixture()
def queue(tmp_path):
    return TaskQueue(tmp_path / "tasks.db")


def test_enqueue_is_idempotent(queue):
    t1, created1 = queue.enqueue("observe", idempotency_key="op-1")
    t2, created2 = queue.enqueue("observe", idempotency_key="op-1")
    assert created1 is True and created2 is False
    assert t1.id == t2.id
    assert len(queue.list()) == 1


def test_lifecycle_pending_to_completed(queue):
    task, _ = queue.enqueue("observe", idempotency_key="op-2")
    assert task.state == TaskState.PENDIENTE.value
    claimed = queue.claim(task.id)
    assert claimed.state == TaskState.EN_CURSO.value and claimed.attempts == 1
    done = queue.complete(task.id, result={"likes": 100})
    assert done.state == TaskState.COMPLETADA.value
    assert done.result == {"likes": 100}


def test_claim_is_rejected_when_not_pending(queue):
    task, _ = queue.enqueue("observe")
    queue.claim(task.id)
    with pytest.raises(ValueError):
        queue.claim(task.id)


def test_clean_failure_can_be_retried(queue):
    task, _ = queue.enqueue("observe", max_attempts=3)
    queue.claim(task.id)
    queue.fail(task.id, "timeout limpio")
    again = queue.retry(task.id)
    assert again.state == TaskState.PENDIENTE.value
    assert again.error == ""


def test_uncertain_task_is_never_auto_retried(queue):
    task, _ = queue.enqueue("dispatch", max_attempts=3)
    queue.claim(task.id)
    queue.fail(task.id, "sin respuesta", uncertain=True)
    assert queue.get(task.id).state == TaskState.INCIERTA.value
    with pytest.raises(ValueError):
        queue.retry(task.id)


def test_retry_stops_after_max_attempts(queue):
    task, _ = queue.enqueue("observe", max_attempts=1)
    queue.claim(task.id)
    queue.fail(task.id, "fallo")
    with pytest.raises(ValueError):
        queue.retry(task.id)


def test_cancel_terminal_task_is_rejected(queue):
    task, _ = queue.enqueue("observe")
    queue.claim(task.id)
    queue.complete(task.id)
    with pytest.raises(ValueError):
        queue.cancel(task.id)


def test_recover_marks_stale_in_progress_uncertain(queue):
    task, _ = queue.enqueue("observe", timeout_seconds=60)
    queue.claim(task.id)
    # Simulate a restart 10 minutes later.
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10)
    summary = queue.recover(now=later)
    assert task.id in summary["recovered"]
    assert queue.get(task.id).state == TaskState.INCIERTA.value


def test_recover_leaves_fresh_in_progress_alone(queue):
    task, _ = queue.enqueue("observe", timeout_seconds=600)
    queue.claim(task.id)
    summary = queue.recover()
    assert summary["count"] == 0
    assert queue.get(task.id).state == TaskState.EN_CURSO.value


def test_recover_leaves_pending_pending(queue):
    task, _ = queue.enqueue("observe")
    queue.recover()
    assert queue.get(task.id).state == TaskState.PENDIENTE.value


def test_stats_counts_by_state(queue):
    a, _ = queue.enqueue("x")
    queue.enqueue("y")
    queue.claim(a.id)
    stats = queue.stats()
    assert stats.get(TaskState.EN_CURSO.value) == 1
    assert stats.get(TaskState.PENDIENTE.value) == 1


def test_terminal_states_are_closed(queue):
    task, _ = queue.enqueue("x")
    queue.claim(task.id)
    queue.fail(task.id, "e")
    assert queue.get(task.id).state in {s.value for s in TERMINAL_STATES}


def test_unknown_task_raises(queue):
    with pytest.raises(KeyError):
        queue.get("nope")


def test_queue_has_no_network_capability():
    import ast
    import inspect

    import app.task_queue as mod

    tree = ast.parse(inspect.getsource(mod))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & {"socket", "requests", "httpx", "urllib", "http", "aiohttp"})
