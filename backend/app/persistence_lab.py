"""Persistence lab (M55, Fase 5).

A **local, synthetic** lab that proves the *instrumentation* can tell a local
animation apart from a persistent write. It is not a like service and it never
talks to Free Fire, Garena, Discord or any provider.

Why it exists
-------------
A button that changes a number on screen proves nothing: the change may be an
animation, a cached value, or a client-side guess. The only honest way to show
the instrumentation distinguishes those cases is to have a lab where the write
is real *and local*: a row in a SQLite database, written by this process, read
back by a separate connection. If the instrumentation reports "persisted" here,
it is because a second, independent read of the database saw the new value.

Everything this module produces is tagged ``synthetic``. It must never be mixed
with real Free Fire evidence.

Design
------
* One ``SQLite`` file holds the counter (a single row).
* ``write_likes`` performs a real ``UPDATE`` and returns the new value from the
  database, not from memory.
* ``read_likes`` opens a **fresh** connection and reads the row, so a cached
  in-memory value cannot masquerade as persistence.
* ``button_press`` models the observed flow: press -> write -> independent read,
  all recorded in an :class:`EventTracer` with ``Provenance.SANDBOX``.
* Modes ``error`` and ``delay`` let a test prove the tracer records failures and
  timeouts, not just successes.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from .event_trace import EventKind, EventTracer, Provenance

#: Every result from this lab carries this tag. A reader must never see a lab
#: number without it.
SYNTHETIC_TAG = "synthetic"


@dataclass(frozen=True)
class LabWriteResult:
    """The outcome of one local write attempt."""

    ok: bool
    before: int
    after: int
    persisted: bool
    error: str = ""
    duration_ms: int = 0
    synthetic: bool = True

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "before": self.before,
            "after": self.after,
            "persisted": self.persisted,
            "error": self.error,
            "duration_ms": self.duration_ms,
            "synthetic": self.synthetic,
        }


class PersistenceLab:
    """A loopback SQLite lab with a controllable counter.

    Usage::

        with PersistenceLab(path) as lab:
            lab.seed(1000)
            result = lab.press_button(86)      # real local write + re-read
            assert result.persisted
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self.tracer = EventTracer(correlation_id="lab")
        self._init_db()

    # ------------------------------------------------------------------ #
    # Storage
    # ------------------------------------------------------------------ #
    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS counter ("
                "  id INTEGER PRIMARY KEY CHECK (id = 1),"
                "  likes INTEGER NOT NULL"
                ")"
            )
            conn.execute("INSERT OR IGNORE INTO counter (id, likes) VALUES (1, 0)")
            conn.commit()

    def seed(self, likes: int) -> int:
        """Set the authoritative counter. This is the lab's own knob."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE counter SET likes = ? WHERE id = 1", (int(likes),))
            conn.commit()
        return self.read_likes()

    def read_likes(self) -> int:
        """Read the counter from a **fresh** connection (no in-process cache)."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT likes FROM counter WHERE id = 1").fetchone()
        return int(row[0]) if row else 0

    # ------------------------------------------------------------------ #
    # The observed operation
    # ------------------------------------------------------------------ #
    def press_button(self, amount: int, *, mode: str = "ok") -> LabWriteResult:
        """Model a button press: write locally, then re-read independently.

        ``mode``: ``ok`` writes; ``error`` writes nothing and returns an error;
        ``delay`` sleeps before writing, to exercise timeout handling.
        """
        if amount < 0:
            raise ValueError("el laboratorio no admite cantidades negativas")
        before = self.read_likes()
        self.tracer.record(
            EventKind.PROFILE_READ,
            provenance=Provenance.SANDBOX,
            from_state="idle",
            to_state="pressed",
            detail="Lectura base del laboratorio local.",
            result="ok",
            labels={"lab": "true", "tag": SYNTHETIC_TAG},
        )

        if mode == "error":
            self.tracer.record(
                EventKind.ERROR,
                provenance=Provenance.SANDBOX,
                from_state="pressed",
                to_state="error",
                detail="Escritura simulada fallida en el laboratorio.",
                result="error",
                labels={"lab": "true", "tag": SYNTHETIC_TAG},
            )
            return LabWriteResult(ok=False, before=before, after=before, persisted=False, error="lab_write_failed")

        started = time.monotonic()
        if mode == "delay":
            time.sleep(0.05)

        target = before + amount
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE counter SET likes = ? WHERE id = 1", (target,))
            conn.commit()
        duration_ms = int((time.monotonic() - started) * 1000)

        # The independent read: a *new* connection must see the new value.
        after = self.read_likes()
        persisted = after == target and after != before

        self.tracer.record(
            EventKind.DISPATCH,
            provenance=Provenance.SANDBOX,
            from_state="pressed",
            to_state="written",
            detail="Escritura local en la base de datos del laboratorio.",
            result="ok",
            duration_ms=duration_ms,
            labels={"lab": "true", "tag": SYNTHETIC_TAG},
        )
        self.tracer.record(
            EventKind.COUNTER_READ,
            provenance=Provenance.SANDBOX,
            from_state="written",
            to_state="verified" if persisted else "unverified",
            detail="Relectura independiente del contador del laboratorio.",
            result="persisted" if persisted else "not_persisted",
            labels={"lab": "true", "tag": SYNTHETIC_TAG},
        )
        return LabWriteResult(
            ok=True, before=before, after=after, persisted=persisted, duration_ms=duration_ms
        )

    # ------------------------------------------------------------------ #
    # Duplicate / retry behaviour
    # ------------------------------------------------------------------ #
    def press_button_idempotent(self, amount: int, *, request_id: str) -> LabWriteResult:
        """A press that is a no-op if ``request_id`` was already applied.

        This models the idempotency an emitter would need: a retried request must
        not double the effect.
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS applied (request_id TEXT PRIMARY KEY, amount INTEGER)"
            )
            conn.commit()
        already = self._is_applied(request_id)
        if already:
            current = self.read_likes()
            self.tracer.record(
                EventKind.VERIFICATION,
                provenance=Provenance.SANDBOX,
                detail="Solicitud repetida; no se vuelve a aplicar.",
                result="duplicate_ignored",
                labels={"lab": "true", "tag": SYNTHETIC_TAG, "request_id": request_id},
            )
            return LabWriteResult(ok=True, before=current, after=current, persisted=False)

        result = self.press_button(amount)
        if result.ok:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO applied (request_id, amount) VALUES (?, ?)",
                    (request_id, amount),
                )
                conn.commit()
        return result

    def _is_applied(self, request_id: str) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT 1 FROM applied WHERE request_id = ?", (request_id,)
            ).fetchone()
        return row is not None

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def __enter__(self) -> "PersistenceLab":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None


__all__ = ["PersistenceLab", "LabWriteResult", "SYNTHETIC_TAG"]
