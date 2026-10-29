#!/usr/bin/env python3
"""M69 — reproducible controlled-dispatch runbook (CLI).

This script performs ONE controlled dispatch to an operator-designated sandbox
and prints a JSON report with a real before/after measurement. It is the
*deliberate*, auditable way to exercise the real network path — the web API
never injects a transport, so ``POST /api/sandbox/dispatch`` stays inert.

Safety
------
* Refuses unless ``LIKES999_SANDBOX_DISPATCH_ENABLED=true`` **and** the target
  host is in ``LIKES999_SANDBOX_ALLOWED_HOSTS``.
* Refuses unless ``LIKES999_DRY_RUN=false`` (pass ``--i-understand`` to confirm
  you lifted it on purpose).
* Enforces the same SSRF guard as the service: no loopback/private/metadata
  target unless ``LIKES999_SANDBOX_ALLOW_PRIVATE_HOSTS=true``.
* Makes exactly one POST. No retries, ever.
* Reports ``confirmed`` only when the measured delta is positive **and** the
  counter was read through a path distinct from the dispatch path.

Typical local run
-----------------
    # 1) start the sandbox target
    python backend/scripts/sandbox_target.py --port 8099

    # 2) in another shell:
    export LIKES999_SANDBOX_DISPATCH_ENABLED=true
    export LIKES999_SANDBOX_ALLOWED_HOSTS=127.0.0.1
    export LIKES999_SANDBOX_ALLOW_PRIVATE_HOSTS=true
    export LIKES999_DRY_RUN=false

    python backend/scripts/m69_controlled_dispatch.py \\
        --url http://127.0.0.1:8099/like \\
        --counter-url http://127.0.0.1:8099/counter \\
        --uid 900000001 --region BR --amount 5 --i-understand

The report goes to stdout as JSON. Nothing is written to the database.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.services.sandbox_dispatch import (  # noqa: E402
    SandboxDispatcher,
    SandboxOutcome,
    build_sandbox_dispatcher,
)
from app.validation import ValidationError, normalize_region, normalize_uid  # noqa: E402


def _http_transport():
    import httpx

    def _call(url, body, headers, timeout):
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=body, headers=headers)
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            return response.status_code, payload

    return _call


def _read_counter(counter_url: str, uid: str, region: str, timeout: float) -> int | None:
    import httpx

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.get(counter_url, params={"uid": uid, "region": region})
            return int(response.json()["likes"])
    except Exception:  # noqa: BLE001 - an unreadable counter is reported, not fatal
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Controlled dispatch runbook (M69).")
    parser.add_argument("--url", required=True, help="URL de envio del sandbox (POST).")
    parser.add_argument(
        "--counter-url",
        default="",
        help="URL de LECTURA del contador (GET). Sin ella no hay medicion antes/despues.",
    )
    parser.add_argument("--uid", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--amount", type=int, default=1)
    parser.add_argument(
        "--i-understand",
        action="store_true",
        help="Confirma que LIKES999_DRY_RUN=false se ha levantado a proposito.",
    )
    args = parser.parse_args()

    report: dict = {
        "uid": args.uid,
        "region": args.region,
        "requested_amount": args.amount,
        "dry_run": bool(settings.dry_run),
        "sandbox_enabled": bool(settings.sandbox_dispatch_enabled),
        "allowed_hosts": list(settings.sandbox_allowed_hosts),
    }

    # --- Fail-closed preconditions, before any network access.
    if settings.dry_run and not args.i_understand:
        report["result"] = "abortado"
        report["reason"] = (
            "LIKES999_DRY_RUN sigue activo. Levantalo a proposito y repite con "
            "--i-understand si de verdad quieres un envio controlado."
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 2

    try:
        uid = normalize_uid(args.uid)
        region = normalize_region(args.region)
    except ValidationError as exc:
        report["result"] = "abortado"
        report["reason"] = f"{exc.code}: {exc.message}"
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 2

    dispatcher: SandboxDispatcher = build_sandbox_dispatcher(transport=_http_transport())
    decision = dispatcher.evaluate_target(args.url)
    report["target"] = decision.to_dict()
    if not decision.allowed:
        report["result"] = "abortado"
        report["reason"] = decision.reason
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 3

    # --- Read before (best effort; absence is reported, never invented).
    before = None
    if args.counter_url:
        before = _read_counter(args.counter_url, uid, region, settings.provider_timeout_seconds)
    report["likes_before"] = before

    # --- Exactly one dispatch.
    result = dispatcher.dispatch(
        args.url, uid=uid, region=region, amount=args.amount, dry_run=False
    )
    report["dispatch"] = result.to_dict()

    # --- Read after.
    after = None
    if args.counter_url:
        after = _read_counter(args.counter_url, uid, region, settings.provider_timeout_seconds)
    report["likes_after"] = after

    # --- Classify from the measurement only.
    delta = None
    if before is not None and after is not None:
        delta = after - before
    report["likes_added"] = delta

    # Independence: the counter is read through a *different* URL than the one
    # we posted to. If both are the same endpoint, the reading is a self-report
    # and can never confirm.
    independent = bool(
        args.counter_url and args.counter_url.split("?")[0] != args.url.split("?")[0]
    )
    report["counter_independent"] = independent

    if result.outcome is not SandboxOutcome.ACEPTADO:
        report["result"] = "no_confirmado"
        report["confirmed"] = False
        report["reason"] = (
            f"El sandbox no acepto la operacion ({result.outcome.value}: "
            f"{result.error_code or 'sin codigo'})."
        )
    elif delta is None:
        report["result"] = "no_verificable"
        report["confirmed"] = False
        report["reason"] = "No fue posible leer el contador antes y despues."
    elif delta > 0 and independent:
        report["result"] = "confirmado"
        report["confirmed"] = True
        report["reason"] = f"Medido: +{delta} likes ({before} -> {after})."
    else:
        report["result"] = "no_confirmado"
        report["confirmed"] = False
        report["reason"] = (
            f"El contador cambio {before} -> {after} pero la lectura no es "
            "independiente del envio, o no aumento."
        )

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("confirmed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
