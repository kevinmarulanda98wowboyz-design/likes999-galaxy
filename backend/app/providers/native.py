"""The native LIKES 999 provider: lifecycle, queue, idempotency and a seam.

This module separates two things the earlier adapters conflated:

* the **provider** (:class:`Likes999NativeProvider`) owns the *lifecycle* of an
  operation: validation, a unique operation id, provider-level idempotency, a
  bounded queue with a concurrency cap, the five operation states
  (``pendiente``/``aceptado``/``rechazado``/``incierto``/``confirmado``), and
  an audit trail that never stores a secret;
* the **transport** (:class:`DispatchTransport`) is the *only* place that
  touches the outside world. It is an explicit, documented seam. Swapping the
  egress mechanism never touches the lifecycle, and the lifecycle never
  invents an endpoint.

Hard rules this module encodes
------------------------------
* **No invented endpoints.** The shipped transports carry no default URL, no
  guessed route and no hard-coded host. :class:`NullTransport` performs no
  egress at all and refuses; :class:`HttpJsonTransport` stays inert until every
  one of base URL, key, read path and dispatch path is supplied.
* **No player passwords.** ``requires_player_password`` is ``False``; the
  registry refuses any adapter that flips it.
* **Fail closed.** With no configured transport the provider refuses every
  non-dry-run dispatch (``salida_no_configurada``). It never reports a like as
  sent when only a local operation was created.
* **Never auto-retry an uncertain operation.** A timeout, a dropped connection
  or a 5xx is recorded as ``incierto`` and a repeat of the same operation id
  returns the *recorded* outcome without re-sending.
* **Confirmation needs an independent read.** The provider declares
  ``INDEPENDENT_VERIFICATION`` only when its transport can read the counter
  through a source independent of the dispatch path.
"""

from __future__ import annotations

import abc
import datetime as dt
import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from ..domain import ProviderOutcome
from ..validation import (
    ValidationError,
    normalize_amount,
    normalize_region,
    normalize_uid,
    redact,
)
from .base import (
    CounterReading,
    DispatchResult,
    LikeProvider,
    ProviderError,
    StatusQueryResult,
)
from .capabilities import Capability, ProviderCapabilities
from .gateway import ErrorClass, classify_error
from .template import classify_error_body


# --------------------------------------------------------------------------- #
# Operation states
# --------------------------------------------------------------------------- #
class NativeOperationState(str, Enum):
    """The five states a native operation moves through.

    ``PENDIENTE`` is set the moment the operation is admitted; ``CONFIRMADO``
    can only be reached through :meth:`Likes999NativeProvider.reconcile`, which
    requires an *independent* counter reading. The provider never sets
    ``CONFIRMADO`` on its own word.
    """

    PENDIENTE = "pendiente"
    ACEPTADO = "aceptado"
    RECHAZADO = "rechazado"
    INCIERTO = "incierto"
    CONFIRMADO = "confirmado"


