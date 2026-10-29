"""M63 — Webhooks B2B: firmas HMAC, proteccion SSRF, reintentos e idempotencia.

Este modulo entrega **eventos de pedido** a endpoints que el cliente registra. Es
un seam real (no un fake): tiene almacen de suscripciones y de entregas, firma
HMAC-SHA256, ventana anti-replay, validacion SSRF y reintentos acotados.

Tres reglas duras, coherentes con el resto del proyecto:

1. **Apagado por defecto.** Con ``LIKES999_WEBHOOKS_ENABLED=false`` el despachador
   **no abre red**: registra la entrega como ``omitida_deshabilitado``. Asi una
   prueba no puede provocar egreso por accidente.
2. **SSRF primero.** Ninguna URL se usa antes de pasar :func:`validate_webhook_url`.
   Se bloquean loopback, privadas, link-local, metadatos y cualquier host cuyo DNS
   resuelva a esas direcciones.
3. **Un HTTP 2xx no confirma likes.** El payload declara ``confirmed`` y el estado
   del pedido; nunca atribuye una entrega no verificada.

La entrega se hace por un ``transport`` inyectable, de modo que las pruebas no
dependen de Internet.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import sqlite3
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Protocol
from urllib.parse import urlsplit

# --------------------------------------------------------------------------- #
# Vocabulario
# --------------------------------------------------------------------------- #

#: Eventos B2B. Se mantienen pocos y con nombre estable: cambiarlos rompe a los
#: clientes que ya filtran por ellos.
ORDER_QUEUED = "order.queued"
ORDER_STARTED = "order.started"
ORDER_COMPLETED = "order.completed"
ORDER_FAILED = "order.failed"
ORDER_INCONCLUSIVE = "order.inconclusive"
EVENTS: tuple[str, ...] = (
    ORDER_QUEUED,
    ORDER_STARTED,
    ORDER_COMPLETED,
    ORDER_FAILED,
    ORDER_INCONCLUSIVE,
)

#: Estados de una entrega. ``omitida_deshabilitado`` no es un fallo del cliente:
#: es el invariante de dry-run actuando.
DELIVERY_PENDING = "pendiente"
DELIVERY_DELIVERED = "entregada"
DELIVERY_FAILED = "fallida"
DELIVERY_SKIPPED = "omitida_deshabilitado"
DELIVERY_BLOCKED = "bloqueada_ssrf"

#: Cabeceras que el receptor debe comprobar.
SIGNATURE_HEADER = "X-LIKES999-Signature"
TIMESTAMP_HEADER = "X-LIKES999-Timestamp"
EVENT_ID_HEADER = "X-LIKES999-Event-Id"

#: Ventana anti-replay por defecto, en segundos.
DEFAULT_REPLAY_WINDOW_SECONDS = 300


def _jitter() -> float:
    """Fraccion pseudoaleatoria [0,1) de un PRNG criptografico."""
    return secrets.randbelow(1_000_000) / 1_000_000


class WebhookError(Exception):
    """Error de uso del subsistema de webhooks (nunca de una entrega normal)."""


# --------------------------------------------------------------------------- #
# SSRF
# --------------------------------------------------------------------------- #

#: Hosts que se rechazan por nombre, sin depender del DNS.
_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "metadata",
        "metadata.google.internal",
        "instance-data",
    }
)

#: Resolutor inyectable: recibe un host y devuelve sus direcciones IP.
Resolver = Callable[[str], list[str]]


def _default_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return sorted({info[4][0] for info in infos})


def _is_forbidden_ip(raw: str) -> bool:
    """True si ``raw`` es una direccion que un webhook jamas deberia alcanzar."""
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return True
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return True
    # El endpoint de metadatos de la nube no siempre cae en link-local segun la
    # version de Python; se comprueba aparte por si acaso.
    return str(ip) == "169.254.169.254"


def validate_webhook_url(url: str, *, resolver: Resolver | None = None) -> tuple[bool, str]:
    """Valida una URL de webhook contra SSRF. Devuelve ``(permitida, motivo)``.

    Rechaza: esquema distinto de http/https, credenciales embebidas, host vacio,
    host que resuelve a IP prohibida y hosts de metadatos. El resolutor es
    inyectable para poder probar sin DNS.
    """
    raw = (url or "").strip()
    if not raw:
        return False, "url vacia"
    if len(raw) > 2048:
        return False, "url demasiado larga"
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https"):
        return False, f"esquema no permitido: {parts.scheme or '(ninguno)'}"
    if parts.username or parts.password:
        return False, "la url no debe llevar credenciales embebidas"
    host = parts.hostname or ""
    if not host:
        return False, "la url no tiene host"
    if host.lower() in _BLOCKED_HOSTNAMES:
        return False, f"host bloqueado: {host}"
    if parts.port is not None and not (1 <= parts.port <= 65535):
        return False, "puerto fuera de rango"

    # IP literal: se comprueba directamente, sin DNS.
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return (False, "ip prohibida") if _is_forbidden_ip(host) else (True, "")

    resolve = resolver or _default_resolver
    try:
        addresses = resolve(host)
    except Exception:  # noqa: BLE001 - un DNS roto se trata como no permitido
        return False, "no se pudo resolver el host"
    if not addresses:
        return False, "el host no resolvio a ninguna direccion"
    for address in addresses:
        if _is_forbidden_ip(address):
            return False, f"el host resuelve a una direccion prohibida: {address}"
    return True, ""


# --------------------------------------------------------------------------- #
# Firmas
# --------------------------------------------------------------------------- #


def _canonical(timestamp: int, body: bytes) -> bytes:
    return str(timestamp).encode("ascii") + b"." + body


def sign_payload(secret: str, timestamp: int, body: bytes) -> str:
    """Firma ``timestamp.body`` con HMAC-SHA256 y devuelve ``sha256=<hex>``."""
    if not secret:
        raise WebhookError("no se puede firmar sin secreto")
    mac = hmac.new(secret.encode("utf-8"), _canonical(timestamp, body), hashlib.sha256)
    return f"sha256={mac.hexdigest()}"


def verify_signature(
    secret: str,
    timestamp: int,
    body: bytes,
    signature: str,
    *,
    now: int | None = None,
    window_seconds: int = DEFAULT_REPLAY_WINDOW_SECONDS,
) -> tuple[bool, str]:
    """Comprueba una firma entrante con ventana anti-replay. Compara en tiempo constante."""
    current = int(now if now is not None else dt.datetime.now(dt.timezone.utc).timestamp())
    if abs(current - int(timestamp)) > max(1, int(window_seconds)):
        return False, "timestamp fuera de la ventana anti-replay"
    expected = sign_payload(secret, int(timestamp), body)
    if not hmac.compare_digest(expected, (signature or "").strip()):
        return False, "firma invalida"
    return True, ""


# --------------------------------------------------------------------------- #
# Modelos
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class WebhookSubscription:
    id: str
    client_id: str
    url: str
    secret: str
    events: tuple[str, ...]
    active: bool
    created_at: str

    def subscribes_to(self, event: str) -> bool:
        return self.active and (not self.events or event in self.events)

    def to_dict(self) -> dict:
        # El secreto no aparece: la representacion publica no tiene ese campo.
        return {
            "id": self.id,
            "client_id": self.client_id,
            "url": self.url,
            "events": list(self.events),
            "active": self.active,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class WebhookDelivery:
    id: str
    subscription_id: str
    event: str
    event_id: str
    status: str
    attempts: int
    response_code: int | None
    error: str
    created_at: str
    delivered_at: str | None = None
    payload: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "subscription_id": self.subscription_id,
            "event": self.event,
            "event_id": self.event_id,
            "status": self.status,
            "attempts": self.attempts,
            "response_code": self.response_code,
            "error": self.error,
            "created_at": self.created_at,
            "delivered_at": self.delivered_at,
            "payload": self.payload,
        }


# --------------------------------------------------------------------------- #
# Payload
# --------------------------------------------------------------------------- #


def build_payload(
    event: str,
    *,
    order_id: str,
    status: str,
    confirmed: bool,
    occurred_at: dt.datetime | None = None,
) -> dict:
    """Construye el payload de un evento. ``confirmed`` es explicito, no inferido."""
    if event not in EVENTS:
        raise WebhookError(f"evento desconocido: {event}")
    moment = occurred_at or dt.datetime.now(dt.timezone.utc)
    return {
        "event": event,
        "order_id": order_id,
        "status": status,
        "confirmed": bool(confirmed),
        "completed_at": moment.astimezone(dt.timezone.utc).isoformat(),
    }


# --------------------------------------------------------------------------- #
# Transporte
# --------------------------------------------------------------------------- #


class Transport(Protocol):
    """Un transporte hace un POST y devuelve el codigo HTTP (o lanza)."""

    def __call__(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> int:
        ...


def httpx_transport(url: str, body: bytes, headers: dict[str, str], timeout: float) -> int:
    """Transporte real. Solo se usa con los webhooks habilitados explicitamente."""
    import httpx

    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        response = client.post(url, content=body, headers=headers)
        return response.status_code


class RecordingTransport:
    """Transporte de prueba: no abre red y registra lo que se le pidio enviar."""

    def __init__(self, status: int = 200, fail_times: int = 0) -> None:
        self.status = status
        self.fail_times = fail_times
        self.calls: list[tuple[str, bytes, dict]] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> int:
        self.calls.append((url, body, dict(headers)))
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ConnectionError("fallo simulado del transporte")
        return self.status


# --------------------------------------------------------------------------- #
# Almacen
# --------------------------------------------------------------------------- #

_SCHEMA = """
CREATE TABLE IF NOT EXISTS webhook_subscriptions (
    id          TEXT PRIMARY KEY,
    client_id   TEXT NOT NULL,
    url         TEXT NOT NULL,
    secret      TEXT NOT NULL,
    events      TEXT NOT NULL,
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_wh_sub_client ON webhook_subscriptions(client_id);

CREATE TABLE IF NOT EXISTS webhook_deliveries (
    id               TEXT PRIMARY KEY,
    subscription_id  TEXT NOT NULL,
    event            TEXT NOT NULL,
    event_id         TEXT NOT NULL,
    status           TEXT NOT NULL,
    attempts         INTEGER NOT NULL,
    response_code    INTEGER,
    error            TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL,
    delivered_at     TEXT,
    payload          TEXT NOT NULL DEFAULT '{}',
    UNIQUE (subscription_id, event_id)
);
CREATE INDEX IF NOT EXISTS ix_wh_del_sub ON webhook_deliveries(subscription_id);
"""


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


class WebhookStore:
    """Suscripciones y entregas en un archivo SQLite (WAL)."""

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

    # -- suscripciones ---------------------------------------------------- #

    def create_subscription(
        self,
        *,
        client_id: str,
        url: str,
        secret: str,
        events: Iterable[str] = (),
        resolver: Resolver | None = None,
    ) -> WebhookSubscription:
        ok, reason = validate_webhook_url(url, resolver=resolver)
        if not ok:
            raise WebhookError(f"url de webhook rechazada: {reason}")
        chosen = tuple(e for e in events if e in EVENTS)
        unknown = [e for e in events if e not in EVENTS]
        if unknown:
            raise WebhookError(f"eventos desconocidos: {', '.join(sorted(unknown))}")
        sid = uuid.uuid4().hex
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO webhook_subscriptions
                   (id, client_id, url, secret, events, active, created_at)
                   VALUES (?, ?, ?, ?, ?, 1, ?)""",
                (sid, client_id, url, secret, json.dumps(list(chosen)), _now_iso()),
            )
        return WebhookSubscription(sid, client_id, url, secret, chosen, True, _now_iso())

    def list_subscriptions(self, client_id: str | None = None) -> list[WebhookSubscription]:
        with self._connect() as conn:
            if client_id:
                rows = conn.execute(
                    "SELECT * FROM webhook_subscriptions WHERE client_id = ? ORDER BY created_at",
                    (client_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM webhook_subscriptions ORDER BY created_at"
                ).fetchall()
        return [
            WebhookSubscription(
                r["id"], r["client_id"], r["url"], r["secret"],
                tuple(json.loads(r["events"])), bool(r["active"]), r["created_at"],
            )
            for r in rows
        ]

    def deactivate(self, subscription_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE webhook_subscriptions SET active = 0 WHERE id = ?",
                (subscription_id,),
            )
            return cur.rowcount > 0

    # -- entregas --------------------------------------------------------- #

    def already_delivered(self, subscription_id: str, event_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM webhook_deliveries WHERE subscription_id = ? AND event_id = ?",
                (subscription_id, event_id),
            ).fetchone()
        return row is not None

    def record_delivery(self, delivery: WebhookDelivery) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO webhook_deliveries
                   (id, subscription_id, event, event_id, status, attempts,
                    response_code, error, created_at, delivered_at, payload)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    delivery.id, delivery.subscription_id, delivery.event,
                    delivery.event_id, delivery.status, delivery.attempts,
                    delivery.response_code, delivery.error, delivery.created_at,
                    delivery.delivered_at, json.dumps(delivery.payload),
                ),
            )

    def list_deliveries(self, subscription_id: str | None = None) -> list[WebhookDelivery]:
        with self._connect() as conn:
            if subscription_id:
                rows = conn.execute(
                    "SELECT * FROM webhook_deliveries WHERE subscription_id = ? ORDER BY created_at",
                    (subscription_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM webhook_deliveries ORDER BY created_at"
                ).fetchall()
        return [
            WebhookDelivery(
                r["id"], r["subscription_id"], r["event"], r["event_id"], r["status"],
                r["attempts"], r["response_code"], r["error"], r["created_at"],
                r["delivered_at"], json.loads(r["payload"]),
            )
            for r in rows
        ]


# --------------------------------------------------------------------------- #
# Despachador
# --------------------------------------------------------------------------- #


@dataclass
class DispatchOutcome:
    event_id: str
    delivered: int = 0
    failed: int = 0
    skipped: int = 0
    blocked: int = 0
    deliveries: list[WebhookDelivery] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "delivered": self.delivered,
            "failed": self.failed,
            "skipped": self.skipped,
            "blocked": self.blocked,
            "deliveries": [d.to_dict() for d in self.deliveries],
        }


