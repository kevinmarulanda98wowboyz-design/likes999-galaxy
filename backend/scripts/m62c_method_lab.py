#!/usr/bin/env python3
"""M62C — Galaxy Method Lab.

A self-contained, offline laboratory that exercises the *whole* honest pipeline
against a local test double and prints, for each scenario, exactly which of the
eight M62C results the system reaches and why.

It is the executable counterpart of ``docs/MISSION62C_METHOD_DESIGN.md``. It
composes the modules that already exist instead of re-implementing them:

* ``app.profile_sandbox``        — the read-only HTTP test double (loopback).
* ``app.profile_source``         — the real HTTP read path.
* ``app.counter_source``         — turns a fetch into a counter observation.
* ``app.verification``           — the engine that refuses to over-confirm.
* ``app.operation_verification`` — the four operator categories.
* ``app.observation_ledger``     — the hash-chained forensic ledger.
* ``app.result_taxonomy``        — the M62C eight-state mapping (new here).
* ``app.providers.conformance_sandbox`` — the dispatch test double.

Everything runs on ``127.0.0.1``. There is no external host, no key, no account
and no like is ever sent. The lab's output is evidence about *our code*, never
about Free Fire.

Usage:
    python scripts/m62c_method_lab.py            # human-readable
    python scripts/m62c_method_lab.py --json     # machine-readable
    python scripts/m62c_method_lab.py --out DIR  # also write report.{json,md}
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.counter_source import observe_counter
from app.evidence import provider_ack
from app.observation_ledger import ObservationLedger
from app.operation_verification import OperationOutcome, classify_operation_result
from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
from app.profile_readings import reading_from_fetch
from app.profile_source import HttpProfileSource
from app.result_taxonomy import ResultInputs, ResultState, classify

UID = "7340922937"
REGION = "BR"
KEY = "profile-sandbox-key-not-a-secret"


def _read(*, mode: str = "ok", likes: int = 1000, uid: str = UID, region: str = REGION):
    """Drive one real read through the loopback sandbox."""
    state = ProfileSandboxState(uid=uid, likes=likes, region=region, mode=mode)
    with ProfileSandbox(state) as box:
        source = HttpProfileSource(base_url=box.base_url, api_key=KEY)
        fetch = source.fetch(uid, region)
    return fetch, observe_counter(fetch, uid=uid, region=region)


def _reading(fetch, *, uid: str = UID, real: bool = False):
    """A ledger reading built by the real builder, from a sandbox fetch.

    ``real=False`` because a loopback double is never real data: the ledger must
    record it as a sandbox reading, and this keeps that explicit.
    """
    return reading_from_fetch(
        fetch, target_uid=uid, returns_real_data=real, endpoint="/info"
    )


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _scenario(name: str, state: str, detail: str, extra: dict | None = None) -> dict:
    return {"scenario": name, "state": state, "detail": detail, **(extra or {})}


def run() -> dict:
    """Run every scenario and return the report as a dict."""
    scenarios: list[dict] = []
    limitations: list[str] = [
        "El laboratorio usa un doble local en 127.0.0.1: valida NUESTRO codigo, "
        "no el funcionamiento de Free Fire.",
        "Ninguna prueba envia likes, gasta creditos ni modifica cuentas.",
        "Sin una fuente externa autorizada, la confirmacion se demuestra contra "
        "el doble, no contra un servidor real.",
    ]

    # 1. no data ------------------------------------------------------------
    fetch, cand = _read(mode="not_found")
    r = classify(
        ResultInputs(
            engine_verdict="no_verificable" if cand.likes is None else "",
            measured_delta=None,
        )
    )
    scenarios.append(
        _scenario(
            "perfil_inexistente",
            r.state,
            f"status={fetch.status.value} likes={cand.likes}",
            {"expected": ResultState.SIN_DATOS.value, "match": r.state == ResultState.SIN_DATOS.value},
        )
    )

    # 2. error (auth) -------------------------------------------------------
    fetch, cand = _read(mode="auth")
    r = classify(
        ResultInputs(
            engine_verdict="error" if cand.likes is None else "",
            transport_error=cand.likes is None,
            measured_delta=None,
        )
    )
    scenarios.append(
        _scenario(
            "error_de_autenticacion",
            r.state,
            f"status={fetch.status.value}",
            {"expected": ResultState.ERROR.value, "match": r.state == ResultState.ERROR.value},
        )
    )

    # 3. error (rate limit) -------------------------------------------------
    fetch, cand = _read(mode="rate")
    r = classify(ResultInputs(transport_error=True, engine_verdict="error"))
    scenarios.append(
        _scenario(
            "limite_de_tasa",
            r.state,
            f"status={fetch.status.value}",
            {"expected": ResultState.ERROR.value, "match": r.state == ResultState.ERROR.value},
        )
    )

    # 4. rejection ----------------------------------------------------------
    r = classify(ResultInputs(provider_outcome="rechazado"))
    scenarios.append(
        _scenario(
            "proveedor_rechaza",
            r.state,
            "outcome=rechazado",
            {"expected": ResultState.SOLICITUD_RECHAZADA.value, "match": r.state == ResultState.SOLICITUD_RECHAZADA.value},
        )
    )

    # 5. accepted, no measurement ------------------------------------------
    r = classify(ResultInputs(provider_outcome="aceptado"))
    scenarios.append(
        _scenario(
            "aceptado_sin_medicion",
            r.state,
            "outcome=aceptado, sin lectura",
            {"expected": ResultState.ACEPTADO_POR_PROVEEDOR.value, "match": r.state == ResultState.ACEPTADO_POR_PROVEEDOR.value},
        )
    )

    # 6. accepted, counter did not move (the classic false success) ---------
    before = _read(likes=1000)[1].to_observation()
    after = _read(likes=1000)[1].to_observation()
    cls = classify_operation_result(
        before, after, dispatch_ref="op-1", evidence=provider_ack("prov-1", uid=UID, region=REGION, provider="sandbox", received_at=_now())
    )
    r = classify(
        ResultInputs(
            provider_outcome="aceptado",
            engine_verdict=getattr(cls.engine.verdict, "value", ""),
            operator_outcome=cls.outcome.value,
            measured_delta=cls.delta,
        )
    )
    scenarios.append(
        _scenario(
            "aceptado_sin_cambio",
            r.state,
            f"motor={cls.outcome.value} delta={cls.delta}",
            {"expected": ResultState.SIN_DATOS.value, "match": r.state == ResultState.SIN_DATOS.value},
        )
    )

    # 7. change observed, but not attributable (no dispatch evidence) -------
    before = _read(likes=1000)[1].to_observation()
    after = _read(likes=1100)[1].to_observation()
    cls = classify_operation_result(before, after, dispatch_ref="caller-typed-string")
    r = classify(
        ResultInputs(
            provider_outcome="aceptado",
            engine_verdict=getattr(cls.engine.verdict, "value", ""),
            operator_outcome=cls.outcome.value,
            measured_delta=cls.delta,
            evidence_kind="caller_claim",
            independent_reading=False,
        )
    )
    scenarios.append(
        _scenario(
            "cambio_no_atribuible",
            r.state,
            f"motor={cls.outcome.value} delta={cls.delta}",
            {"expected": ResultState.CAMBIO_OBSERVADO.value, "match": r.state == ResultState.CAMBIO_OBSERVADO.value},
        )
    )

    # 8. confirmed independently -------------------------------------------
    before = _read(likes=1000)[1].to_observation()
    after = _read(likes=1100)[1].to_observation()
    cls = classify_operation_result(
        before, after, evidence=provider_ack("prov-42", uid=UID, region=REGION, provider="sandbox", received_at=_now())
    )
    r = classify(
        ResultInputs(
            provider_outcome="aceptado",
            engine_verdict=getattr(cls.engine.verdict, "value", ""),
            operator_outcome=cls.outcome.value,
            measured_delta=cls.delta,
            evidence_kind="provider_ack",
            independent_reading=True,
            identity_matches=True,
        )
    )
    scenarios.append(
        _scenario(
            "confirmado_independientemente",
            r.state,
            f"motor={cls.outcome.value} delta={cls.delta} evidencia=provider_ack",
            {"expected": ResultState.CONFIRMADO_INDEPENDIENTEMENTE.value, "match": r.state == ResultState.CONFIRMADO_INDEPENDIENTEMENTE.value},
        )
    )

    # 9. discrepancy: declared 50, measured 100 ----------------------------
    before = _read(likes=1000)[1].to_observation()
    after = _read(likes=1050)[1].to_observation()
    cls = classify_operation_result(
        before,
        after,
        evidence=provider_ack("prov-9", uid=UID, region=REGION, provider="sandbox", received_at=_now()),
    )
    r = classify(
        ResultInputs(
            provider_outcome="aceptado",
            measured_delta=cls.delta,
            declared_added=100,
            independent_reading=True,
            evidence_kind="provider_ack",
            engine_verdict=getattr(cls.engine.verdict, "value", ""),
            operator_outcome=cls.outcome.value,
        )
    )
    scenarios.append(
        _scenario(
            "discrepancia_declarado_vs_medido",
            r.state,
            f"declarado=100 medido={cls.delta}",
            {"expected": ResultState.DISCREPANCIA.value, "match": r.state == ResultState.DISCREPANCIA.value},
        )
    )

    # 10. discrepancy: counter decreased -----------------------------------
    r = classify(ResultInputs(measured_delta=-5, independent_reading=True))
    scenarios.append(
        _scenario(
            "contador_disminuye",
            r.state,
            "delta=-5",
            {"expected": ResultState.DISCREPANCIA.value, "match": r.state == ResultState.DISCREPANCIA.value},
        )
    )

    # 11. inconclusive: identity mismatch ----------------------------------
    before = _read(likes=1000)[1].to_observation()
    after = _read(likes=1100, uid="9999999999")[1].to_observation()
    cls = classify_operation_result(before, after)
    r = classify(
        ResultInputs(
            engine_verdict=getattr(cls.engine.verdict, "value", ""),
            operator_outcome=cls.outcome.value,
            measured_delta=cls.delta,
            identity_matches=False,
            independent_reading=True,
        )
    )
    scenarios.append(
        _scenario(
            "identidad_ambigua",
            r.state,
            f"motor={cls.outcome.value} delta={cls.delta}",
            {"expected": ResultState.INCONCLUSO.value, "match": r.state == ResultState.INCONCLUSO.value},
        )
    )

    # 12. forensic ledger: hash chain over one full experiment --------------
    ledger = ObservationLedger(uid=UID, region=REGION)
    ledger.add_reading(_reading(_read(likes=1000)[0]))
    ledger.add_event(declared_added=100, note="el proveedor declara +100")
    ledger.add_reading(_reading(_read(likes=1100)[0]))
    verdict = ledger.classify()
    ok, reason = ledger.verify()
    scenarios.append(
        _scenario(
            "libro_forense_encadenado",
            verdict.state,
            f"cadena_ok={ok} delta={verdict.measured_delta} declarado={verdict.declared_added}",
            {
                "expected": "inconcluso",
                "match": verdict.state == "inconcluso" and ok and "fuente_no_real" in verdict.labels,
                "chain_ok": ok,
                "chain_reason": reason,
            },
        )
    )

    # 13. ledger tampering is detected -------------------------------------
    import dataclasses

    ledger.records[1] = dataclasses.replace(ledger.records[1], declared_added=999)
    ok2, reason2 = ledger.verify()
    scenarios.append(
        _scenario(
            "manipulacion_detectada",
            "error" if not ok2 else "sin_datos",
            f"cadena_ok={ok2} motivo={reason2}",
            {"expected": "error", "match": not ok2},
        )
    )

    passed = sum(1 for s in scenarios if s.get("match"))
    return {
        "mission": "M62C",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "invariants": {
            "dry_run": True,
            "provider": "simulated",
            "ready_for_real_dispatch": False,
            "network": "solo 127.0.0.1",
        },
        "scenarios": scenarios,
        "summary": {"total": len(scenarios), "matched": passed, "failed": len(scenarios) - passed},
        "limitations": limitations,
    }


def render_markdown(report: dict) -> str:
    lines = [
        "# M62C — Galaxy Method Lab (resultado de la ejecución)",
        "",
        f"Generado: `{report['generated_at']}`",
        "",
        "| Escenario | Estado | Esperado | Coincide | Detalle |",
        "|---|---|---|---|---|",
    ]
    for s in report["scenarios"]:
        lines.append(
            f"| {s['scenario']} | `{s['state']}` | `{s.get('expected','')}` | "
            f"{'sí' if s.get('match') else 'NO'} | {s['detail']} |"
        )
    lines += [
        "",
        f"**Resultado:** {report['summary']['matched']}/{report['summary']['total']} escenarios coinciden.",
        "",
        "## Limitaciones",
        "",
    ]
    lines += [f"- {x}" for x in report["limitations"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="m62c_method_lab")
    parser.add_argument("--json", action="store_true", help="salida JSON")
    parser.add_argument("--out", default="", help="directorio donde escribir report.json y report.md")
    args = parser.parse_args(argv)

    report = run()

    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        (out / "report.md").write_text(render_markdown(report), encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_markdown(report))

    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
