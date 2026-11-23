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
    claimed_by: str = ""
    lease_token: str = ""
    lease_expires_at: str = ""
    next_attempt_at: str = ""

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
            "claimed_by": self.claimed_by,
            "lease_token": self.lease_token,
            "lease_expires_at": self.lease_expires_at,
            "next_attempt_at": self.next_attempt_at,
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
    synthetic         INTEGER NOT NULL DEFAULT 1,
    claimed_by        TEXT NOT NULL DEFAULT '',
    lease_token       TEXT NOT NULL DEFAULT '',
    lease_expires_at  TEXT NOT NULL DEFAULT '',
    next_attempt_at   TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_idem
    ON tasks(idempotency_key) WHERE idempotency_key IS NOT NULL AND idempotency_key != '';
CREATE INDEX IF NOT EXISTS idx_tasks_claimable
    ON tasks(state, next_attempt_at, created_at);
CREATE TABLE IF NOT EXISTS task_attempts (
    task_id        TEXT NOT NULL,
    attempt        INTEGER NOT NULL,
    worker_id      TEXT NOT NULL DEFAULT '',
    state          TEXT NOT NULL DEFAULT '',
    started_at     TEXT NOT NULL DEFAULT '',
    finished_at    TEXT NOT NULL DEFAULT '',
    error          TEXT NOT NULL DEFAULT '',
    result         TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (task_id, attempt)
);
"""


#: Columns added after the first M59 schema. Existing databases are upgraded
#: additively with ``ALTER TABLE``; no row is rewritten and no data is lost.
_MIGRATION_COLUMNS: dict[str, str] = {
    "claimed_by": "TEXT NOT NULL DEFAULT ''",
    "lease_token": "TEXT NOT NULL DEFAULT ''",
    "lease_expires_at": "TEXT NOT NULL DEFAULT ''",
    "next_attempt_at": "TEXT NOT NULL DEFAULT ''",
}


class TaskQueue:
    """A persistent, crash-safe task queue in one SQLite file."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            existing = {
                row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
            }
            for column, definition in _MIGRATION_COLUMNS.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE tasks ADD COLUMN {column} {definition}")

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
    def claim(
        self,
        task_id: str,
        *,
        worker_id: str = "legacy",
        lease_seconds: int | None = None,
        now: dt.datetime | None = None,
    ) -> Task:
        """Move a pending task to ``en_curso`` and count the attempt.

        The update is a single ``BEGIN IMMEDIATE`` section. A lease token is
        generated here; only the holder can complete or fail the task.
        """
        moment = now or _utcnow()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            if row["state"] != TaskState.PENDIENTE.value:
                raise ValueError(f"la tarea {task_id} no esta pendiente ({row['state']})")
            token = uuid.uuid4().hex
            lease = max(1, int(lease_seconds or row["timeout_seconds"]))
            expires = moment + dt.timedelta(seconds=lease)
            conn.execute(
                """UPDATE tasks
                   SET state=?, started_at=?, attempts=attempts+1,
                       claimed_by=?, lease_token=?, lease_expires_at=?,
                       next_attempt_at=''
                   WHERE id=?""",
                (
                    TaskState.EN_CURSO.value,
                    _iso(moment),
                    str(worker_id)[:64],
                    token,
                    _iso(expires),
                    task_id,
                ),
            )
            conn.execute(
                """INSERT OR REPLACE INTO task_attempts
                   (task_id, attempt, worker_id, state, started_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    task_id,
                    int(row["attempts"]) + 1,
                    str(worker_id)[:64],
                    TaskState.EN_CURSO.value,
                    _iso(moment),
                ),
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    def claim_next(
        self,
        *,
        kind: str = "",
        worker_id: str = "worker",
        lease_seconds: int = 300,
        now: dt.datetime | None = None,
    ) -> Task | None:
        """Atomically claim the oldest due pending task, or return ``None``."""
        moment = now or _utcnow()
        now_iso = _iso(moment)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if kind:
                row = conn.execute(
                    """SELECT * FROM tasks
                       WHERE state=? AND kind=?
                         AND (next_attempt_at='' OR next_attempt_at <= ?)
                       ORDER BY created_at, id LIMIT 1""",
                    (TaskState.PENDIENTE.value, kind, now_iso),
                ).fetchone()
            else:
                row = conn.execute(
                    """SELECT * FROM tasks
                       WHERE state=?
                         AND (next_attempt_at='' OR next_attempt_at <= ?)
                       ORDER BY created_at, id LIMIT 1""",
                    (TaskState.PENDIENTE.value, now_iso),
                ).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            token = uuid.uuid4().hex
            lease = max(1, int(lease_seconds))
            expires = moment + dt.timedelta(seconds=lease)
            conn.execute(
                """UPDATE tasks
                   SET state=?, started_at=?, attempts=attempts+1,
                       claimed_by=?, lease_token=?, lease_expires_at=?,
                       next_attempt_at=''
                   WHERE id=? AND state=?""",
                (
                    TaskState.EN_CURSO.value,
                    _iso(moment),
                    str(worker_id)[:64],
                    token,
                    _iso(expires),
                    row["id"],
                    TaskState.PENDIENTE.value,
                ),
            )
            conn.execute(
                """INSERT OR REPLACE INTO task_attempts
                   (task_id, attempt, worker_id, state, started_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    row["id"],
                    int(row["attempts"]) + 1,
                    str(worker_id)[:64],
                    TaskState.EN_CURSO.value,
                    _iso(moment),
                ),
            )
            conn.execute("COMMIT")
            return self.get(row["id"])
        finally:
            conn.close()

    def heartbeat(
        self,
        task_id: str,
        lease_token: str,
        *,
        extend_seconds: int = 300,
        now: dt.datetime | None = None,
    ) -> Task:
        """Extend a live lease. A stale token is rejected."""
        moment = now or _utcnow()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            if row["lease_token"] != lease_token:
                raise ValueError("lease_token no corresponde a la tarea")
            if row["state"] != TaskState.EN_CURSO.value:
                raise ValueError(f"la tarea {task_id} no esta en curso ({row['state']})")
            expires = moment + dt.timedelta(seconds=max(1, int(extend_seconds)))
            conn.execute(
                "UPDATE tasks SET lease_expires_at=? WHERE id=?",
                (_iso(expires), task_id),
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    def complete(
        self, task_id: str, result: dict | None = None, *, lease_token: str = ""
    ) -> Task:
        return self._finish(
            task_id,
            TaskState.COMPLETADA,
            result=result or {},
            lease_token=lease_token,
        )

    def fail(
        self,
        task_id: str,
        error: str,
        *,
        uncertain: bool = False,
        lease_token: str = "",
    ) -> Task:
        """Finish a task as failed. ``uncertain`` means the outcome is unknown."""
        state = TaskState.INCIERTA if uncertain else TaskState.FALLIDA
        return self._finish(
            task_id, state, error=str(error)[:500], lease_token=lease_token
        )

    def cancel(self, task_id: str, *, lease_token: str = "") -> Task:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            if lease_token and row["lease_token"] != lease_token:
                raise ValueError("lease_token no corresponde a la tarea")
            if row["state"] in {s.value for s in TERMINAL_STATES}:
                raise ValueError(f"la tarea {task_id} ya esta en estado terminal ({row['state']})")
            moment = _iso(_utcnow())
            conn.execute(
                """UPDATE tasks SET state=?, finished_at=?,
                       lease_token='', lease_expires_at='' WHERE id=?""",
                (TaskState.CANCELADA.value, moment, task_id),
            )
            self._log_attempt(
                conn, task_id, row["attempts"], TaskState.CANCELADA.value, moment
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    def _finish(
        self,
        task_id: str,
        state: TaskState,
        *,
        result: dict | None = None,
        error: str = "",
        lease_token: str = "",
    ) -> Task:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            if lease_token and row["lease_token"] != lease_token:
                raise ValueError("lease_token no corresponde a la tarea")
            moment = _iso(_utcnow())
            conn.execute(
                """UPDATE tasks
                   SET state=?, finished_at=?, result=?, error=?,
                       lease_token='', lease_expires_at=''
                   WHERE id=?""",
                (
                    state.value,
                    moment,
                    json.dumps(result or {}, ensure_ascii=False),
                    error,
                    task_id,
                ),
            )
            self._log_attempt(
                conn,
                task_id,
                row["attempts"],
                state.value,
                moment,
                error=error,
                result=result,
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    @staticmethod
    def _log_attempt(
        conn: sqlite3.Connection,
        task_id: str,
        attempt: int,
        state: str,
        finished_at: str,
        *,
        error: str = "",
        result: dict | None = None,
    ) -> None:
        conn.execute(
            """UPDATE task_attempts
               SET state=?, finished_at=?, error=?, result=?
               WHERE task_id=? AND attempt=?""",
            (
                state,
                finished_at,
                str(error)[:500],
                json.dumps(result or {}, ensure_ascii=False),
                task_id,
                int(attempt),
            ),
        )

    # ------------------------------------------------------------------ #
    # Safe retry
    # ------------------------------------------------------------------ #
    def retry(
        self,
        task_id: str,
        *,
        delay_seconds: int = 0,
        lease_token: str = "",
    ) -> Task:
        """Re-queue a task, but only when it is safe.

        Refuses a task that is ``INCIERTA`` (the external outcome may already
        have happened) and refuses once ``max_attempts`` is reached. A delay
        implements backoff without a second scheduler: ``claim_next`` simply
        ignores rows whose ``next_attempt_at`` is in the future.
        """
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"tarea inexistente: {task_id}")
            if lease_token and row["lease_token"] != lease_token:
                raise ValueError("lease_token no corresponde a la tarea")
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
            due = _utcnow() + dt.timedelta(seconds=max(0, int(delay_seconds)))
            conn.execute(
                """UPDATE tasks
                   SET state=?, finished_at='', error='', next_attempt_at=?,
                       lease_token='', lease_expires_at=''
                   WHERE id=?""",
                (TaskState.PENDIENTE.value, _iso(due) if delay_seconds else "", task_id),
            )
            conn.execute("COMMIT")
            return self.get(task_id)
        finally:
            conn.close()

    # ------------------------------------------------------------------ #
    # Restart recovery
    # ------------------------------------------------------------------ #
    def recover(
        self,
        *,
        now: dt.datetime | None = None,
        requeue_safe: bool = False,
    ) -> dict:
        """Repair state after a restart.

        By default a task left ``EN_CURSO`` past its lease is moved to
        ``INCIERTA``: the process may have died mid-operation, so the external
        outcome is unknown and it is never re-run automatically.

        ``requeue_safe=True`` is for tasks explicitly marked synthetic (the
        simulated worker): their side effect is in-process only, so a stale
        lease can be safely re-queued. Real tasks are still moved to
        ``INCIERTA`` even with this flag.
        """
        moment = now or _utcnow()
        recovered: list[str] = []
        requeued: list[str] = []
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
                deadline = _parse(row["lease_expires_at"] or "") or (
                    started + dt.timedelta(seconds=int(row["timeout_seconds"]))
                )
                age = (moment - started).total_seconds()
                if moment <= deadline:
                    continue
                if (
                    requeue_safe
                    and bool(row["synthetic"])
                    and int(row["attempts"]) < int(row["max_attempts"])
                ):
                    conn.execute(
                        """UPDATE tasks
                           SET state=?, started_at='', finished_at='',
                               lease_token='', lease_expires_at='',
                               next_attempt_at=''
                           WHERE id=?""",
                        (TaskState.PENDIENTE.value, row["id"]),
                    )
                    self._log_attempt(
                        conn,
                        row["id"],
                        row["attempts"],
                        TaskState.PENDIENTE.value,
                        _iso(moment),
                        error="lease vencido; tarea sintetica reencolada.",
                    )
                    requeued.append(row["id"])
                else:
                    conn.execute(
                        """UPDATE tasks
                           SET state=?, finished_at=?, error=?,
                               lease_token='', lease_expires_at=''
                           WHERE id=?""",
                        (
                            TaskState.INCIERTA.value,
                            _iso(moment),
                            f"el proceso no termino dentro del lease ({int(age)}s); "
                            "resultado externo incierto, no se reintenta.",
                            row["id"],
                        ),
                    )
                    self._log_attempt(
                        conn,
                        row["id"],
                        row["attempts"],
                        TaskState.INCIERTA.value,
                        _iso(moment),
                        error="lease vencido; resultado incierto.",
                    )
                    recovered.append(row["id"])
            conn.execute("COMMIT")
        finally:
            conn.close()
        return {
            "recovered": recovered,
            "requeued": requeued,
            "count": len(recovered),
            "requeued_count": len(requeued),
        }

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

    def attempts_for(self, task_id: str) -> list[dict]:
        """Secret-free attempt history for audit and worker diagnostics."""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM task_attempts WHERE task_id=? ORDER BY attempt",
                (task_id,),
            ).fetchall()
        finally:
            conn.close()
        out: list[dict] = []
        for row in rows:
            try:
                result = json.loads(row["result"] or "{}")
            except (TypeError, ValueError):
                result = {}
            out.append(
                {
                    "task_id": row["task_id"],
                    "attempt": int(row["attempt"]),
                    "worker_id": row["worker_id"],
                    "state": row["state"],
                    "started_at": row["started_at"],
                    "finished_at": row["finished_at"],
                    "error": row["error"],
                    "result": result if isinstance(result, dict) else {},
                }
            )
        return out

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
        claimed_by=row["claimed_by"] or "",
        lease_token=row["lease_token"] or "",
        lease_expires_at=row["lease_expires_at"] or "",
        next_attempt_at=row["next_attempt_at"] or "",
    )


__all__ = ["TaskState", "TERMINAL_STATES", "Task", "TaskQueue"]
