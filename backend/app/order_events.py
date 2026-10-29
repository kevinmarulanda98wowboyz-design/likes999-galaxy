"""M64 — Eventos de pedido: sobre tipado, outbox persistente y despachador.

Conecta el ciclo de vida de :mod:`app.task_queue` con el modulo de webhooks de
M63. Tres piezas:

* :class:`OrderEvent` — el sobre: identificador unico, ``correlation_id``,
  timestamp UTC y los datos minimos.
* :class:`OutboxStore` — un **transactional outbox** real en SQLite. Un evento
  se persiste *antes* de intentar entregarlo, de modo que la entrega sobrevive a
  un reinicio. No se afirma persistencia de nada que solo viva en memoria.
* :class:`OrderEventDispatcher` — emite el evento: lo persiste, lo registra en
  log estructurado y auditoria local, y **solo si** los webhooks estan
  habilitados intenta entregarlo por M63.

Reglas duras
------------
1. **Sin efectos externos por defecto.** Con ``webhooks_enabled=False`` no se
   abre ninguna conexion: el evento se registra y la fila queda sin entregar.
2. **El fallo de entrega no re-ejecuta la tarea.** El despachador captura
   cualquier error del webhook y lo devuelve como estado; nunca propaga una
   excepcion que pudiera hacer que el llamante reintente el trabajo de negocio.
3. **Idempotencia por identidad.** El ``event_id`` se deriva de
   ``(correlation_id, order_id, event)``: emitir el mismo estado dos veces no
   crea dos eventos ni dos entregas.
4. **Honestidad.** Un evento ``order.completed`` de una tarea simulada lleva
   ``simulated=true`` y ``confirmed=false``; nunca se inventa una cantidad de
   likes acreditados.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import sqlite3
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .webhooks import (
    ORDER_COMPLETED,
    ORDER_FAILED,
    ORDER_INCONCLUSIVE,
    ORDER_QUEUED,
    ORDER_STARTED,
)

logger = logging.getLogger("likes999.order_events")

# Los nombres de evento se reutilizan de M63 para no duplicar el vocabulario.
from .webhooks import build_payload as build_webhook_payload  # noqa: E402

#: Mapeo estado de tarea -> evento de pedido. ``COMPLETADA`` en la cola significa
#: "el trabajo termino dentro del simulador", NO "operacion externa confirmada":
#: por eso el evento es ``order.completed`` con ``confirmed=false``.
EVENT_BY_TASK_STATE: dict[str, str] = {
    "pendiente": ORDER_QUEUED,
    "en_curso": ORDER_STARTED,
    "completada": ORDER_COMPLETED,
    "fallida": ORDER_FAILED,
    "incierta": ORDER_INCONCLUSIVE,
}


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).isoformat()


@dataclass(frozen=True)
class OrderEvent:
    """Un evento de pedido, ya persistido."""

    event: str
    event_id: str
    correlation_id: str
    order_id: str
    at: str
    payload: dict = field(default_factory=dict)
    delivered: bool = False
    attempts: int = 0
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "event": self.event,
            "event_id": self.event_id,
            "correlation_id": self.correlation_id,
            "order_id": self.order_id,
            "at": self.at,
            "payload": self.payload,
            "delivered": self.delivered,
            "attempts": self.attempts,
            "note": self.note,
        }


def derive_event_id(correlation_id: str, order_id: str, event: str) -> str:
    """Identidad estable de un evento: emitir el mismo estado no lo duplica."""
    material = f"{correlation_id}:{order_id}:{event}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()[:32]


_SCHEMA = """
CREATE TABLE IF NOT EXISTS order_events (
    event_id        TEXT PRIMARY KEY,
    event           TEXT NOT NULL,
    correlation_id  TEXT NOT NULL,
    order_id        TEXT NOT NULL,
    at              TEXT NOT NULL,
    payload         TEXT NOT NULL DEFAULT '{}',
    delivered       INTEGER NOT NULL DEFAULT 0,
    attempts        INTEGER NOT NULL DEFAULT 0,
    note            TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_order_events_order ON order_events(order_id);
CREATE INDEX IF NOT EXISTS ix_order_events_pending ON order_events(delivered);
"""


class OutboxStore:
    """Transactional outbox en un archivo SQLite (WAL).

    Persistir primero y entregar despues es lo que hace la entrega
    *recuperable*: si el proceso muere tras ``record`` y antes de entregar, la
    fila sigue ahi y :meth:`pending` la devuelve.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, isolation_level=None, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def record(self, event: OrderEvent) -> tuple[OrderEvent, bool]:
        """Persiste el evento. Devuelve ``(evento, creado)``; creado=False si ya existia."""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM order_events WHERE event_id = ?", (event.event_id,)
            ).fetchone()
            if row is not None:
                conn.execute("COMMIT")
                return _row_to_event(row), False
            conn.execute(
                """INSERT INTO order_events
                   (event_id, event, correlation_id, order_id, at, payload,
                    delivered, attempts, note)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    event.event_id, event.event, event.correlation_id, event.order_id,
                    event.at, json.dumps(event.payload, ensure_ascii=False, sort_keys=True),
                    int(event.delivered), int(event.attempts), event.note,
                ),
            )
            conn.execute("COMMIT")
            return event, True
        finally:
            conn.close()

    def mark_delivered(self, event_id: str, *, attempts: int = 1, note: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE order_events SET delivered=1, attempts=?, note=? WHERE event_id=?",
                (int(attempts), note, event_id),
            )

    def mark_attempt(self, event_id: str, *, attempts: int, note: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE order_events SET attempts=?, note=? WHERE event_id=?",
                (int(attempts), note, event_id),
            )

    def get(self, event_id: str) -> OrderEvent | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM order_events WHERE event_id = ?", (event_id,)
            ).fetchone()
        return _row_to_event(row) if row else None

    def pending(self, *, limit: int = 100) -> list[OrderEvent]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM order_events WHERE delivered = 0 ORDER BY at LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [_row_to_event(r) for r in rows]

    def list(self, *, order_id: str = "", limit: int = 200) -> list[OrderEvent]:
        with self._connect() as conn:
            if order_id:
                rows = conn.execute(
                    "SELECT * FROM order_events WHERE order_id = ? ORDER BY at LIMIT ?",
                    (order_id, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM order_events ORDER BY at LIMIT ?", (int(limit),)
                ).fetchall()
        return [_row_to_event(r) for r in rows]


def _row_to_event(row: sqlite3.Row) -> OrderEvent:
    return OrderEvent(
        event=row["event"],
        event_id=row["event_id"],
        correlation_id=row["correlation_id"],
        order_id=row["order_id"],
        at=row["at"],
        payload=json.loads(row["payload"] or "{}"),
        delivered=bool(row["delivered"]),
        attempts=int(row["attempts"]),
        note=row["note"],
    )


@dataclass
class EmitResult:
    """Resultado de emitir un evento. La entrega nunca lanza: se describe."""

    event: OrderEvent
    created: bool
    delivered: bool = False
    skipped: bool = False
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "created": self.created,
            "delivered": self.delivered,
            "skipped": self.skipped,
            "error": self.error,
            **self.event.to_dict(),
        }


class OrderEventDispatcher:
    """Emite eventos de pedido al outbox y, opcionalmente, a los webhooks.

    ``webhook_dispatcher`` es un :class:`app.webhooks.WebhookDispatcher`. Solo se
    usa si ``webhooks_enabled=True``. Cualquier excepcion que lance se captura:
    un webhook caido **no** puede tumbar el trabajo de negocio ni provocar que se
    re-ejecute.
    """

    def __init__(
        self,
        store: OutboxStore,
        *,
        webhooks_enabled: bool = False,
        webhook_dispatcher=None,
        clock: Callable[[], dt.datetime] | None = None,
        logger_: logging.Logger | None = None,
    ) -> None:
        self.store = store
        self.webhooks_enabled = bool(webhooks_enabled)
        self.webhook_dispatcher = webhook_dispatcher
        self._clock = clock or _utcnow
        self._log = logger_ or logger

    def emit(
        self,
        event: str,
        *,
        order_id: str,
        correlation_id: str = "",
        payload: dict | None = None,
        at: dt.datetime | None = None,
    ) -> EmitResult:
        moment = at or self._clock()
        corr = correlation_id or order_id or uuid.uuid4().hex
        event_id = derive_event_id(corr, order_id, event)
        envelope = OrderEvent(
            event=event,
            event_id=event_id,
            correlation_id=corr,
            order_id=order_id,
            at=_iso(moment),
            payload=dict(payload or {}),
        )
        stored, created = self.store.record(envelope)

        # Log estructurado: siempre, con o sin webhooks.
        self._log.info(
            "order_event %s",
            json.dumps(
                {
                    "event": stored.event,
                    "event_id": stored.event_id,
                    "correlation_id": stored.correlation_id,
                    "order_id": stored.order_id,
                    "at": stored.at,
                    "confirmed": bool(stored.payload.get("confirmed", False)),
                    "simulated": bool(stored.payload.get("simulated", True)),
                },
                ensure_ascii=False,
                sort_keys=True,
            ),
        )

        result = EmitResult(event=stored, created=created)

        if not self.webhooks_enabled or self.webhook_dispatcher is None:
            result.skipped = True
            result.error = "webhooks deshabilitados: no se abre red"
            self.store.mark_attempt(stored.event_id, attempts=stored.attempts, note=result.error)
            return result

        try:
            outcome = self.webhook_dispatcher.deliver(
                event, self._webhook_payload(stored), client_id=None, event_id=event_id
            )
        except Exception as exc:  # noqa: BLE001 - la entrega nunca propaga
            result.error = f"{type(exc).__name__}: {exc}"
            self.store.mark_attempt(
                stored.event_id, attempts=stored.attempts + 1, note=result.error
            )
            return result

        delivered = bool(getattr(outcome, "delivered", 0))
        result.delivered = delivered
        if delivered:
            self.store.mark_delivered(stored.event_id, attempts=stored.attempts + 1, note="entregado")
        else:
            result.error = "sin entrega confirmada"
            self.store.mark_attempt(
                stored.event_id, attempts=stored.attempts + 1, note=result.error
            )
        return result

    @staticmethod
    def _webhook_payload(event: OrderEvent) -> dict:
        payload = event.payload or {}
        body = build_webhook_payload(
            event.event,
            order_id=event.order_id,
            status=str(payload.get("status", "")),
            confirmed=bool(payload.get("confirmed", False)),
        )
        # Honestidad explicita: un evento de laboratorio declara que es simulado
        # y que no esta confirmado, ademas del correlation_id.
        body["simulated"] = bool(payload.get("simulated", True))
        body["correlation_id"] = event.correlation_id
        return body

    def emit_for_task(
        self, task, *, payload: dict | None = None
    ) -> EmitResult | None:
        """Emite el evento correspondiente al estado de una tarea.

        Devuelve ``None`` si el estado no tiene evento asociado (p. ej.
        ``cancelada``), en vez de inventar uno.
        """
        event = EVENT_BY_TASK_STATE.get(str(getattr(task, "state", "")))
        if event is None:
            return None
        data = dict(payload or {})
        data.setdefault("order_id", task.id)
        data.setdefault("status", task.state)
        return self.emit(
            event,
            order_id=task.id,
            correlation_id=task.id,
            payload=data,
        )


__all__ = [
    "EVENT_BY_TASK_STATE",
    "EmitResult",
    "OrderEvent",
    "OrderEventDispatcher",
    "OutboxStore",
    "derive_event_id",
    "ORDER_QUEUED",
    "ORDER_STARTED",
    "ORDER_COMPLETED",
    "ORDER_FAILED",
    "ORDER_INCONCLUSIVE",
]
