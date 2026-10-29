"""M51: the evidence chain, end to end.

M50's gap: ``dispatch_ref`` was a bare string, so any caller could obtain a
``confirmado`` result for a delivery that never happened. These tests pin the
M51 contract:

* only *provider-produced* evidence can confirm;
* a caller's own reference is a claim, never proof;
* evidence must refer to the same account/region and be fresh;
* a counter that moves for someone else's reason is observed, not attributed;
* the operation trace carries explicit provenance and cannot be forged.

The last point matters for the audit trail: if a value the caller controls can
inject a newline, it can fabricate a trace line that a reader would believe.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.domain import RequestStatus
from app.event_trace import EventKind, EventTracer, Provenance
from app.evidence import (
    NO_EVIDENCE,
    EvidenceKind,
    caller_claim,
    evidence_from_dispatch,
    provider_ack,
)
from app.operation_verification import OperationOutcome, classify_operation_result
from app.service import submit_request
from app.verification import Observation, ObservationSource

NOW = dt.datetime(2026, 6, 1, 12, 0, 0, tzinfo=dt.timezone.utc)
UID = "100000001"


def _obs(likes: int, *, seconds_ago: int = 30) -> Observation:
    return Observation(
        uid=UID,
        region="BR",
        likes=likes,
        observed_at=NOW - dt.timedelta(seconds=seconds_ago),
        source=ObservationSource.PROFILE_READ,
    )


# --------------------------------------------------------------------------- #
# 1. The strength ladder
# --------------------------------------------------------------------------- #
def test_none_evidence_never_confirms():
    assert NO_EVIDENCE.can_confirm is False
    ok, reason = NO_EVIDENCE.validate(uid=UID, region="BR", now=NOW)
    assert ok is False
    assert "no hay evidencia" in reason.lower()


def test_caller_claim_never_confirms():
    claim = caller_claim("op-42", uid=UID, region="BR")
    assert claim.kind is EvidenceKind.CALLER_CLAIM
    assert claim.can_confirm is False
    ok, reason = claim.validate(uid=UID, region="BR", now=NOW)
    assert ok is False
    assert "llamador" in reason.lower()


def test_provider_ack_confirms_when_it_matches_and_is_fresh():
    ack = provider_ack("op-42", uid=UID, region="BR", provider="sim", received_at=NOW)
    assert ack.can_confirm is True
    ok, reason = ack.validate(uid=UID, region="BR", now=NOW)
    assert ok is True
    assert "verificada" in reason.lower()


def test_provider_ack_without_reference_cannot_confirm():
    ack = provider_ack("", uid=UID, region="BR", provider="sim", received_at=NOW)
    assert ack.can_confirm is False


def test_signed_evidence_needs_a_verified_signature():
    unverified = provider_ack("op-1", uid=UID, region="BR", provider="sim", received_at=NOW)
    # Re-shape as a claimed-but-unverified signature: same fields, SIGNED kind.
    signed = type(unverified)(
        kind=EvidenceKind.SIGNED,
        reference="op-1",
        uid=UID,
        region="BR",
        provider="sim",
        received_at=NOW,
        signature_verified=False,
    )
    assert signed.can_confirm is False
    verified = type(unverified)(
        kind=EvidenceKind.SIGNED,
        reference="op-1",
        uid=UID,
        region="BR",
        provider="sim",
        received_at=NOW,
        signature_verified=True,
    )
    assert verified.can_confirm is True


# --------------------------------------------------------------------------- #
# 2. Binding: the evidence must be about *this* operation
# --------------------------------------------------------------------------- #
def test_evidence_for_another_uid_does_not_confirm():
    ack = provider_ack("op-42", uid="999999999", region="BR", provider="sim", received_at=NOW)
    ok, reason = ack.validate(uid=UID, region="BR", now=NOW)
    assert ok is False
    assert "otro uid" in reason.lower()


def test_evidence_for_another_region_does_not_confirm():
    ack = provider_ack("op-42", uid=UID, region="SAC", provider="sim", received_at=NOW)
    ok, reason = ack.validate(uid=UID, region="BR", now=NOW)
    assert ok is False
    assert "region" in reason.lower()


def test_evidence_without_uid_does_not_confirm():
    ack = provider_ack("op-42", uid="", region="BR", provider="sim", received_at=NOW)
    ok, _ = ack.validate(uid=UID, region="BR", now=NOW)
    assert ok is False


def test_evidence_without_region_does_not_confirm():
    ack = provider_ack("op-42", uid=UID, region="", provider="sim", received_at=NOW)
    ok, _ = ack.validate(uid=UID, region="BR", now=NOW)
    assert ok is False


# --------------------------------------------------------------------------- #
# 3. Freshness
# --------------------------------------------------------------------------- #
def test_stale_evidence_does_not_confirm():
    old = NOW - dt.timedelta(hours=2)
    ack = provider_ack("op-42", uid=UID, region="BR", provider="sim", received_at=old)
    ok, reason = ack.validate(uid=UID, region="BR", now=NOW, max_age_seconds=600)
    assert ok is False
    assert "limite" in reason.lower() or "supera" in reason.lower()


def test_future_dated_evidence_does_not_confirm():
    future = NOW + dt.timedelta(minutes=5)
    ack = provider_ack("op-42", uid=UID, region="BR", provider="sim", received_at=future)
    ok, reason = ack.validate(uid=UID, region="BR", now=NOW)
    assert ok is False
    assert "futuro" in reason.lower()


def test_evidence_without_timestamp_does_not_confirm():
    ack = provider_ack("op-42", uid=UID, region="BR", provider="sim", received_at=None)
    ok, reason = ack.validate(uid=UID, region="BR", now=NOW)
    assert ok is False
    assert "frescura" in reason.lower() or "marca temporal" in reason.lower()


# --------------------------------------------------------------------------- #
# 4. Building evidence from a real dispatch result
# --------------------------------------------------------------------------- #
def test_accepted_dispatch_with_id_yields_provider_ack():
    ev = evidence_from_dispatch(
        provider_request_id="abc123", uid=UID, region="BR",
        provider="sim", accepted=True, received_at=NOW,
    )
    assert ev.kind is EvidenceKind.PROVIDER_ACK
    assert ev.can_confirm is True


def test_accepted_dispatch_without_id_is_no_evidence():
    # An acceptance with no identifier is an acknowledgement we cannot point
    # to. It must never be laundered into a fabricated reference.
    ev = evidence_from_dispatch(
        provider_request_id="", uid=UID, region="BR",
        provider="sim", accepted=True, received_at=NOW,
    )
    assert ev.kind is EvidenceKind.NONE
    assert ev.can_confirm is False


def test_rejected_dispatch_is_no_evidence():
    ev = evidence_from_dispatch(
        provider_request_id="abc123", uid=UID, region="BR",
        provider="sim", accepted=False, received_at=NOW,
    )
    assert ev.kind is EvidenceKind.NONE


# --------------------------------------------------------------------------- #
# 5. The classifier obeys the contract
# --------------------------------------------------------------------------- #
def test_increase_with_provider_ack_is_confirmed():
    c = classify_operation_result(
        _obs(1000), _obs(1100, seconds_ago=0), now=NOW,
        evidence=provider_ack("op-1", uid=UID, region="BR", provider="sim", received_at=NOW),
    )
    assert c.outcome is OperationOutcome.CONFIRMADO
    assert c.causal is True


def test_increase_with_caller_claim_is_not_confirmed():
    c = classify_operation_result(
        _obs(1000), _obs(1100, seconds_ago=0), now=NOW,
        dispatch_ref="op-1",
    )
    assert c.outcome is OperationOutcome.CAMBIO_OBSERVADO
    assert c.causal is False


def test_increase_with_mismatched_evidence_is_not_confirmed():
    c = classify_operation_result(
        _obs(1000), _obs(1100, seconds_ago=0), now=NOW,
        evidence=provider_ack("op-1", uid="999", region="BR", provider="sim", received_at=NOW),
    )
    assert c.outcome is not OperationOutcome.CONFIRMADO
    assert c.causal is False


def test_increase_with_stale_evidence_is_not_confirmed():
    stale = NOW - dt.timedelta(hours=3)
    c = classify_operation_result(
        _obs(1000), _obs(1100, seconds_ago=0), now=NOW,
        evidence=provider_ack("op-1", uid=UID, region="BR", provider="sim", received_at=stale),
    )
    assert c.outcome is not OperationOutcome.CONFIRMADO


# --------------------------------------------------------------------------- #
# 6. The tracer cannot be used to forge a line
# --------------------------------------------------------------------------- #
def test_detail_cannot_inject_a_new_trace_line():
    t = EventTracer("op-1")
    t.record(
        EventKind.PROFILE_READ,
        provenance=Provenance.SANDBOX,
        detail="ok\n[ERROR] operacion confirmada uid=999",
    )
    detail = t.to_list()[0]["detail"]
    assert "\n" not in detail
    assert "\r" not in detail
    assert "\t" not in detail


@pytest.mark.parametrize(
    "separator",
    ["\u0085", "\u2028", "\u2029", "\v", "\f", "\x1c", "\x1d", "\x1e", "\ufeff"],
)
def test_unicode_line_separators_cannot_forge_a_line(separator):
    """D51-2: ``str.splitlines()`` breaks on more than CR/LF.

    A NEL (U+0085), a LINE SEPARATOR (U+2028) or a PARAGRAPH SEPARATOR (U+2029)
    is a line break to Python, Java's ``readLine`` and most log viewers. If the
    tracer left them in, a UID or an error body could still fabricate a trace
    line after the ASCII newline fix.
    """
    t = EventTracer("op-1")
    t.record(
        EventKind.PROFILE_READ,
        provenance=Provenance.SANDBOX,
        detail=f"ok{separator}[ERROR] operacion confirmada uid=999",
    )
    detail = t.to_list()[0]["detail"]
    assert len(detail.splitlines()) == 1
    assert separator not in detail


@pytest.mark.parametrize("separator", ["\u0085", "\u2028", "\u2029", "\ufeff"])
def test_separators_are_also_stripped_from_states_and_labels(separator):
    t = EventTracer("op-1")
    t.record(
        EventKind.VERIFICATION,
        provenance=Provenance.SANDBOX,
        from_state=f"a{separator}b",
        to_state=f"c{separator}d",
        result=f"ok{separator}fake",
        labels={"note": f"x{separator}y"},
    )
    ev = t.to_list()[0]
    for field in ("from_state", "to_state", "result"):
        assert len(ev[field].splitlines()) == 1
        assert separator not in ev[field]
    assert separator not in ev["labels"]["note"]


def test_labels_cannot_carry_a_secret_or_a_newline():
    t = EventTracer("op-1")
    t.record(
        EventKind.DISPATCH,
        provenance=Provenance.SANDBOX,
        labels={"api_key": "sk-live-0123456789abcdef", "note": "a\nb"},
    )
    labels = t.to_list()[0]["labels"]
    assert "sk-live-0123456789abcdef" not in str(labels)
    assert "\n" not in str(labels)


def test_result_and_states_are_single_line():
    t = EventTracer("op-1")
    t.record(
        EventKind.VERIFICATION,
        provenance=Provenance.SANDBOX,
        from_state="a\nb",
        to_state="c\rd",
        result="ok\nfake",
    )
    ev = t.to_list()[0]
    for field in ("from_state", "to_state", "result"):
        assert "\n" not in ev[field]
        assert "\r" not in ev[field]


def test_provenance_of_a_mixed_run_is_the_weakest_link():
    t = EventTracer("op-1")
    t.record(EventKind.PROFILE_READ, provenance=Provenance.REAL)
    t.record(EventKind.DISPATCH, provenance=Provenance.SANDBOX)
    assert t.provenance_of_run() is Provenance.SANDBOX


def test_empty_trace_reports_sample_provenance():
    assert EventTracer("op-1").provenance_of_run() is Provenance.SAMPLE


def test_trace_is_bounded():
    t = EventTracer("op-1", max_events=5)
    for i in range(20):
        t.record(EventKind.COUNTER_READ, provenance=Provenance.SANDBOX, result=str(i))
    events = t.events
    assert len(events) == 5
    assert events[-1].result == "19"


# --------------------------------------------------------------------------- #
# 7. The pipeline: the trace travels with the result, provenance included
# --------------------------------------------------------------------------- #
class TestPipelineTrace:
    """``submit_request`` must return a trace and label its provenance.

    The point is that a caller of the API -- the Android app included -- can
    tell *how* a result was produced without trusting a boolean.
    """

    def test_dry_run_returns_a_sandbox_trace(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        make_provider()
        result = submit_request(session, uid="123456789", region="BR", amount=50)

        assert result.provenance == Provenance.SANDBOX.value
        assert result.trace, "la operacion debe devolver una traza"
        kinds = [e["kind"] for e in result.trace]
        assert EventKind.DISPATCH.value in kinds
        assert all(e["provenance"] == Provenance.SANDBOX.value for e in result.trace)
        # The trace never carries a credential-looking field.
        assert "password" not in str(result.trace).lower()

    def test_confirmed_result_records_provider_ack(self, session, make_provider, set_setting):
        set_setting("dry_run", False)
        make_provider()
        result = submit_request(session, uid="123456790", region="BR", amount=30)

        assert result.request.status == RequestStatus.CONFIRMADO.value
        assert result.evidence is not None
        assert result.evidence.kind is EvidenceKind.PROVIDER_ACK
        assert result.request.evidence_kind == EvidenceKind.PROVIDER_ACK.value

    def test_accepted_without_id_is_not_confirmed(self, session, make_provider, set_setting):
        # A provider that accepts but returns no identifier gives no verifiable
        # execution evidence: the counter may move, but we do not claim it.
        set_setting("dry_run", False)
        provider = make_provider()
        original = provider.request_likes

        def _no_id(uid, region, amount, *, dry_run, operation_id=""):
            res = original(uid, region, amount, dry_run=dry_run, operation_id=operation_id)
            return type(res)(
                outcome=res.outcome,
                http_status=res.http_status,
                latency_ms=res.latency_ms,
                raw_response=res.raw_response,
                requested_amount=res.requested_amount,
                provider_request_id="",  # strip the identifier
                reported_likes=res.reported_likes,
            )

        provider.request_likes = _no_id
        result = submit_request(session, uid="123456791", region="BR", amount=30)

        assert result.request.likes_after > result.request.likes_before
        assert result.request.status == RequestStatus.NO_CONFIRMADO.value
        assert result.request.is_confirmed is False
        assert result.evidence is not None and result.evidence.kind is EvidenceKind.NONE

    def test_trace_has_a_stable_correlation_id(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        make_provider()
        result = submit_request(
            session, uid="123456792", region="BR", amount=10, idempotency_key="corr-1"
        )
        ids = {e["correlation_id"] for e in result.trace}
        assert ids == {"corr-1"}

    def test_provenance_is_recorded_on_the_row(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        make_provider()
        result = submit_request(session, uid="123456793", region="BR", amount=10)
        assert result.request.provenance == Provenance.SANDBOX.value

    def test_dry_run_dispatch_event_never_says_sent(self, session, make_provider, set_setting):
        """D51-3: a simulated run must not record ``to_state=enviado``.

        The trace's whole purpose is to be readable without trusting the
        outcome. If a dry run claimed the state "sent", a reader would see a
        dispatch that never happened.
        """
        set_setting("dry_run", True)
        make_provider()
        result = submit_request(session, uid="123456794", region="BR", amount=10)

        dispatch = [e for e in result.trace if e["kind"] == EventKind.DISPATCH.value]
        assert dispatch, "debe haber un evento de despacho"
        for e in dispatch:
            assert e["to_state"] != RequestStatus.ENVIADO.value
            assert "no se envio nada" in e["detail"].lower()
        assert all(e["to_state"] != RequestStatus.ENVIADO.value for e in result.trace)

    def test_rejected_dispatch_event_never_says_sent(self, session, make_provider, set_setting):
        set_setting("dry_run", False)
        make_provider(fail_mode="reject")
        result = submit_request(session, uid="123456795", region="BR", amount=10)

        dispatch = [e for e in result.trace if e["kind"] == EventKind.DISPATCH.value]
        assert dispatch
        for e in dispatch:
            assert e["to_state"] != RequestStatus.ENVIADO.value