# --------------------------------------------------------------------------- #
# Output interface (the seam)
# --------------------------------------------------------------------------- #
class TransportError(Exception):
    """A transport-level failure, already classified for the provider.

    ``http_status`` and ``raw`` are optional context; ``code`` is what the
    gateway classifies (``timeout``, ``proveedor_error``, ``no_autorizado``...).
    ``raw`` is stored redacted, never verbatim.
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        http_status: int | None = None,
        raw: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.raw = raw or {}


@dataclass(frozen=True)
class TransportAccepted:
    """A transport reporting that the provider *accepted* the operation.

    Acceptance is not a measurement: ``reported_likes`` is the transport's own
    claim and can never, by itself, move an operation to ``CONFIRMADO``.
    """

    request_id: str = ""
    reported_likes: int | None = None
    http_status: int | None = None
    raw: dict = field(default_factory=dict)


class DispatchTransport(abc.ABC):
    """Explicit, documented output interface.

    Implementations are the *only* component allowed to perform egress. A
    transport must:

    * raise :class:`TransportError` (never a bare exception) on any failure,
      including an error body served with HTTP 200;
    * return :class:`TransportAccepted` only when the provider really accepted
      the operation;
    * never invent an endpoint or a credential.

    ``independent_reads`` states whether :meth:`read_counter` reads the counter
    through a source independent of the dispatch path. Only then may the
    provider claim ``INDEPENDENT_VERIFICATION``.

    ``honours_operation_id`` states whether the service deduplicates on the
    ``x-operation-id`` value. It is informational: the provider and the
    pipeline deduplicate regardless, but a service that honours it removes the
    last window for a double send.
    """

    name: str = "abstract"
    configured: bool = False
    independent_reads: bool = False
    honours_operation_id: bool = False
    regions: tuple[str, ...] = ()

    def read_counter(self, uid: str, region: str) -> int | None:
        """Return the current like counter, or ``None`` when unreadable."""
        raise NotImplementedError

    @abc.abstractmethod
    def dispatch(
        self, uid: str, region: str, amount: int, *, operation_id: str
    ) -> TransportAccepted:
        """Request ``amount`` likes. Raises :class:`TransportError` on failure."""


class NullTransport(DispatchTransport):
    """The default transport: performs no egress and refuses everything.

    It exists so the provider can be constructed and exercised (dry-run, queue,
    idempotency) without any real output mechanism, and so that "no transport
    configured" is an explicit, testable state rather than an implicit one.
    """

    name = "null"
    configured = False
    independent_reads = False
    regions: tuple[str, ...] = ()

    def read_counter(self, uid: str, region: str) -> int | None:
        return None

    def dispatch(
        self, uid: str, region: str, amount: int, *, operation_id: str
    ) -> TransportAccepted:
        raise TransportError(
            "salida_no_configurada",
            "No hay un mecanismo de salida configurado: la operacion no puede "
            "enviarse a ningun servicio.",
        )


class HttpJsonTransport(DispatchTransport):
    """A generic JSON-over-HTTP transport, inert until fully configured.

    Contract (documented, no defaults invented):

    * ``GET {base_url}{read_path}?uid=&region=`` returns a JSON object with an
      integer ``likes`` field;
    * ``POST {base_url}{dispatch_path}`` with a JSON body
      ``{"uid": ..., "region": ..., "amount": ...}`` and header
      ``x-api-key: <key>``;
    * a 2xx whose body is an error envelope (``{"success": false, ...}``) is a
      *rejection*, not an acceptance (reuses :func:`classify_error_body`);
    * 429 -> ``cuota_excedida``; 401/403 -> ``no_autorizado``; other 4xx ->
      ``uid_invalido``/``proveedor_error``; 5xx -> ``proveedor_error``;
      transport exceptions -> ``timeout``/``conexion_interrumpida``.

    This is the concrete integration point: point it at a real, authorized
    service by supplying the four values. It ships with none.

    Independence is *declared by the operator, never assumed*. Reading the
    counter through the same service that dispatches likes is a self-report,
    not verification (this is exactly the shape of the audited public code,
    where one host serves both ``GetPlayerPersonalShow`` and ``LikeProfile``).
    So ``independent_reads`` defaults to ``False`` and is only honoured when the
    operator asserts it *and* the read path is not the dispatch path.
    """

    name = "http-json"

    def __init__(
        self,
        *,
        base_url: str = "",
        api_key: str = "",
        read_path: str = "",
        dispatch_path: str = "",
        regions: tuple[str, ...] = (),
        timeout: float = 15.0,
        client: Any = None,
        honours_operation_id: bool = False,
        independent_reads: bool = False,
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        #: Never logged, never returned; the pipeline redacts anyway.
        self._api_key = api_key or ""
        self.read_path = read_path
        self.dispatch_path = dispatch_path
        self.regions = tuple(regions)
        self._timeout = timeout
        self._client = client
        self.honours_operation_id = honours_operation_id
        #: Whether the *counter read* is independent of the dispatch path.
        #: Requested by the operator; still refused below when the two paths
        #: resolve to the same endpoint, because then it would be a self-report.
        self._independent_reads_requested = bool(independent_reads)

    @property
    def independent_reads(self) -> bool:
        """True only when independence was asserted *and* is structurally real.

        Same read and dispatch path means the same service both changes and
        reports the counter, so its reading cannot verify its own write. In that
        case independence is refused regardless of what was requested.
        """
        if not self._independent_reads_requested:
            return False
        return self._read_and_dispatch_are_distinct()

    def _read_and_dispatch_are_distinct(self) -> bool:
        read = (self.read_path or "").strip()
        dispatch = (self.dispatch_path or "").strip()
        if not read or not dispatch:
            return False
        return read != dispatch

    @property
    def configured(self) -> bool:
        return bool(
            self.base_url
            and self._api_key
            and self.read_path
            and self.dispatch_path
        )

    def _headers(self, operation_id: str = "") -> dict:
        headers = {
            "x-api-key": self._api_key,
            "User-Agent": "LIKES999-native/0.1 (+https://example.invalid/likes999)",
        }
        # Sent so a service *can* deduplicate across restarts. A service that
        # ignores it is still usable (the provider deduplicates in-process and
        # the pipeline deduplicates persistently); a service that honours it
        # closes the last window for a double send. See the conformance spec.
        if operation_id:
            headers["x-operation-id"] = operation_id
        return headers

    def read_counter(self, uid: str, region: str) -> int | None:
        if not self.configured:
            return None
        try:
            response = self._client_or_http().get(
                f"{self.base_url}{self.read_path}",
                headers=self._headers(),
                params={"uid": uid, "region": region},
                timeout=self._timeout,
            )
        except Exception as exc:  # noqa: BLE001 - mapped, never leaked
            raise TransportError(
                _classify_transport_exception(exc),
                "El transporte fallo durante la lectura del contador.",
            ) from exc
        payload = _json_or_error(response)
        likes = payload.get("likes")
        if not isinstance(likes, int):
            raise TransportError(
                "contador_ilegible",
                "El servicio no devolvio un contador entero utilizable.",
            )
        return likes

    def dispatch(
        self, uid: str, region: str, amount: int, *, operation_id: str
    ) -> TransportAccepted:
        try:
            response = self._client_or_http().post(
                f"{self.base_url}{self.dispatch_path}",
                headers=self._headers(operation_id),
                json={"uid": uid, "region": region, "amount": amount},
                timeout=self._timeout,
            )
        except Exception as exc:  # noqa: BLE001 - mapped, never leaked
            raise TransportError(
                _classify_transport_exception(exc),
                "El transporte fallo durante el envio; el resultado es incierto.",
            ) from exc

        status = getattr(response, "status_code", 0)
        payload = _json_or_error(response, tolerate_errors=True)

        if status in (401, 403):
            raise TransportError(
                "no_autorizado",
                "El servicio rechazo la credencial.",
                http_status=status,
            )
        if status == 429:
            raise TransportError(
                "cuota_excedida",
                "El servicio aplico un limite de uso.",
                http_status=status,
            )
        if status >= 400:
            raise TransportError(
                "proveedor_error",
                f"El servicio respondio HTTP {status}.",
                http_status=status,
            )

        envelope = classify_error_body(payload)
        if envelope is not None:
            code, message = envelope
            raise TransportError(code, message, http_status=status, raw=payload)

        request_id = str(
            payload.get("request_id")
            or payload.get("id")
            or payload.get("requestId")
            or operation_id
        )
        reported = payload.get("likes_enviados")
        if reported is None:
            reported = payload.get("likes_sent")
        if not isinstance(reported, int):
            reported = None
        return TransportAccepted(
            request_id=request_id,
            reported_likes=reported,
            http_status=status,
            raw=payload,
        )

    def _client_or_http(self):
        if self._client is not None:
            return self._client
        import httpx

        return httpx.Client(timeout=self._timeout)


def _json_or_error(response, *, tolerate_errors: bool = False) -> dict:
    try:
        return response.json()
    except Exception as exc:  # noqa: BLE001
        if tolerate_errors:
            return {}
        raise TransportError(
            "respuesta_no_interpretable",
            "El servicio devolvio una respuesta no interpretable.",
        ) from exc


def _classify_transport_exception(exc: BaseException) -> str:
    """Map a transport exception to a gateway error code, by class name.

    Matching by name keeps this working without importing ``httpx`` and
    without pinning a version. Anything unrecognised becomes
    ``conexion_interrumpida`` -- also uncertain -- never a clean no-op.
    """
    mapping = {
        "TimeoutException": "timeout",
        "ConnectTimeout": "timeout",
        "ReadTimeout": "timeout",
        "ConnectError": "conexion_interrumpida",
        "RemoteProtocolError": "conexion_interrumpida",
        "ReadError": "conexion_interrumpida",
        "NetworkError": "conexion_interrumpida",
    }
    for cls in type(exc).__mro__:
        code = mapping.get(cls.__name__)
        if code is not None:
            return code
    return "conexion_interrumpida"


# --------------------------------------------------------------------------- #
# The provider
# --------------------------------------------------------------------------- #
@dataclass
class _Operation:
    """One operation's recorded state, kept in memory for the audit trail."""

    operation_id: str
    uid: str
    region: str
    amount: int
    state: NativeOperationState = NativeOperationState.PENDIENTE
    request_id: str = ""
    reported_likes: int | None = None
    http_status: int | None = None
    error_code: str = ""
    likes_before: int | None = None
    likes_after: int | None = None
    created_at: str = ""
    updated_at: str = ""


