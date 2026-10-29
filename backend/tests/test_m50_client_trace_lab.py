"""Mission 50: the trace lab, the dispatch-evidence rule, and the lab states.

Three findings are pinned here:

1. **D50-1 (the new discrepancy).** The classifier confirmed causality from two
   independent readings *even when no dispatch had happened*. A counter that
   rises because another player sent likes was reported as our delivery. Fixed:
   causality now requires an evidenced dispatch (``dispatch_ref``).

2. **The tracer's provenance rule.** A trace reports the *weakest* provenance it
   saw: a run mixing a sandbox read with anything else is never reported as a
   real integration.

3. **The lab's new states.** The read path treats a missing profile as "no
   profile" (never a zero counter) and surfaces an identity mismatch.
"""

from __future__ import annotations

import datetime as dt

from app.counter_source import observe_counter
from app.event_trace import EventKind, EventTracer, Provenance
from app.evidence import EvidenceKind, NO_EVIDENCE, caller_claim, provider_ack
from app.operation_verification import OperationOutcome, classify_operation_result
from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
from app.profile_source import HttpProfileSource
from app.verification import Observation, ObservationSource

NOW = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
UID = "100000001"
KEY = "profile-sandbox-key-not-a-secret"


def _obs(likes, *, seconds_ago=30, region="BR", source=ObservationSource.PROFILE_READ):
    return Observation(
        uid=UID, region=region, likes=likes, source=source,
        observed_at=NOW - dt.timedelta(seconds=seconds_ago),
    )


# --------------------------------------------------------------------------- #
# 1. D50-1 — causality requires an evidenced dispatch
# --------------------------------------------------------------------------- #
def test_increase_without_dispatch_evidence_is_not_confirmed():
    c = classify_operation_result(_obs(1000), _obs(1100, seconds_ago=0), now=NOW)
    assert c.outcome is OperationOutcome.CAMBIO_OBSERVADO
    assert c.causal is False
    assert c.delta == 100
    assert "no hay evidencia de un envio" in " ".join(c.reasons).lower()


def test_same_increase_with_dispatch_evidence_is_confirmed():
    # M51 tightened the contract: only *provider-produced* evidence confirms.
    # A provider acknowledgement tied to the same uid/region and fresh is the
    # strongest evidence available today.
    c = classify_operation_result(
        _obs(1000),
        _obs(1100, seconds_ago=0),
        now=NOW,
        evidence=provider_ack("op-42", uid=UID, region="BR", provider="sim", received_at=NOW),
    )
    assert c.outcome is OperationOutcome.CONFIRMADO
    assert c.causal is True
    assert c.dispatch_ref == "op-42"
    assert c.evidence is not None and c.evidence.kind is EvidenceKind.PROVIDER_ACK


def test_caller_supplied_reference_never_confirms():
    # The M50 gap: a bare dispatch_ref is whatever the caller typed. It must not
    # produce a confirmation on its own (see tests/test_m51_evidence_chain.py).
    c = classify_operation_result(
        _obs(1000), _obs(1100, seconds_ago=0), now=NOW, dispatch_ref="op-42"
    )
    assert c.outcome is OperationOutcome.CAMBIO_OBSERVADO
    assert c.causal is False
    assert c.evidence is not None and c.evidence.kind is EvidenceKind.CALLER_CLAIM


def test_independent_event_increase_is_never_our_delivery():
    # The counter moved because someone else acted; we must not claim it.
    c = classify_operation_result(_obs(1000), _obs(1500, seconds_ago=0), now=NOW)
    assert c.outcome is OperationOutcome.CAMBIO_OBSERVADO
    assert c.causal is False


def test_sin_cambio_is_unaffected_by_dispatch_evidence():
    c = classify_operation_result(
        _obs(1000), _obs(1000, seconds_ago=0), now=NOW, dispatch_ref="op-1"
    )
    assert c.outcome is OperationOutcome.SIN_CAMBIO
    assert c.causal is False


