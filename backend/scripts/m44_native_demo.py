#!/usr/bin/env python3
"""Reproducible walkthrough of the native LIKES 999 provider (M44).

Runs entirely offline: the transport is a fake. It demonstrates, in order:

1. the provider refusing a real dispatch when no output mechanism exists;
2. a dry-run that touches nothing;
3. an accepted dispatch, with provider-level idempotency (a repeat sends once);
4. an uncertain timeout that is never auto-retried;
5. independent confirmation only when the counter actually moved;
6. an HTTP 200 carrying an error body being read as a rejection.

Run it with:  python scripts/m44_native_demo.py
It performs no network I/O and prints no secret.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain import ProviderOutcome  # noqa: E402
from app.providers.base import ProviderError  # noqa: E402
from app.providers.native import (  # noqa: E402
    DispatchTransport,
    Likes999NativeProvider,
    NativeOperationState,
    NullTransport,
    TransportAccepted,
    TransportError,
)


class FakeTransport(DispatchTransport):
    """A stand-in for a real output mechanism. No network, deterministic."""

    name = "demo-fake"
    configured = True
    independent_reads = True
    regions = ("BR",)

    def __init__(self, *, mode: str = "accept") -> None:
        self.mode = mode
        self.counter = 1000
        self.calls: list[str] = []

    def read_counter(self, uid: str, region: str) -> int:
        return self.counter

    def dispatch(self, uid, region, amount, *, operation_id):
        self.calls.append(operation_id)
        if self.mode == "timeout":
            raise TransportError("timeout", "sin respuesta a tiempo")
        self.counter += amount
        return TransportAccepted(
            request_id=f"req-{len(self.calls)}",
            reported_likes=amount,
            http_status=200,
            raw={"success": True, "trace": "ABCDEF0123456789ABCDEF0123456789ABCDEF01"},
        )


def line(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> None:
    line("1. Sin mecanismo de salida: el proveedor es inerte")
    inert = Likes999NativeProvider(NullTransport(), regions=("BR",))
    print("configured:", inert.configured, "| efectos reales:", inert.performs_real_side_effects)
    try:
        inert.request_likes("123456789", "BR", 10, dry_run=False)
    except ProviderError as exc:
        print("envio real ->", exc.code)

    line("2. Dry-run: no toca el transporte")
    transport = FakeTransport()
    provider = Likes999NativeProvider(transport, regions=("BR",))
    result = provider.request_likes("123456789", "BR", 10, dry_run=True)
    print("outcome:", result.outcome.value, "| llamadas:", len(transport.calls))

    line("3. Envio aceptado + idempotencia")
    first = provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="op-1")
    print("outcome:", first.outcome.value, "| req id:", first.provider_request_id)
    print("raw (redactado):", first.raw_response)
    again = provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="op-1")
    print("reintento ->", again.outcome.value, "| llamadas al transporte:", len(transport.calls))

    line("4. Confirmacion independiente (el contador subio)")
    state = provider.reconcile("op-1", likes_before=1000)
    print("estado:", state.value, "| contador:", transport.counter)

    line("5. Timeout: incierto y nunca reenviado")
    flaky = FakeTransport(mode="timeout")
    provider2 = Likes999NativeProvider(flaky, regions=("BR",))
    provider2.request_likes("123456789", "BR", 10, dry_run=False, operation_id="t-1")
    provider2.request_likes("123456789", "BR", 10, dry_run=False, operation_id="t-1")
    print("estado:", provider2.operation_state("t-1").value, "| llamadas:", len(flaky.calls))
    print(
        "¿confirmado?",
        provider2.operation_state("t-1") is NativeOperationState.CONFIRMADO,
    )

    line("6. HTTP 200 con cuerpo de error -> rechazo")
    from app.providers.native import HttpJsonTransport  # noqa: E402

    class _Resp:
        status_code = 200

        def json(self):
            return {"success": False, "error": "AUTH_001"}

    class _Client:
        def post(self, *a, **k):
            return _Resp()

        def get(self, *a, **k):
            return _Resp()

    http_transport = HttpJsonTransport(
        base_url="https://provider.invalid",
        api_key="placeholder",
        read_path="/check",
        dispatch_path="/like",
        regions=("BR",),
        client=_Client(),
    )
    provider3 = Likes999NativeProvider(http_transport, regions=("BR",))
    body = provider3.request_likes("123456789", "BR", 10, dry_run=False, operation_id="eb")
    print("outcome:", body.outcome.value, "| error:", body.error_code)
    print("¿aceptado?", body.outcome is ProviderOutcome.ACEPTADO)

    print("\nDemo completa. Sin red, sin secretos, sin envios reales.")


if __name__ == "__main__":
    main()