class Likes999NativeProvider(LikeProvider):
    """Our own provider: lifecycle + queue + idempotency over a transport seam.

    It is intentionally **not** registered in the default registry. It is built
    explicitly -- by configuration when ``LIKES999_PROVIDER=native`` and a
    transport is configured, or by a test. With no configured transport it
    refuses every real dispatch, so it can never pretend to have sent likes.
    """

    key = "native"
    display_name = "Likes999 Native Provider"
    version = "0.1.0"

    supports_reading = True
    supports_dispatch = True
    requires_player_password = False

    def __init__(
        self,
        transport: DispatchTransport | None = None,
        *,
        max_concurrency: int = 2,
        max_queue: int = 8,
        authorized: bool = False,
        authorization_reference: str = "",
        regions: tuple[str, ...] = (),
    ) -> None:
        self._transport = transport
        self.max_concurrency = max(1, int(max_concurrency))
        self.max_queue = max(0, int(max_queue))
        self.authorized = bool(authorized)
        self.authorization_reference = authorization_reference
        self.regions = tuple(regions) or tuple(getattr(transport, "regions", ()) or ())

        # Queue bookkeeping. ``_pending`` counts admitted-but-unfinished
        # operations (the queue depth); ``_slots`` caps how many run at once.
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(self.max_concurrency)
        self._pending = 0
        self._in_flight = 0
        self._peak_in_flight = 0

        #: Provider-level idempotency ledger, keyed by operation id.
        self._operations: dict[str, _Operation] = {}

    # ------------------------------------------------------------------ #
    # Capability / configuration introspection
    # ------------------------------------------------------------------ #
    @property
    def transport(self) -> DispatchTransport | None:
        return self._transport

    @property
    def configured(self) -> bool:
        return bool(self._transport is not None and self._transport.configured)

    @property
    def performs_real_side_effects(self) -> bool:  # type: ignore[override]
        # A real side effect is only possible with a configured transport.
        return self.configured

    def declared_capabilities(self) -> ProviderCapabilities:
        caps = {
            Capability.READ_COUNTER,
            Capability.DISPATCH,
            Capability.UID_VALIDATION,
            Capability.IDEMPOTENCY,
            Capability.STATUS_QUERY,
        }
        if self._transport is not None and self._transport.independent_reads:
            caps.add(Capability.INDEPENDENT_VERIFICATION)
        return ProviderCapabilities(capabilities=frozenset(caps), regions=self.regions)

    # ------------------------------------------------------------------ #
    # Queue introspection (for metrics / tests)
    # ------------------------------------------------------------------ #
    @property
    def queue_depth(self) -> int:
        with self._lock:
            return self._pending

    @property
    def peak_in_flight(self) -> int:
        with self._lock:
            return self._peak_in_flight

    def reset_queue_counters(self) -> None:
        with self._lock:
            self._in_flight = 0
            self._peak_in_flight = 0

    # ------------------------------------------------------------------ #
    # Reading
    # ------------------------------------------------------------------ #
    def read_counter(self, uid: str, region: str) -> CounterReading:
        if self._transport is None or not self._transport.configured:
            raise ProviderError(
                "lectura_no_disponible",
                "No hay un mecanismo de lectura configurado.",
            )
        try:
            likes = self._transport.read_counter(uid, region)
        except TransportError as exc:
            raise ProviderError(exc.code, exc.message) from exc
        if likes is None:
            raise ProviderError(
                "lectura_no_disponible",
                "El mecanismo de salida no pudo leer el contador.",
            )
        return CounterReading(
            uid=uid,
            region=region,
            likes=likes,
            source=f"{self.key}:{self.version}",
            raw={"native": True, "likes": likes},
        )

    # ------------------------------------------------------------------ #
    # Dispatch
    # ------------------------------------------------------------------ #
    def request_likes(
        self,
        uid: str,
        region: str,
        amount: int,
        *,
        dry_run: bool,
        operation_id: str = "",
    ) -> DispatchResult:
        # Dry-run never touches the transport and never queues.
        if dry_run:
            return DispatchResult(
                outcome=ProviderOutcome.SIMULADO,
                latency_ms=0,
                raw_response={
                    "native": True,
                    "dry_run": True,
                    "uid": uid,
                    "region": region,
                    "requested_amount": amount,
                },
                requested_amount=amount,
            )

        # Provider-level validation. The pipeline validates too; doing it here
        # means the provider is correct in isolation, not only behind the API.
        try:
            uid = normalize_uid(uid)
            region = normalize_region(region)
            amount = normalize_amount(amount)
        except ValidationError as exc:
            raise ProviderError(exc.code, exc.message) from exc

        # Fail closed: no configured transport, nothing can be sent.
        if not self.configured:
            raise ProviderError(
                "salida_no_configurada",
                "No hay un mecanismo de salida configurado; la operacion no se "
                "envio a ningun servicio.",
            )

        # Region must be *declared*; silence is never consent.
        declared = tuple(str(r).strip().upper() for r in self.regions)
        if declared and region not in declared:
            raise ProviderError(
                "region_no_soportada",
                f"El proveedor nativo no declara la region '{region}'. "
                f"Declara: {', '.join(declared)}.",
            )

        op_id = (operation_id or "").strip() or uuid.uuid4().hex
        # Provider-level idempotency: a repeated operation id returns the
        # recorded outcome without re-sending. This is what stops an uncertain
        # operation from being duplicated by a retry.
        prior = self._operations.get(op_id)
        if prior is not None:
            return self._result_from_operation(prior, replay=True)

        # Admission into the queue, under the lock so the depth is exact.
        with self._lock:
            if self._pending >= self.max_concurrency + self.max_queue:
                raise ProviderError(
                    "cola_llena",
                    "La cola de operaciones esta llena; intente mas tarde.",
                )
            self._pending += 1

        operation = _Operation(
            operation_id=op_id,
            uid=uid,
            region=region,
            amount=amount,
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self._operations[op_id] = operation

        try:
            self._slots.acquire()
            try:
                with self._lock:
                    self._in_flight += 1
                    self._peak_in_flight = max(self._peak_in_flight, self._in_flight)
                try:
                    accepted = self._transport.dispatch(
                        uid, region, amount, operation_id=op_id
                    )
                finally:
                    with self._lock:
                        self._in_flight -= 1
            finally:
                self._slots.release()
        except TransportError as exc:
            # A transport failure is classified, never leaked. A timeout, a
            # dropped connection or a 5xx is *uncertain* (the operation may have
            # been applied); a rejection is a confirmed failure. Either way the
            # operation id is now recorded, so a repeat will not re-send.
            http_status = exc.http_status
            if classify_error(exc.code, http_status) is ErrorClass.INCIERTO:
                operation.state = NativeOperationState.INCIERTO
                outcome = ProviderOutcome.ERROR
            else:
                operation.state = NativeOperationState.RECHAZADO
                outcome = ProviderOutcome.RECHAZADO
            operation.error_code = exc.code
            operation.http_status = http_status
            operation.updated_at = _utcnow()
            return DispatchResult(
                outcome=outcome,
                http_status=http_status,
                error_code=exc.code,
                error_message=exc.message,
                raw_response={"native": True, "operation_id": op_id, "error": exc.code},
                requested_amount=amount,
            )
        finally:
            with self._lock:
                self._pending -= 1

        # The transport accepted: record it. Still not a measurement.
        operation.state = NativeOperationState.ACEPTADO
        operation.request_id = accepted.request_id
        operation.reported_likes = accepted.reported_likes
        operation.http_status = accepted.http_status
        operation.updated_at = _utcnow()
        return DispatchResult(
            outcome=ProviderOutcome.ACEPTADO,
            http_status=accepted.http_status,
            latency_ms=None,
            raw_response={
                "native": True,
                "operation_id": op_id,
                "accepted": True,
                **redact(accepted.raw),
            },
            requested_amount=amount,
            provider_request_id=accepted.request_id,
            reported_likes=accepted.reported_likes,
        )

    # ------------------------------------------------------------------ #
    # Status query (read-only)
    # ------------------------------------------------------------------ #
    def query_status(self, request_id: str) -> StatusQueryResult:
        op = self._operations.get(request_id)
        if op is None:
            return StatusQueryResult(
                request_id=request_id,
                state="desconocido",
                detail="No hay ninguna operacion registrada con ese id.",
                raw_response={"native": True, "known": False},
            )
        return StatusQueryResult(
            request_id=request_id,
            state=op.state.value,
            detail=f"Operacion en estado '{op.state.value}'.",
            reported_likes=op.reported_likes,
            http_status=op.http_status,
            raw_response={"native": True, "known": True, "operation_id": op.operation_id},
        )

    def operation_state(self, operation_id: str) -> NativeOperationState | None:
        op = self._operations.get(operation_id)
        return op.state if op else None

    def reconcile(
        self, operation_id: str, *, likes_before: int | None = None
    ) -> NativeOperationState | None:
        """Independently verify an operation against a fresh counter reading.

        Moves the operation to ``CONFIRMADO`` only when the transport declares
        ``independent_reads`` *and* the counter actually increased above
        ``likes_before``. Otherwise it stays as it was -- the provider never
        upgrades its own claim. ``likes_before`` is supplied by the caller (the
        pipeline measured it before dispatch); without it, no confirmation is
        possible and the state is unchanged.
        """
        op = self._operations.get(operation_id)
        if op is None:
            return None
        if self._transport is None or not self._transport.independent_reads:
            return op.state
        before = likes_before if likes_before is not None else op.likes_before
        if before is None:
            return op.state
        op.likes_before = before
        try:
            after = self._transport.read_counter(op.uid, op.region)
        except TransportError:
            return op.state
        if after is None:
            return op.state
        op.likes_after = after
        if after > before:
            op.state = NativeOperationState.CONFIRMADO
        op.updated_at = _utcnow()
        return op.state

    # ------------------------------------------------------------------ #
    # Result mapping
    # ------------------------------------------------------------------ #
    def _result_from_operation(self, op: _Operation, *, replay: bool) -> DispatchResult:
        """Rebuild a DispatchResult from a recorded operation (no re-send)."""
        if op.state is NativeOperationState.RECHAZADO:
            return DispatchResult(
                outcome=ProviderOutcome.RECHAZADO,
                http_status=op.http_status,
                error_code=op.error_code,
                error_message="Operacion ya rechazada; no se reenvia.",
                raw_response={"native": True, "operation_id": op.operation_id, "replay": replay},
                requested_amount=op.amount,
            )
        if op.state is NativeOperationState.INCIERTO:
            return DispatchResult(
                outcome=ProviderOutcome.ERROR,
                http_status=op.http_status,
                error_code=op.error_code or "proveedor_error",
                error_message="Operacion en estado incierto; no se reenvia automaticamente.",
                raw_response={"native": True, "operation_id": op.operation_id, "replay": replay},
                requested_amount=op.amount,
            )
        return DispatchResult(
            outcome=ProviderOutcome.ACEPTADO,
            http_status=op.http_status,
            raw_response={"native": True, "operation_id": op.operation_id, "replay": replay},
            requested_amount=op.amount,
            provider_request_id=op.request_id,
            reported_likes=op.reported_likes,
        )


def _utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
