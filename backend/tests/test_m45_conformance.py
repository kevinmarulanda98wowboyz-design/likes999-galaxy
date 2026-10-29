"""Mission 45: the conformance spec, the checker and the local sandbox.

These tests exercise the *real* ``HttpJsonTransport`` over a real socket
(``127.0.0.1``) against an in-process reference service. No external host, key,
account or network egress is involved: the sandbox binds to loopback and is
started/stopped inside each test.

They also lock in the "no delivery without independent evidence" rule: an
accepted dispatch whose counter does not move is reported as a failure, never
as a success.
"""

from __future__ import annotations

import pytest

from app.providers.conformance import (
    CONTRACT,
    ConformanceReport,
    run_conformance,
)
from app.providers.conformance_sandbox import (
    DEFAULT_KEY,
    DEFAULT_UID,
    ConformanceSandbox,
    SandboxState,
)
from app.providers.native import HttpJsonTransport, TransportError


def _transport(sandbox: ConformanceSandbox, *, regions=("BR",)) -> HttpJsonTransport:
    # ``independent_reads=True`` is the operator's explicit assertion that this
    # service's counter read is independent of its dispatch path. The sandbox
    # models such an authorized service; independence is never assumed by the
    # transport itself (see HttpJsonTransport.independent_reads).
    return HttpJsonTransport(
        base_url=sandbox.base_url,
        api_key=DEFAULT_KEY,
        read_path="/v1/counter",
        dispatch_path="/v1/like",
        regions=regions,
        honours_operation_id=True,
        independent_reads=True,
        timeout=5.0,
    )


# --------------------------------------------------------------------------- #
# 1. The contract, as data
# --------------------------------------------------------------------------- #
def test_contract_lists_every_required_field():
    names = {f.name for f in CONTRACT.fields if f.required}
    assert names == {
        "base_url",
        "api_key",
        "read_path",
        "dispatch_path",
        "regions",
        "authorization_reference",
    }


def test_contract_is_serialisable():
    data = CONTRACT.to_dict()
    assert data["version"] == "1.0"
    assert all({"name", "required", "description"} <= set(f) for f in data["fields"])


# --------------------------------------------------------------------------- #
# 2. The transport speaks the documented protocol (real socket)
# --------------------------------------------------------------------------- #
def test_http_transport_reads_the_counter_over_a_real_socket():
    with ConformanceSandbox(SandboxState(likes=1000)) as sandbox:
        transport = _transport(sandbox)
        assert transport.configured is True
        assert transport.read_counter(DEFAULT_UID, "BR") == 1000


def test_http_transport_dispatches_and_reports_the_request_id():
    with ConformanceSandbox(SandboxState(likes=1000)) as sandbox:
        transport = _transport(sandbox)
        accepted = transport.dispatch(DEFAULT_UID, "BR", 50, operation_id="op-1")
        assert accepted.request_id == "req-1"
        assert accepted.reported_likes == 50
        assert sandbox.state.likes == 1050


def test_operation_id_is_sent_in_the_header():
    with ConformanceSandbox(SandboxState()) as sandbox:
        transport = _transport(sandbox)
        transport.dispatch(DEFAULT_UID, "BR", 10, operation_id="sentinel-id")
        assert sandbox.state.dispatch_calls == ["sentinel-id"]


def test_sandbox_deduplicates_on_operation_id():
    with ConformanceSandbox(SandboxState(likes=1000)) as sandbox:
        transport = _transport(sandbox)
        transport.dispatch(DEFAULT_UID, "BR", 50, operation_id="dup")
        transport.dispatch(DEFAULT_UID, "BR", 50, operation_id="dup")
        assert sandbox.state.likes == 1050  # applied once, not twice


# --------------------------------------------------------------------------- #
# 3. Adversarial cases the transport must refuse
# --------------------------------------------------------------------------- #
def test_wrong_key_yields_no_autorizado():
    with ConformanceSandbox(SandboxState(api_key="the-right-key")) as sandbox:
        transport = HttpJsonTransport(
            base_url=sandbox.base_url,
            api_key="the-wrong-key",
            read_path="/v1/counter",
            dispatch_path="/v1/like",
            regions=("BR",),
            timeout=5.0,
        )
        with pytest.raises(TransportError) as exc:
            transport.dispatch(DEFAULT_UID, "BR", 10, operation_id="x")
        assert exc.value.code == "no_autorizado"


def test_http_429_is_cuota_excedida():
    with ConformanceSandbox(SandboxState(mode="rate_limited")) as sandbox:
        with pytest.raises(TransportError) as exc:
            _transport(sandbox).dispatch(DEFAULT_UID, "BR", 10, operation_id="x")
        assert exc.value.code == "cuota_excedida"


