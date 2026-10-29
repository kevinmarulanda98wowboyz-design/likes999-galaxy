"""M69 — controlled dispatch to an operator-designated sandbox.

This is the *only* component in the project that may perform a real network
write, and it is fenced on every side so that "real" cannot silently become
"uncontrolled":

1. **Two switches, not one.** ``sandbox_dispatch_enabled`` turns the mode on,
   and the target host must *also* appear in ``sandbox_allowed_hosts``. Enabling
   the switch with an empty allowlist allows nothing.
2. **Fail closed on the host.** The URL is parsed and its host compared exactly
   (case-insensitively) against the allowlist. No wildcard, no suffix match: a
   suffix rule would let ``evil-sandbox.example`` match ``sandbox.example``.
3. **SSRF guard.** Even an allowlisted host must not resolve to a
   loopback/private/link-local/metadata address, unless the operator explicitly
   opts in with ``sandbox_allow_private_hosts`` (for a local sandbox only).
4. **No retries, ever.** A timeout, a dropped connection or a 5xx *after* the
   request left is ``incierto``: the operation may or may not have taken effect,
   and a retry could duplicate it.
5. **Acceptance is not delivery.** A 2xx means the sandbox accepted the
   operation. It is never reported as confirmed likes; only an independent
   before/after reading could do that, and this service does not claim it.

The transport is injectable, so the whole path is testable without real network
access, and the shipped default performs no egress at all.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable
from urllib.parse import urlparse

#: Error code returned when the sandbox is switched off or misconfigured.
CODE_SANDBOX_DESHABILITADO = "sandbox_deshabilitado"
CODE_HOST_NO_PERMITIDO = "sandbox_host_no_permitido"
CODE_DESTINO_PROHIBIDO = "sandbox_destino_prohibido"
CODE_URL_INVALIDA = "sandbox_url_invalida"
CODE_SIN_TRANSPORTE = "sandbox_sin_transporte"
CODE_TRANSPORTE_INCIERTO = "sandbox_transporte_incierto"
CODE_RESPUESTA_NO_INTERPRETABLE = "sandbox_respuesta_no_interpretable"
CODE_RECHAZADO = "sandbox_rechazado"


class SandboxOutcome(str, Enum):
    """What the sandbox reported, before any verification step.

    Deliberately *not* reusing ``ProviderOutcome``: this is a lab path with its
    own vocabulary, and conflating the two would blur the line between the
    simulated provider and a controlled real request.
    """

    #: The sandbox is off or refused the target; nothing was sent.
    DESHABILITADO = "deshabilitado"
    #: The request left the process and the sandbox accepted it. NOT delivery.
    ACEPTADO = "aceptado"
    #: The sandbox explicitly refused the operation; nothing took effect.
    RECHAZADO = "rechazado"
    #: Transport failure *after* the request left: outcome is unknown.
    INCIERTO = "incierto"
    #: Failure known to have had no effect (refused before sending).
    ERROR = "error"


#: Error codes that mean the request provably never reached the sandbox.
_SIDE_EFFECT_FREE_CODES = frozenset(
    {
        CODE_SANDBOX_DESHABILITADO,
        CODE_HOST_NO_PERMITIDO,
        CODE_DESTINO_PROHIBIDO,
        CODE_URL_INVALIDA,
        CODE_SIN_TRANSPORTE,
        CODE_RECHAZADO,
    }
)


@dataclass
class SandboxDecision:
    """The verdict on whether a target may be contacted, with its reason."""

    allowed: bool
    code: str = ""
    reason: str = ""
    host: str = ""

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "code": self.code,
            "reason": self.reason,
            "host": self.host,
        }


@dataclass
class SandboxResult:
    """The recorded outcome of one controlled dispatch attempt.

    ``accepted`` is the sandbox's acknowledgement, never proof that likes were
    added. ``uncertain`` marks an outcome that must not be retried automatically.
    """

    outcome: SandboxOutcome
    uid: str
    region: str
    requested_amount: int
    http_status: int | None = None
    latency_ms: int | None = None
    error_code: str = ""
    error_message: str = ""
    accepted: bool = False
    #: The sandbox's own identifier for the operation, when it returned one.
    request_id: str = ""
    #: What the sandbox *claimed* it sent. A claim, never a measurement.
    reported_likes: int | None = None
    #: True when the outcome is genuinely unknown and must not be retried.
    uncertain: bool = False
    consulted_at: str = ""
    raw: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "outcome": self.outcome.value,
            "uid": self.uid,
            "region": self.region,
            "requested_amount": self.requested_amount,
            "http_status": self.http_status,
            "latency_ms": self.latency_ms,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "accepted": self.accepted,
            "request_id": self.request_id,
            "reported_likes": self.reported_likes,
            "uncertain": self.uncertain,
            "consulted_at": self.consulted_at,
            "raw": dict(self.raw),
        }


def _default_resolver(host: str) -> list[str]:
    import socket

    infos = socket.getaddrinfo(host, None)
    return sorted({info[4][0] for info in infos})


def _is_forbidden_ip(raw: str) -> bool:
    """True for an address a sandbox dispatch must never reach.

    Same predicate the webhook SSRF guard uses, so the two paths agree on what
    "internal" means. The cloud metadata endpoint is checked explicitly because
    it does not always fall in link-local according to the Python version.
    """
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
    return str(ip) == "169.254.169.254"


class SandboxDispatcher:
    """Performs a controlled real dispatch, fenced by the sandbox policy.

    The transport is a callable ``(url, body, headers, timeout) -> (status, payload)``
    or an object exposing ``post(...)``. The default performs **no** egress and
    refuses, so the class is inert until an operator injects a real transport
    *and* configures the allowlist.
    """

    def __init__(
        self,
        *,
        enabled: bool = False,
        allowed_hosts: tuple[str, ...] = (),
        allow_private_hosts: bool = False,
        timeout: float = 15.0,
        resolver: Callable[[str], list[str]] | None = None,
        transport: Any = None,
    ) -> None:
        self.enabled = bool(enabled)
        #: Lowercased, exact host names. Empty means "no host allowed".
        self.allowed_hosts = tuple(h.strip().lower() for h in allowed_hosts if h and h.strip())
        self.allow_private_hosts = bool(allow_private_hosts)
        self.timeout = float(timeout)
        self._resolver = resolver or _default_resolver
        self._transport = transport

    # ------------------------------------------------------------------ #
    # Policy
    # ------------------------------------------------------------------ #
    def evaluate_target(self, url: str) -> SandboxDecision:
        """Decide whether ``url`` may be contacted. Performs no I/O."""
        if not self.enabled:
            return SandboxDecision(
                False,
                CODE_SANDBOX_DESHABILITADO,
                "El envio controlado (sandbox) esta deshabilitado.",
            )

        parsed = urlparse(url or "")
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return SandboxDecision(
                False,
                CODE_URL_INVALIDA,
                "La URL del sandbox debe ser http(s) con un host valido.",
            )

        host = parsed.hostname.lower()
        if host not in self.allowed_hosts:
            return SandboxDecision(
                False,
                CODE_HOST_NO_PERMITIDO,
                f"El host '{host}' no figura en LIKES999_SANDBOX_ALLOWED_HOSTS.",
                host=host,
            )

        # SSRF guard. Only skipped for a deliberately local sandbox.
        if not self.allow_private_hosts:
            try:
                addresses = self._resolver(host)
            except Exception as exc:  # noqa: BLE001 - unresolvable host is a refusal
                return SandboxDecision(
                    False,
                    CODE_DESTINO_PROHIBIDO,
                    f"No se pudo resolver el host '{host}': {type(exc).__name__}.",
                    host=host,
                )
            forbidden = [a for a in addresses if _is_forbidden_ip(a)]
            if forbidden or not addresses:
                return SandboxDecision(
                    False,
                    CODE_DESTINO_PROHIBIDO,
                    f"El host '{host}' resuelve a una direccion prohibida "
                    "(loopback/privada/metadatos).",
                    host=host,
                )

        return SandboxDecision(True, "", "Destino permitido por la politica del sandbox.", host=host)

    # ------------------------------------------------------------------ #
    # Dispatch
    # ------------------------------------------------------------------ #
    def dispatch(
        self,
        url: str,
        *,
        uid: str,
        region: str,
        amount: int,
        operation_id: str = "",
        dry_run: bool = True,
    ) -> SandboxResult:
        """Attempt one controlled dispatch.

        ``dry_run`` (the project default) short-circuits to a ``DESHABILITADO``
        result: nothing is sent. A real request happens only when ``dry_run`` is
        False, the sandbox is enabled, the host is allowlisted and the target
        passes the SSRF guard.
        """
        now = dt.datetime.now(dt.timezone.utc).isoformat()

        if dry_run:
            return SandboxResult(
                outcome=SandboxOutcome.DESHABILITADO,
                uid=uid,
                region=region,
                requested_amount=amount,
                error_code=CODE_SANDBOX_DESHABILITADO,
                error_message="Modo simulacion activo: no se envio nada.",
                consulted_at=now,
                raw={"dry_run": True},
            )

        decision = self.evaluate_target(url)
        if not decision.allowed:
            return SandboxResult(
                outcome=SandboxOutcome.DESHABILITADO,
                uid=uid,
                region=region,
                requested_amount=amount,
                error_code=decision.code,
                error_message=decision.reason,
                consulted_at=now,
                raw={"policy": decision.to_dict()},
            )

        if self._transport is None:
            return SandboxResult(
                outcome=SandboxOutcome.ERROR,
                uid=uid,
                region=region,
                requested_amount=amount,
                error_code=CODE_SIN_TRANSPORTE,
                error_message="No hay un transporte de sandbox configurado.",
                consulted_at=now,
            )

        body = {
            "uid": uid,
            "region": region,
            "amount": amount,
            "operation_id": operation_id,
        }
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "LIKES999-sandbox/0.1 (+https://example.invalid/likes999)",
        }
        if operation_id:
            headers["x-operation-id"] = operation_id

        import time

        start = time.perf_counter()
        try:
            status, payload = self._call_transport(url, body, headers)
        except Exception as exc:  # noqa: BLE001 - classified, never leaked
            latency = int((time.perf_counter() - start) * 1000)
            # The request left the process; its effect is unknown. Never retry.
            return SandboxResult(
                outcome=SandboxOutcome.INCIERTO,
                uid=uid,
                region=region,
                requested_amount=amount,
                latency_ms=latency,
                error_code=CODE_TRANSPORTE_INCIERTO,
                error_message=(
                    "El transporte fallo durante el envio al sandbox; el resultado "
                    "es incierto (pudo o no haber llegado). No se reintenta."
                ),
                uncertain=True,
                consulted_at=now,
                raw={"transport_error": type(exc).__name__},
            )

        latency = int((time.perf_counter() - start) * 1000)
        return self._classify(status, payload, uid, region, amount, latency, now)

    def _call_transport(self, url: str, body: dict, headers: dict) -> tuple[int, dict]:
        transport = self._transport
        if hasattr(transport, "post"):
            response = transport.post(url, json=body, headers=headers, timeout=self.timeout)
            status = getattr(response, "status_code", 0)
            try:
                payload = response.json()
            except Exception:  # noqa: BLE001
                payload = {}
            return status, payload if isinstance(payload, dict) else {}

        result = transport(url, body, headers, self.timeout)
        status, payload = result
        return int(status), payload if isinstance(payload, dict) else {}

    def _classify(
        self,
        status: int,
        payload: dict,
        uid: str,
        region: str,
        amount: int,
        latency: int,
        now: str,
    ) -> SandboxResult:
        """Turn a transport response into a typed sandbox result."""
        # An error envelope served with 2xx is a rejection, not an acceptance.
        if 200 <= status < 300 and self._is_error_envelope(payload):
            return SandboxResult(
                outcome=SandboxOutcome.RECHAZADO,
                uid=uid,
                region=region,
                requested_amount=amount,
                http_status=status,
                latency_ms=latency,
                error_code=CODE_RECHAZADO,
                error_message=str(payload.get("error") or "El sandbox rechazo la operacion.")[:300],
                consulted_at=now,
                raw={"error_body": True},
            )

        if status in (401, 403):
            return SandboxResult(
                outcome=SandboxOutcome.ERROR,
                uid=uid,
                region=region,
                requested_amount=amount,
                http_status=status,
                latency_ms=latency,
                error_code="no_autorizado",
                error_message="El sandbox rechazo la credencial; nada tomo efecto.",
                consulted_at=now,
            )
        if status == 429:
            return SandboxResult(
                outcome=SandboxOutcome.RECHAZADO,
                uid=uid,
                region=region,
                requested_amount=amount,
                http_status=status,
                latency_ms=latency,
                error_code="cuota_excedida",
                error_message="El sandbox aplico un limite de uso; nada tomo efecto.",
                consulted_at=now,
            )
        if status >= 500:
            # A 5xx *after* the request left is uncertain, never a clean failure.
            return SandboxResult(
                outcome=SandboxOutcome.INCIERTO,
                uid=uid,
                region=region,
                requested_amount=amount,
                http_status=status,
                latency_ms=latency,
                error_code="sandbox_error_servidor",
                error_message=(
                    f"El sandbox respondio HTTP {status}; el resultado es incierto. "
                    "No se reintenta automaticamente."
                ),
                uncertain=True,
                consulted_at=now,
            )
        if status >= 400:
            return SandboxResult(
                outcome=SandboxOutcome.RECHAZADO,
                uid=uid,
                region=region,
                requested_amount=amount,
                http_status=status,
                latency_ms=latency,
                error_code=CODE_RECHAZADO,
                error_message=f"El sandbox rechazo la operacion (HTTP {status}).",
                consulted_at=now,
            )

        request_id = str(
            payload.get("request_id") or payload.get("id") or payload.get("requestId") or ""
        )
        reported = payload.get("likes_enviados")
        if reported is None:
            reported = payload.get("likes_sent")
        if not isinstance(reported, int):
            reported = None

        return SandboxResult(
            outcome=SandboxOutcome.ACEPTADO,
            uid=uid,
            region=region,
            requested_amount=amount,
            http_status=status,
            latency_ms=latency,
            accepted=True,
            request_id=request_id,
            reported_likes=reported,
            consulted_at=now,
            raw={"accepted": True, **{k: v for k, v in payload.items() if k != "raw"}},
        )

    @staticmethod
    def _is_error_envelope(payload: dict) -> bool:
        if payload.get("success") is True or payload.get("ok") is True:
            return False
        if payload.get("status") == "success":
            return False
        return payload.get("success") is False or payload.get("ok") is False or "error" in payload


def is_side_effect_free(code: str) -> bool:
    """True when an error code means the request provably never took effect."""
    return code in _SIDE_EFFECT_FREE_CODES


def build_sandbox_dispatcher(*, settings=None, transport: Any = None) -> SandboxDispatcher:
    """Build a dispatcher from configuration. No transport unless one is given.

    The default ``transport`` is ``None``, so the returned dispatcher refuses
    every real dispatch with ``sandbox_sin_transporte``. A caller that wants a
    real request must inject a transport explicitly *and* satisfy the host
    allowlist — the two conditions are independent on purpose.
    """
    from ..config import settings as global_settings

    s = settings if settings is not None else global_settings
    return SandboxDispatcher(
        enabled=bool(getattr(s, "sandbox_dispatch_enabled", False)),
        allowed_hosts=tuple(getattr(s, "sandbox_allowed_hosts", ()) or ()),
        allow_private_hosts=bool(getattr(s, "sandbox_allow_private_hosts", False)),
        timeout=float(getattr(s, "provider_timeout_seconds", 15.0) or 15.0),
        transport=transport,
    )


__all__ = [
    "CODE_DESTINO_PROHIBIDO",
    "CODE_HOST_NO_PERMITIDO",
    "CODE_RECHAZADO",
    "CODE_SANDBOX_DESHABILITADO",
    "CODE_SIN_TRANSPORTE",
    "CODE_TRANSPORTE_INCIERTO",
    "CODE_URL_INVALIDA",
    "SandboxDecision",
    "SandboxDispatcher",
    "SandboxOutcome",
    "SandboxResult",
    "build_sandbox_dispatcher",
    "is_side_effect_free",
]
