"""M59 — persistent task queue.

A small, dependency-free job queue backed by its own SQLite file (the same
pattern as :mod:`app.persistence_lab`: a real write, read back over a separate
connection). It exists so the engine can run multi-step work — an observation,
a report, a manual action — across restarts without ever duplicating an
operation or re-running something whose outcome is unknown.

The rules that matter
---------------------
* **Idempotent enqueue.** A task with an ``idempotency_key`` is enqueued once;
  a second call returns the original row instead of a duplicate.
* **No blind retries.** A task that failed *cleanly* (``FALLIDA``) may be retried
  explicitly, up to ``max_attempts``. A task whose external outcome is *unknown*
  (``INCIERTA``) is **never** retried automatically: the outcome might already
  have happened, and re-running would double an external effect.
* **Restart recovery.** On start, tasks left ``EN_CURSO`` past their timeout are
  moved to ``INCIERTA``, not re-queued. Pending tasks stay pending.
* **Honest provenance.** Every task carries a provenance and a ``synthetic``
  flag so a lab task is never mistaken for a real one.
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from .event_trace import Provenance


class TaskState(str, Enum):
    """Lifecycle of a queued task."""

    PENDIENTE = "pendiente"
    EN_CURSO = "en_curso"
    COMPLETADA = "completada"
    FALLIDA = "fallida"       # failed cleanly: retry is safe
    CANCELADA = "cancelada"
    INCIERTA = "incierta"     # external outcome unknown: never auto-retried


#: States a task can no longer leave.
TERMINAL_STATES = frozenset(
    {TaskState.COMPLETADA, TaskState.FALLIDA, TaskState.CANCELADA, TaskState.INCIERTA}
)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(moment: dt.datetime | None) -> str:
    return moment.isoformat() if moment else ""


@dataclass(frozen=True)
class Task:
    """One queued task, as stored."""

    id: str
    kind: str
    state: str
    idempotency_key: str
    created_at: str
    started_at: str
    finished_at: str
    timeout_seconds: int
    attempts: int
    max_attempts: int
    result: dict
    error: str
    provenance: str
    synthetic: bool

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "idempotency_key": self.idempotency_key,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "timeout_seconds": self.timeout_seconds,
            "attempts": self.attempts,
            "max_attempts": self.max_attempts,
            "result": self.result,
            "error": self.error,
            "provenance": self.provenance,
            "synthetic": self.synthetic,
        }


_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id                TEXT PRIMARY KEY,
    kind              TEXT NOT NULL,
    state             TEXT NOT NULL,
    idempotency_key   TEXT,
    created_at        TEXT NOT NULL,
    started_at        TEXT NOT NULL DEFAULT '',
    finished_at       TEXT NOT NULL DEFAULT '',
    timeout_seconds   INTEGER NOT NULL DEFAULT 300,
    attempts          INTEGER NOT NULL DEFAULT 0,
    max_attempts      INTEGER NOT NULL DEFAULT 1,
    result            TEXT NOT NULL DEFAULT '{}',
    error             TEXT NOT NULL DEFAULT '',
    provenance        TEXT NOT NULL DEFAULT 'sample',
    synthetic         INTEGER NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_idem
    ON tasks(idempotency_key) WHERE idempotency_key IS NOT NULL AND idempotency_key != '';
"""


