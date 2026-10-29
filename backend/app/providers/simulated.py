"""Simulated provider.

This adapter never contacts any network service. It exists so the whole
pipeline (validation -> dedup -> dispatch -> verify -> audit) can be exercised
and tested end to end without performing a real operation on anyone's account.

Its behaviour is deterministic and configurable, which makes it useful for
testing failure paths: pass ``fail_mode`` to force timeouts, rejections or
"provider says success but nothing changed" situations.
"""

from __future__ import annotations

import hashlib
import random
import time

from ..domain import ProviderOutcome
from .base import (
    STATUS_INCONCLUSIVE,
    STATUS_INVALID_RESPONSE,
    STATUS_RATE_LIMITED,
    STATUS_SERVER_ERROR,
    STATUS_SIMULATED_SUCCESS,
    CounterReading,
    DispatchResult,
    LikeProvider,
    ProviderError,
    ResponseResult,
    StatusQueryResult,
)
from .capabilities import Capability, Package, ProviderCapabilities


def _seeded_rng(uid: str, region: str) -> random.Random:
    digest = hashlib.sha256(f"{uid}:{region}".encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


class SimulatedProvider(LikeProvider):
    key = "simulated"
    display_name = "Proveedor simulado (sin efectos reales)"
    version = "1.0.0"
    supports_reading = True
    supports_dispatch = True
    regions = ("BR", "SAC", "US", "NA")

    #: What the simulation *models*. This is a test double, so the declaration
    #: describes the fake provider's shape, not a real service's promises. The
    #: counters it exposes are in-memory and cost nothing; ``INDEPENDENT_
    #: VERIFICATION`` is declared because ``read_counter`` and ``request_likes``
    #: are separate operations here, which is exactly the shape the pipeline's
    #: before/after logic needs to be exercised. It is a simulation of
    #: independence, not real evidence.
    capabilities = ProviderCapabilities(
        capabilities=frozenset(
            {
                Capability.READ_COUNTER,
                Capability.DISPATCH,
                Capability.REGION_DETECTION,
                Capability.UID_VALIDATION,
                Capability.PACKAGE_CATALOG,
                Capability.COST_ESTIMATE,
                Capability.STATUS_QUERY,
                Capability.IDEMPOTENCY,
                Capability.INDEPENDENT_VERIFICATION,
            }
        ),
        regions=("BR", "SAC", "US", "NA"),
        packages=(
            Package(code="sim-100", likes=100, price_minor=0, currency="SIM"),
            Package(code="sim-500", likes=500, price_minor=0, currency="SIM"),
            Package(code="sim-1000", likes=1000, price_minor=0, currency="SIM"),
        ),
    )

    #: Injected failure modes for tests. One of:
    #: None, "timeout", "reject", "error", "no_change", "read_unavailable".
    FAIL_MODES = (None, "timeout", "reject", "error", "no_change", "read_unavailable")

    def __init__(
        self,
        fail_mode: str | None = None,
        base_latency_ms: int = 5,
        delta_applied: int | None = None,
    ) -> None:
        if fail_mode not in self.FAIL_MODES:
            # Silently ignoring a typo would make a test assert against the
            # happy path while believing it forced a failure.
            raise ValueError(
                f"fail_mode desconocido: {fail_mode!r}. "
                f"Validos: {[m for m in self.FAIL_MODES if m]}."
            )
        self.fail_mode = fail_mode
        self.base_latency_ms = base_latency_ms
        #: When set, a "successful" dispatch moves the counter by exactly this
        #: many likes. ``None`` means "apply the full requested amount".
        self.delta_applied = delta_applied
        self._counters: dict[tuple[str, str], int] = {}
        #: Accepted operations, keyed by the opaque request id returned to the
        #: caller. Lets ``query_status`` answer without re-dispatching.
        self._operations: dict[str, dict] = {}

    def _counter(self, uid: str, region: str) -> int:
        key = (uid, region)
        if key not in self._counters:
            # Deterministic baseline so tests are reproducible.
            self._counters[key] = _seeded_rng(uid, region).randint(50, 5000)
        return self._counters[key]

    def _sleep(self) -> None:
        if self.base_latency_ms:
            time.sleep(self.base_latency_ms / 1000.0)

    def read_counter(self, uid: str, region: str) -> CounterReading:
        if self.fail_mode == "read_unavailable":
            raise ProviderError("lectura_no_disponible", "Contador no disponible.")
        self._sleep()
        likes = self._counter(uid, region)
        return CounterReading(
            uid=uid,
            region=region,
            likes=likes,
            source=f"{self.key}:{self.version}",
            raw={"simulated": True, "likes": likes},
        )

    def request_likes(
        self,
        uid: str,
        region: str,
        amount: int,
        *,
        dry_run: bool,
        operation_id: str = "",
    ) -> DispatchResult:
        start = time.perf_counter()
        self._sleep()
        latency = int((time.perf_counter() - start) * 1000)

        if dry_run:
            return DispatchResult(
                outcome=ProviderOutcome.SIMULADO,
                http_status=None,
                latency_ms=latency,
                raw_response={
                    "simulated": True,
                    "dry_run": True,
                    "uid": uid,
                    "region": region,
                    "requested_amount": amount,
                },
                requested_amount=amount,
            )

        mode = self.fail_mode
        if mode == "timeout":
            raise ProviderError("timeout", "El proveedor no respondio a tiempo.")
        if mode == "error":
            return DispatchResult(
                outcome=ProviderOutcome.ERROR,
                http_status=502,
                latency_ms=latency,
                error_code="proveedor_error",
                error_message="Error simulado del proveedor.",
                raw_response={"simulated": True, "error": "upstream_5xx"},
                requested_amount=amount,
            )
        if mode == "reject":
            return DispatchResult(
                outcome=ProviderOutcome.RECHAZADO,
                http_status=429,
                latency_ms=latency,
                error_code="cuota_excedida",
                error_message="Cuota simulada excedida.",
                raw_response={"simulated": True, "error": "quota"},
                requested_amount=amount,
            )

        # Accepted path. Apply delta (all of it, or a configured partial amount,
        # or none when simulating "provider lies about success").
        if mode == "no_change":
            applied = 0
        elif self.delta_applied is not None:
            applied = self.delta_applied
        else:
            applied = amount

        key = (uid, region)
        self._counters[key] = self._counter(uid, region) + applied

        # A stable, opaque operation id so the audit trail and any status query
        # can refer to this same operation instead of a re-sent one.
        request_id = hashlib.sha256(
            f"sim:{uid}:{region}:{self._counter(uid, region)}".encode()
        ).hexdigest()[:16]
        self._operations[request_id] = {
            "uid": uid,
            "region": region,
            "requested_amount": amount,
            "applied_amount": applied,
        }

        return DispatchResult(
            outcome=ProviderOutcome.ACEPTADO,
            http_status=200,
            latency_ms=latency,
            raw_response={
                "simulated": True,
                "uid": uid,
                "region": region,
                "requested_amount": amount,
                "applied_amount": applied,
                "success": True,
                "request_id": request_id,
            },
            requested_amount=amount,
            provider_request_id=request_id,
            # The provider's *claim*. The pipeline still measures independently.
            reported_likes=applied,
        )

    def query_status(self, request_id: str) -> StatusQueryResult:
        """Read-only lookup of an operation this simulation already accepted."""
        self._sleep()
        op = self._operations.get(request_id)
        if op is None:
            return StatusQueryResult(
                request_id=request_id,
                state="desconocido",
                detail="La simulacion no registro ninguna operacion con ese id.",
                raw_response={"simulated": True, "known": False},
            )
        return StatusQueryResult(
            request_id=request_id,
            state="aceptado",
            detail="Operacion aceptada por la simulacion (sin efecto real).",
            reported_likes=op.get("applied_amount"),
            http_status=200,
            latency_ms=0,
            raw_response={"simulated": True, "known": True, **op},
        )

    # ------------------------------------------------------------------ #
    # M64: adaptador binario de laboratorio
    # ------------------------------------------------------------------ #
    def lab_response(
        self,
        uid: str,
        region: str,
        amount: int,
        *,
        dry_run: bool = True,
    ) -> ResponseResult:
        """Produce un :class:`ResponseResult` a partir de un mensaje binario.

        El mensaje se codifica con el **esquema de laboratorio** de
        :mod:`app.guest_protocol` (un formato de pruebas definido por nosotros,
        no el protocolo real de Garena) y se vuelve a decodificar. Si la
        decodificacion falla, el resultado es ``INVALID_RESPONSE``: no se
        interpreta un binario roto como un exito.

        Nunca contacta con el juego. Una respuesta satisfactoria es
        ``SIMULATED_SUCCESS`` con ``simulated=true`` y ``confirmed=false``.
        """
        from ..guest_protocol import LIKE_SCHEMA, decode_message, encode_message

        # --- respuesta binaria sintetica y reproducible ------------------ #
        # Se modela un mensaje de respuesta con los mismos tipos de campo que
        # el esquema de laboratorio (varint + string), no un protocolo real.
        response_schema = {
            1: ("code", 0),        # varint: codigo interno de la respuesta
            2: ("detail", 2),      # string: mensaje normalizado
        }
        mode = self.fail_mode
        if mode == "timeout":
            return ResponseResult(
                status=STATUS_INCONCLUSIVE,
                message="El proveedor simulado no respondio a tiempo.",
                simulated=True, confirmed=False, retryable=True,
                raw={"simulated": True, "mode": mode},
            )
        if mode == "error":
            internal_code, detail = 502, "error simulado del proveedor"
            status, http, retryable = STATUS_SERVER_ERROR, 502, True
        elif mode == "reject":
            internal_code, detail = 429, "cuota simulada excedida"
            status, http, retryable = STATUS_RATE_LIMITED, 429, True
        elif mode == "read_unavailable":
            internal_code, detail = 503, "lectura no disponible"
            status, http, retryable = STATUS_SERVER_ERROR, 503, True
        elif dry_run:
            internal_code, detail = 0, "simulado (dry-run)"
            status, http, retryable = STATUS_SIMULATED_SUCCESS, None, False
        else:
            internal_code, detail = 0, "aceptado por la simulacion"
            status, http, retryable = STATUS_SIMULATED_SUCCESS, 200, False

        try:
            blob = encode_message(response_schema, {"code": internal_code, "detail": detail})
            decoded = decode_message(blob, response_schema)
            raw_code = decoded.get("code", response_schema, 0)
            raw_detail = decoded.get("detail", response_schema, b"")
            provider_code = str(raw_code)
            message = (
                raw_detail.decode("utf-8", errors="replace")
                if isinstance(raw_detail, (bytes, bytearray))
                else str(raw_detail)
            )
        except Exception as exc:  # noqa: BLE001 - un binario roto no es un exito
            return ResponseResult(
                status=STATUS_INVALID_RESPONSE,
                message=f"respuesta binaria ilegible: {type(exc).__name__}",
                simulated=True, confirmed=False, retryable=False,
                raw={"simulated": True, "mode": mode},
            )

        return ResponseResult(
            status=status,
            message=message,
            http_status=http,
            provider_code=provider_code,
            confirmed=False,       # una simulacion nunca confirma
            simulated=True,
            retryable=retryable,
            raw={
                "simulated": True,
                "mode": mode,
                "uid": uid,
                "region": region,
                "requested_amount": amount,
                "wire_bytes": len(blob),
                "wire_schema_fields": sorted(LIKE_SCHEMA),
            },
        )