def test_classification_reports_dispatch_ref_when_present():
    c = classify_operation_result(
        _obs(1000),
        _obs(1100, seconds_ago=0),
        now=NOW,
        evidence=provider_ack("op-9", uid=UID, region="BR", provider="sim", received_at=NOW),
    )
    assert c.to_dict()["dispatch_ref"] == "op-9"
    assert c.to_dict()["evidence"]["kind"] == "provider_ack"


# --------------------------------------------------------------------------- #
# 2. The tracer: provenance is explicit and never overstated
# --------------------------------------------------------------------------- #
def test_tracer_records_the_required_fields():
    t = EventTracer("op-1")
    ev = t.record(
        EventKind.DISPATCH,
        provenance=Provenance.SANDBOX,
        from_state="solicitado",
        to_state="enviado",
        result="accepted",
        duration_ms=12,
        labels={"region": "BR"},
    )
    assert ev.kind is EventKind.DISPATCH
    assert ev.correlation_id == "op-1"
    assert ev.from_state == "solicitado" and ev.to_state == "enviado"
    assert ev.duration_ms == 12
    assert ev.labels == (("region", "BR"),)


def test_tracer_redacts_credentials_in_detail_and_labels():
    t = EventTracer("op-1")
    ev = t.record(
        EventKind.ERROR,
        provenance=Provenance.REAL,
        detail='Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123',
        labels={"api_key": "sk-live-0123456789abcdefghij"},
    )
    blob = ev.to_dict()
    assert "abcdefghijklmnopqrstuvwxyz0123" not in str(blob)
    assert "sk-live-0123456789abcdefghij" not in str(blob)
    assert "<redactado>" in str(blob)


def test_provenance_of_run_is_the_weakest_link():
    t = EventTracer("op-1")
    t.record(EventKind.COUNTER_READ, provenance=Provenance.REAL)
    t.record(EventKind.DISPATCH, provenance=Provenance.SANDBOX)
    assert t.provenance_of_run() is Provenance.SANDBOX


def test_all_real_events_report_a_real_run():
    t = EventTracer("op-1")
    t.record(EventKind.COUNTER_READ, provenance=Provenance.REAL)
    t.record(EventKind.DISPATCH, provenance=Provenance.REAL)
    assert t.provenance_of_run() is Provenance.REAL


def test_empty_trace_is_a_sample_not_real():
    assert EventTracer("op-1").provenance_of_run() is Provenance.SAMPLE


def test_tracer_is_bounded():
    t = EventTracer("op-1", max_events=3)
    for i in range(5):
        t.record(EventKind.PROFILE_READ, provenance=Provenance.SANDBOX, result=str(i))
    assert len(t.events) == 3
    assert [e.result for e in t.events] == ["2", "3", "4"]


# --------------------------------------------------------------------------- #
# 3. The lab states, driven through the real read path
# --------------------------------------------------------------------------- #
def _read(*, mode="ok", likes=1000, region="BR"):
    state = ProfileSandboxState(uid=UID, likes=likes, region=region, mode=mode)
    with ProfileSandbox(state) as box:
        source = HttpProfileSource(base_url=box.base_url, api_key=KEY)
        fetch = source.fetch(UID, region)
    return fetch, observe_counter(fetch, uid=UID, region=region)


def test_missing_profile_is_never_a_zero_counter():
    fetch, cand = _read(mode="not_found")
    assert not fetch.found
    assert cand.likes is None
    assert cand.eligible_for_confirmation is False


def test_wrong_account_is_refused_by_identity():
    fetch, cand = _read(mode="wrong_account")
    assert cand.eligible_for_confirmation is False
    assert "otro UID" in cand.reason


def test_wrong_region_is_surfaced_not_hidden():
    fetch, cand = _read(mode="wrong_region")
    # The UID still matches, so the reading is usable; the region difference is
    # reported, not silently resolved.
    assert cand.eligible_for_confirmation is True
    assert cand.region != cand.requested_region


def test_valid_profile_round_trips_through_the_real_path():
    fetch, cand = _read()
    assert cand.eligible_for_confirmation is True
    assert cand.likes == 1000
    obs = cand.to_observation()
    assert obs is not None and obs.is_independent
