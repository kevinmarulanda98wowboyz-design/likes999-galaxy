"""M50 behavior lab: exercise the eight states against a real loopback sandbox.

Runs offline (loopback only, no external host, no key, no account). Each state
drives the *real* read path -- HttpProfileSource -> parser -> counter bridge ->
verification engine -> classifier -- and records a provenance-tagged trace. It
then prints what the system claims, so a reader can see it never mistakes
acceptance for confirmation nor attributes causality without evidence.

States covered:
  1. valid profile            5. rejected request
  2. missing profile          6. timeout / uncertain result
  3. identity/region mismatch 7. apparent success, no increase
  4. stale counter            8. increase from an independent event

Usage:
    python scripts/m50_behavior_lab.py
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.counter_source import observe_counter
from app.event_trace import EventKind, EventTracer, Provenance
from app.evidence import provider_ack
from app.operation_verification import classify_operation_result
from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
from app.profile_source import HttpProfileSource

UID = "100000001"
KEY = "profile-sandbox-key-not-a-secret"


def _check(condition: bool, message: str) -> None:
    """Fail loudly when a lab expectation is not met (no assert; bandit B101)."""
    if not condition:
        raise SystemExit(f"LAB FAIL: {message}")


def _read(uid=UID, region="BR", *, mode="ok", likes=1000, label="", tracer=None):
    """Drive one real read through the sandbox and return the observation."""
    state = ProfileSandboxState(uid=uid, likes=likes, region=region, mode=mode)
    with ProfileSandbox(state) as box:
        source = HttpProfileSource(base_url=box.base_url, api_key=KEY)
        fetch = source.fetch(uid, region)
    if tracer is not None:
        tracer.record(
            EventKind.PROFILE_READ,
            provenance=Provenance.SANDBOX,
            result=fetch.status.value,
            detail=fetch.detail,
            labels={"mode": mode, "label": label},
        )
    cand = observe_counter(fetch, uid=uid, region=region)
    if tracer is not None:
        tracer.record(
            EventKind.IDENTITY_CHECK,
            provenance=Provenance.SANDBOX,
            result="elegible" if cand.eligible_for_confirmation else "rechazada",
            detail=cand.reason,
        )
    return fetch, cand


def main() -> int:
    print("M50 — laboratorio de comportamiento (8 estados)\n")

    # 1. valid profile --------------------------------------------------------
    t = EventTracer("op-valid")
    fetch, cand = _read(tracer=t)
    obs = cand.to_observation()
    print("1. perfil valido")
    print(f"   elegible={cand.eligible_for_confirmation} likes={cand.likes}")
    _check(obs is not None, "el perfil valido debe producir una observacion")

    # 2. missing profile ------------------------------------------------------
    t2 = EventTracer("op-missing")
    fetch2, cand2 = _read(mode="not_found", tracer=t2)
    print("2. perfil inexistente")
    print(f"   status={fetch2.status.value} elegible={cand2.eligible_for_confirmation} likes={cand2.likes}")
    _check(cand2.likes is None and not cand2.eligible_for_confirmation, "un perfil inexistente no es un contador cero")

    # 3. identity/region mismatch --------------------------------------------
    t3 = EventTracer("op-wrong-id")
    _, cand3 = _read(mode="wrong_account", tracer=t3)
    print("3a. identidad discrepante")
    print(f"   elegible={cand3.eligible_for_confirmation} motivo={cand3.reason}")
    _check(not cand3.eligible_for_confirmation, "una identidad discrepante debe rechazarse")

    t3b = EventTracer("op-wrong-region")
    fetch3b, cand3b = _read(mode="wrong_region", tracer=t3b)
    print("3b. region discrepante (mismo UID)")
    print(f"   elegible={cand3b.eligible_for_confirmation} region={cand3b.region} pedida={cand3b.requested_region}")
    _check(cand3b.eligible_for_confirmation, "el mismo UID con otra region sigue siendo elegible")

    # 4. stale counter --------------------------------------------------------
    t4 = EventTracer("op-stale")
    stale_obs = obs  # read "now"; we compare it long after the freshness window
    fresh_after = _read(likes=1100, tracer=t4)[1].to_observation()
    # Derive "later" from the reading's own timestamp, so the demo does not
    # depend on the wall clock of the machine running it.
    later = stale_obs.observed_at + dt.timedelta(hours=3)
    cls4 = classify_operation_result(
        stale_obs, fresh_after, now=later, dispatch_ref="op-stale"
    )
    print("4. contador desactualizado")
    print(f"   outcome={cls4.outcome.value} (lectura previa fuera de la ventana de frescura)")
    _check(cls4.outcome.value == "cambio_observado", "una lectura obsoleta no confirma")

    # 5. rejected request -----------------------------------------------------
    t5 = EventTracer("op-rejected")
    fetch5, cand5 = _read(mode="auth", tracer=t5)
    print("5. solicitud rechazada")
    print(f"   status={fetch5.status.value} elegible={cand5.eligible_for_confirmation}")
    _check(not cand5.eligible_for_confirmation, "una solicitud rechazada no es elegible")

    # 6. timeout / uncertain --------------------------------------------------
    t6 = EventTracer("op-timeout")
    fetch6, cand6 = _read(mode="error_body", tracer=t6)
    print("6. resultado incierto (cuerpo de error 200)")
    print(f"   status={fetch6.status.value} elegible={cand6.eligible_for_confirmation}")

    # 7. apparent success, no increase ---------------------------------------
    t7 = EventTracer("op-no-increase")
    before = obs
    after_same = cand.to_observation()  # same counter
    cls7 = classify_operation_result(before, after_same, dispatch_ref="op-no-increase")
    print("7. exito aparente sin incremento")
    print(f"   outcome={cls7.outcome.value} causal={cls7.causal}")
    _check(cls7.outcome.value == "sin_cambio" and cls7.causal is False, "exito aparente sin incremento no es causal")

    # 8. increase from an independent event (no dispatch of ours) -------------
    t8 = EventTracer("op-independent")
    moved = _read(likes=1100, tracer=t8)[1].to_observation()
    cls8 = classify_operation_result(before, moved)  # NO dispatch_ref
    print("8. incremento por evento independiente (sin envio propio)")
    print(f"   outcome={cls8.outcome.value} causal={cls8.causal} delta={cls8.delta}")
    _check(cls8.outcome.value == "cambio_observado" and cls8.causal is False, "sin envio propio no hay causalidad")

    # For contrast: the SAME movement WITH provider-produced evidence confirms.
    # M51: a caller's own reference is only a claim; the ack must come from the
    # provider, name the same uid/region, and be fresh.
    cls8b = classify_operation_result(
        before,
        moved,
        now=moved.observed_at,
        evidence=provider_ack(
            "op-independent", uid=moved.uid, region=moved.region,
            provider="simulated", received_at=moved.observed_at,
        ),
    )
    print("8b. mismo incremento CON evidencia del proveedor")
    print(f"   outcome={cls8b.outcome.value} causal={cls8b.causal} delta={cls8b.delta}")
    _check(cls8b.outcome.value == "confirmado" and cls8b.causal is True, "con evidencia del proveedor si confirma")

    # 8c. the same reference, but only *claimed* by the caller: no confirmation.
    cls8c = classify_operation_result(before, moved, dispatch_ref="op-independent")
    print("8c. mismo incremento con referencia SOLO del llamador")
    print(f"   outcome={cls8c.outcome.value} causal={cls8c.causal}")
    _check(cls8c.outcome.value == "cambio_observado" and cls8c.causal is False, "una referencia del llamador no confirma")

    print("\nTrazas (extracto, con procedencia explicita):")
    for ev in t8.to_list():
        print(f"   [{ev['provenance']}] {ev['kind']:16} {ev['result']}  {ev['detail'][:40]}")
    print(f"   procedencia del run = {t8.provenance_of_run().value}")

    print("\nConclusion: aceptacion != confirmacion; sin envio propio no hay causalidad.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