class WebhookDispatcher:
    """Entrega eventos a las suscripciones activas de un cliente.

    Con ``enabled=False`` (por defecto) **no se abre ninguna conexion**: cada
    entrega se registra como omitida. Es el invariante de dry-run aplicado al
    egreso, igual que el dispatch de likes.
    """

    def __init__(
        self,
        store: WebhookStore,
        *,
        enabled: bool = False,
        transport: Transport | None = None,
        timeout: float = 5.0,
        max_attempts: int = 3,
        base_backoff: float = 0.5,
        resolver: Resolver | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        self.store = store
        self.enabled = enabled
        self.transport = transport or httpx_transport
        self.timeout = timeout
        self.max_attempts = max(1, int(max_attempts))
        self.base_backoff = max(0.0, float(base_backoff))
        self.resolver = resolver
        # Un ``sleeper`` inyectable evita que las pruebas esperen de verdad.
        self._sleep = sleeper or (lambda _s: None)

    def _backoff(self, attempt: int) -> float:
        # Exponencial con jitter, acotado: recuperacion tecnica, nunca evasion.
        ceiling = self.base_backoff * (2 ** (attempt - 1))
        return min(30.0, ceiling) * (0.5 + _jitter() / 2)

    def deliver(
        self,
        event: str,
        payload: dict,
        *,
        client_id: str | None = None,
        event_id: str | None = None,
    ) -> DispatchOutcome:
        if event not in EVENTS:
            raise WebhookError(f"evento desconocido: {event}")
        eid = event_id or uuid.uuid4().hex
        outcome = DispatchOutcome(event_id=eid)

        for sub in self.store.list_subscriptions(client_id):
            if not sub.subscribes_to(event):
                continue
            # Idempotencia: un mismo evento no se re-entrega a la misma suscripcion.
            if self.store.already_delivered(sub.id, eid):
                continue

            ok, reason = validate_webhook_url(sub.url, resolver=self.resolver)
            if not ok:
                delivery = self._record(sub, event, eid, DELIVERY_BLOCKED, 0, None, reason, payload)
                outcome.blocked += 1
                outcome.deliveries.append(delivery)
                continue

            if not self.enabled:
                delivery = self._record(
                    sub, event, eid, DELIVERY_SKIPPED, 0, None,
                    "webhooks deshabilitados: no se abre red", payload,
                )
                outcome.skipped += 1
                outcome.deliveries.append(delivery)
                continue

            delivery = self._attempt_delivery(sub, event, eid, payload)
            outcome.deliveries.append(delivery)
            if delivery.status == DELIVERY_DELIVERED:
                outcome.delivered += 1
            else:
                outcome.failed += 1

        return outcome

    def _attempt_delivery(
        self, sub: WebhookSubscription, event: str, eid: str, payload: dict
    ) -> WebhookDelivery:
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        last_error = ""
        last_code: int | None = None
        attempts_made = 0
        for attempt in range(1, self.max_attempts + 1):
            attempts_made = attempt
            timestamp = int(dt.datetime.now(dt.timezone.utc).timestamp())
            headers = {
                "Content-Type": "application/json",
                SIGNATURE_HEADER: sign_payload(sub.secret, timestamp, body),
                TIMESTAMP_HEADER: str(timestamp),
                EVENT_ID_HEADER: eid,
            }
            try:
                last_code = self.transport(sub.url, body, headers, self.timeout)
            except Exception as exc:  # noqa: BLE001 - cualquier fallo de red se reintenta
                last_error = f"{type(exc).__name__}: {exc}"
                last_code = None
            else:
                if 200 <= last_code < 300:
                    return self._record(sub, event, eid, DELIVERY_DELIVERED, attempt, last_code, "", payload)
                last_error = f"HTTP {last_code}"
                if last_code < 500 and last_code != 429:
                    # 4xx (salvo 429) no se reintenta: reintentar no lo arregla.
                    break
            if attempt < self.max_attempts:
                self._sleep(self._backoff(attempt))
        return self._record(sub, event, eid, DELIVERY_FAILED, attempts_made, last_code, last_error, payload)

    def _record(
        self,
        sub: WebhookSubscription,
        event: str,
        eid: str,
        status: str,
        attempts: int,
        code: int | None,
        error: str,
        payload: dict,
    ) -> WebhookDelivery:
        delivery = WebhookDelivery(
            id=uuid.uuid4().hex,
            subscription_id=sub.id,
            event=event,
            event_id=eid,
            status=status,
            attempts=attempts,
            response_code=code,
            error=error,
            created_at=_now_iso(),
            delivered_at=_now_iso() if status == DELIVERY_DELIVERED else None,
            payload=payload,
        )
        self.store.record_delivery(delivery)
        return delivery