class TaskQueue:
    """A persistent, crash-safe task queue in one SQLite file."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, isolation_level=None, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    # ------------------------------------------------------------------ #
    # Enqueue (idempotent)
    # ------------------------------------------------------------------ #
    def enqueue(
        self,
        kind: str,
        *,
        idempotency_key: str = "",
        timeout_seconds: int = 300,
        max_attempts: int = 1,
        provenance: Provenance = Provenance.SAMPLE,
        synthetic: bool = True,
        task_id: str = "",
    ) -> tuple[Task, bool]:
        """Add a task. Returns ``(task, created)``; ``created`` is False on a replay."""
        key = str(idempotency_key or "").strip()[:128]
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if key:
                row = conn.execute(
                    "SELECT * FROM tasks WHERE idempotency_key = ?", (key,)
                ).fetchone()
                if row is not None:
                    conn.execute("COMMIT")
                    return _row_to_task(row), False
            tid = task_id or uuid.uuid4().hex
            conn.execute(
                """INSERT INTO tasks
                   (id, kind, state, idempotency_key, created_at, timeout_seconds,
                    max_attempts, provenance, synthetic)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tid,
                    str(kind)[:64],
                    TaskState.PENDIENTE.value,
                    key,
                    _iso(_utcnow()),
                    max(1, int(timeout_seconds)),
                    max(1, int(max_attempts)),
                    provenance.value,
                    1 if synthetic else 0,
                ),
            )
            conn.execute("COMMIT")
            return self.get(tid), True
        finally:
            conn.close()

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def claim(self, task_id: str) -> Task:
        """Move a pending task to ``en_curso`` and count the attempt."""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            if row["state"] != TaskState.PENDIENTE.value:
                raise ValueError(f"la tarea {task_id} no esta pendiente ({row['state']})")
            conn.execute(
                "UPDATE tasks SET state=?, started_at=?, attempts=attempts+1 WHERE id=?",
                (TaskState.EN_CURSO.value, _iso(_utcnow()), task_id),
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    def complete(self, task_id: str, result: dict | None = None) -> Task:
        return self._finish(task_id, TaskState.COMPLETADA, result=result or {})

    def fail(self, task_id: str, error: str, *, uncertain: bool = False) -> Task:
        """Finish a task as failed. ``uncertain`` means the outcome is unknown."""
        state = TaskState.INCIERTA if uncertain else TaskState.FALLIDA
        return self._finish(task_id, state, error=str(error)[:500])

    def cancel(self, task_id: str) -> Task:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            if row["state"] in {s.value for s in TERMINAL_STATES}:
                raise ValueError(f"la tarea {task_id} ya esta en estado terminal ({row['state']})")
            conn.execute(
                "UPDATE tasks SET state=?, finished_at=? WHERE id=?",
                (TaskState.CANCELADA.value, _iso(_utcnow()), task_id),
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    def _finish(self, task_id: str, state: TaskState, *, result: dict | None = None, error: str = "") -> Task:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            conn.execute(
                "UPDATE tasks SET state=?, finished_at=?, result=?, error=? WHERE id=?",
                (
                    state.value,
                    _iso(_utcnow()),
                    json.dumps(result or {}, ensure_ascii=False),
                    error,
                    task_id,
                ),
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    # ------------------------------------------------------------------ #
    # Safe retry
    # ------------------------------------------------------------------ #
    def retry(self, task_id: str) -> Task:
        """Re-queue a task, but only when it is safe.

        Refuses a task that is ``INCIERTA`` (the external outcome may already
        have happened) and refuses once ``max_attempts`` is reached. The retry
        resets the task to ``pendiente`` so the next :meth:`claim` runs it.
        """
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            if row["state"] == TaskState.INCIERTA.value:
                raise ValueError(
                    "no se reintenta una tarea incierta: el efecto externo pudo "
                    "haber ocurrido ya; reintentar podria duplicarlo."
                )
            if row["state"] not in (TaskState.FALLIDA.value, TaskState.PENDIENTE.value):
                raise ValueError(f"la tarea {task_id} no es reintentable ({row['state']})")
            if row["attempts"] >= row["max_attempts"]:
                raise ValueError(
                    f"la tarea {task_id} agoto sus intentos "
                    f"({row['attempts']}/{row['max_attempts']})."
                )
            conn.execute(
                "UPDATE tasks SET state=?, finished_at='', error='' WHERE id=?",
                (TaskState.PENDIENTE.value, task_id),
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    # ------------------------------------------------------------------ #
    # Restart recovery
    # ------------------------------------------------------------------ #
    def recover(self, *, now: dt.datetime | None = None) -> dict:
        """Repair state after a restart.

        A task left ``EN_CURSO`` past its timeout is moved to ``INCIERTA`` — the
        process may have died mid-operation, so the outcome is unknown and it is
        never re-run automatically. Pending tasks are left pending (they never
        started). Returns a summary of what changed.
        """
        moment = now or _utcnow()
        recovered: list[str] = []
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT * FROM tasks WHERE state = ?", (TaskState.EN_CURSO.value,)
            ).fetchall()
            for row in rows:
                started = _parse(row["started_at"])
                if started is None:
                    continue
                age = (moment - started).total_seconds()
                if age > int(row["timeout_seconds"]):
                    conn.execute(
                        "UPDATE tasks SET state=?, finished_at=?, error=? WHERE id=?",
                        (
                            TaskState.INCIERTA.value,
                            _iso(moment),
                            f"el proceso no termino dentro del timeout ({int(age)}s); "
                            "resultado externo incierto, no se reintenta.",
                            row["id"],
                        ),
                    )
                    recovered.append(row["id"])
            conn.execute("COMMIT")
        finally:
            conn.close()
        return {"recovered": recovered, "count": len(recovered)}

    # ------------------------------------------------------------------ #
    # Reading
    # ------------------------------------------------------------------ #
    def get(self, task_id: str) -> Task:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        finally:
            conn.close()
        if row is None:
            raise KeyError(f"tarea inexistente: {task_id}")
        return _row_to_task(row)

    def list(self, *, state: str = "", limit: int = 100) -> list[Task]:
        conn = self._connect()
        try:
            if state:
                rows = conn.execute(
                    "SELECT * FROM tasks WHERE state = ? ORDER BY created_at DESC LIMIT ?",
                    (state, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (int(limit),)
                ).fetchall()
        finally:
            conn.close()
        return [_row_to_task(r) for r in rows]

    def stats(self) -> dict:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT state, COUNT(*) AS n FROM tasks GROUP BY state"
            ).fetchall()
        finally:
            conn.close()
        return {r["state"]: r["n"] for r in rows}


def _parse(value: str) -> dt.datetime | None:
    try:
        moment = dt.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment


def _row_to_task(row: sqlite3.Row) -> Task:
    try:
        result = json.loads(row["result"] or "{}")
    except (TypeError, ValueError):
        result = {}
    return Task(
        id=row["id"],
        kind=row["kind"],
        state=row["state"],
        idempotency_key=row["idempotency_key"] or "",
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        timeout_seconds=row["timeout_seconds"],
        attempts=row["attempts"],
        max_attempts=row["max_attempts"],
        result=result if isinstance(result, dict) else {},
        error=row["error"],
        provenance=row["provenance"],
        synthetic=bool(row["synthetic"]),
    )


__all__ = ["TaskState", "TERMINAL_STATES", "Task", "TaskQueue"]