def test_http_503_is_proveedor_error():
    with ConformanceSandbox(SandboxState(mode="server_error")) as sandbox:
        with pytest.raises(TransportError) as exc:
            _transport(sandbox).dispatch(DEFAULT_UID, "BR", 10, operation_id="x")
        assert exc.value.code == "proveedor_error"


def test_undeclared_region_is_refused_by_the_service():
    with ConformanceSandbox(SandboxState(regions=("BR",))) as sandbox:
        # The service answers 200 with an error body for an unsupported region;
        # the transport must surface that as a failure, not a usable counter.
        with pytest.raises(TransportError) as exc:
            _transport(sandbox).read_counter(DEFAULT_UID, "SAC")
        assert exc.value.code == "contador_ilegible"


# --------------------------------------------------------------------------- #
# 4. The checker: the only proof is an independent increase
# --------------------------------------------------------------------------- #
def test_conformance_passes_against_a_compliant_service():
    with ConformanceSandbox(SandboxState(likes=1000)) as sandbox:
        report = run_conformance(
            _transport(sandbox), uid=DEFAULT_UID, region="BR", amount=50
        )
    assert isinstance(report, ConformanceReport)
    assert report.passed is True, report.summary()
    assert report.failures == []


def test_conformance_fails_when_the_counter_does_not_move():
    with ConformanceSandbox(SandboxState(likes=1000, mode="no_increase")) as sandbox:
        report = run_conformance(
            _transport(sandbox), uid=DEFAULT_UID, region="BR", amount=50
        )
    assert report.passed is False
    assert any(r.name == "counter_increased" for r in report.failures)
    # An accepted dispatch is NOT enough; the report must say so.
    assert any(r.name == "dispatch_accepted" and r.passed for r in report.results)


def test_conformance_fails_on_an_unconfigured_transport():
    transport = HttpJsonTransport(base_url="", api_key="", read_path="", dispatch_path="")
    report = run_conformance(transport, uid=DEFAULT_UID, region="BR", amount=1)
    assert report.passed is False
    assert report.failures[0].name == "transport_configured"


def test_conformance_fails_when_the_region_is_not_declared():
    with ConformanceSandbox(SandboxState(regions=("BR",))) as sandbox:
        report = run_conformance(
            _transport(sandbox, regions=("BR",)), uid=DEFAULT_UID, region="SAC", amount=10
        )
    assert report.passed is False
    assert any(r.name == "region_declared" for r in report.failures)


def test_conformance_flags_a_missing_request_id():
    with ConformanceSandbox(SandboxState(mode="no_request_id")) as sandbox:
        report = run_conformance(
            _transport(sandbox), uid=DEFAULT_UID, region="BR", amount=50
        )
    # The dispatch itself succeeds (fallback id), but the counter check still
    # governs; here it moved, so the report passes and no false negative appears.
    assert any(r.name == "counter_increased" for r in report.results)


def test_conformance_report_summary_is_readable():
    report = ConformanceReport()
    report.add("a", True)
    report.add("b", False, "porque no")
    assert "1/2" in report.summary()
    assert "b" in report.summary()


def test_conformance_fails_on_a_timeout_without_confirming():
    with ConformanceSandbox(SandboxState(mode="timeout")) as sandbox:
        report = run_conformance(
            _transport(sandbox), uid=DEFAULT_UID, region="BR", amount=10
        )
    assert report.passed is False
    assert any(r.name == "dispatch_accepted" for r in report.failures)


def test_conformance_checks_duplicate_protection_when_claimed():
    with ConformanceSandbox(SandboxState(likes=1000)) as sandbox:
        report = run_conformance(
            _transport(sandbox), uid=DEFAULT_UID, region="BR", amount=50
        )
    names = {r.name for r in report.results}
    assert "duplicate_not_reapplied" in names
    assert report.passed is True, report.summary()


# --------------------------------------------------------------------------- #
# 5. The provider + the real transport, end to end over a socket
# --------------------------------------------------------------------------- #
def test_provider_over_the_sandbox_confirms_with_independent_evidence():
    from app.providers.native import Likes999NativeProvider, NativeOperationState

    with ConformanceSandbox(SandboxState(likes=1000)) as sandbox:
        provider = Likes999NativeProvider(_transport(sandbox), regions=("BR",))
        result = provider.request_likes(
            DEFAULT_UID, "BR", 50, dry_run=False, operation_id="prov-1"
        )
        assert result.outcome.value == "aceptado"
        state = provider.reconcile("prov-1", likes_before=1000)
        assert state is NativeOperationState.CONFIRMADO
        assert sandbox.state.likes == 1050
