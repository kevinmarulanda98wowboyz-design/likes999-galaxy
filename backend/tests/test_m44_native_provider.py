"""Mission 44: the native LIKES 999 provider.

Covers the lifecycle (create/process), provider-level idempotency, success,
rejection, a full queue, an uncertain timeout/5xx (never auto-retried), an
HTTP 200 carrying an error body, secret non-leakage, and independent
confirmation. All transports here are fakes: no test touches a network.
"""

from __future__ import annotations

import threading
import time

import pytest

from app.domain import ProviderOutcome
from app.providers.base import ProviderError
from app.providers.native import (
    DispatchTransport,
    HttpJsonTransport,
    Likes999NativeProvider,
    NativeOperationState,
    NullTransport,
    TransportAccepted,
    TransportError,
)


# --------------------------------------------------------------------------- #
# Fake transports
# --------------------------------------------------------------------------- #
class AcceptingTransport(DispatchTransport):
    name = "accepting"
    configured = True
    independent_reads = True
    regions = ("BR",)

    def __init__(self, *, delta: int | None = None) -> None:
        self.counter = 1000
        self.calls: list[str] = []
        self.delta = delta

    def read_counter(self, uid: str, region: str) -> int:
        return self.counter

    def dispatch(self, uid, region, amount, *, operation_id):
        self.calls.append(operation_id)
        self.counter += self.delta if self.delta is not None else amount
        return TransportAccepted(
            request_id=f"req-{len(self.calls)}",
            reported_likes=amount,
            http_status=200,
            raw={"success": True, "token": "should-be-redacted"},
        )


class RejectingTransport(DispatchTransport):
    name = "rejecting"
    configured = True
    independent_reads = True
    regions = ("BR",)

    def __init__(self, code="cuota_excedida", status=429) -> None:
        self.code = code
        self.status = status
        self.calls = 0

    def read_counter(self, uid, region):
        return 1000

    def dispatch(self, uid, region, amount, *, operation_id):
        self.calls += 1
        raise TransportError(self.code, "rechazado", http_status=self.status)


class UncertainTransport(DispatchTransport):
    name = "uncertain"
    configured = True
    independent_reads = True
    regions = ("BR",)

    def __init__(self, code="timeout") -> None:
        self.code = code
        self.calls = 0

    def read_counter(self, uid, region):
        return 1000

    def dispatch(self, uid, region, amount, *, operation_id):
        self.calls += 1
        raise TransportError(self.code, "resultado incierto")


class NonIndependentTransport(AcceptingTransport):
    name = "non-independent"
    independent_reads = False


def _native(transport, **kwargs):
    return Likes999NativeProvider(transport, regions=("BR",), **kwargs)


# --------------------------------------------------------------------------- #
# 1. Create and process
# --------------------------------------------------------------------------- #
def test_accepting_transport_yields_accepted_and_records_state():
    transport = AcceptingTransport()
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="op-1")

    assert result.outcome is ProviderOutcome.ACEPTADO
    assert result.provider_request_id == "req-1"
    assert result.reported_likes == 50
    assert provider.operation_state("op-1") is NativeOperationState.ACEPTADO
    assert transport.calls == ["op-1"]


def test_dry_run_never_touches_the_transport():
    transport = AcceptingTransport()
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 50, dry_run=True)

    assert result.outcome is ProviderOutcome.SIMULADO
    assert transport.calls == []


def test_operation_id_is_generated_when_not_supplied():
    provider = _native(AcceptingTransport())

    result = provider.request_likes("123456789", "BR", 10, dry_run=False)

    assert result.outcome is ProviderOutcome.ACEPTADO
    assert result.raw_response["operation_id"]


# --------------------------------------------------------------------------- #
# 2. Idempotency / duplicates
# --------------------------------------------------------------------------- #
def test_same_operation_id_does_not_resend():
    transport = AcceptingTransport()
    provider = _native(transport)

    first = provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="dup")
    second = provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="dup")

    assert transport.calls == ["dup"]
    assert first.provider_request_id == second.provider_request_id
    assert second.raw_response["replay"] is True


def test_repeated_uncertain_operation_is_never_resent():
    transport = UncertainTransport()
    provider = _native(transport)

    first = provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="unc")
    second = provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="unc")

    assert transport.calls == 1
    assert first.outcome is ProviderOutcome.ERROR
    assert provider.operation_state("unc") is NativeOperationState.INCIERTO
    assert second.outcome is ProviderOutcome.ERROR


# --------------------------------------------------------------------------- #
# 3. Success, rejection, limit exceeded
# --------------------------------------------------------------------------- #
def test_rejection_is_confirmed_failure():
    transport = RejectingTransport()
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="rej")

    assert result.outcome is ProviderOutcome.RECHAZADO
    assert result.error_code == "cuota_excedida"
    assert provider.operation_state("rej") is NativeOperationState.RECHAZADO


def test_full_queue_is_refused():
    provider = _native(AcceptingTransport(), max_concurrency=1, max_queue=0)
    provider._pending = 1  # pretend one operation is already in flight

    with pytest.raises(ProviderError) as exc:
        provider.request_likes("123456789", "BR", 10, dry_run=False)

    assert exc.value.code == "cola_llena"


def test_queue_depth_returns_to_zero_after_dispatch():
    provider = _native(AcceptingTransport())

    provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="q1")

    assert provider.queue_depth == 0


def test_concurrency_cap_is_respected():
    class SlowTransport(AcceptingTransport):
        def dispatch(self, uid, region, amount, *, operation_id):
            time.sleep(0.05)
            return super().dispatch(uid, region, amount, operation_id=operation_id)

    provider = _native(SlowTransport(), max_concurrency=2, max_queue=8)
    threads = [
        threading.Thread(
            target=provider.request_likes,
            args=("123456789", "BR", 1),
            kwargs={"dry_run": False, "operation_id": f"c{i}"},
        )
        for i in range(6)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert provider.peak_in_flight <= 2


# --------------------------------------------------------------------------- #
# 4. Timeout / 5xx are uncertain
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("code", ["timeout", "proveedor_error", "servicio_no_disponible"])
def test_uncertain_failures_are_never_confirmed(code):
    transport = UncertainTransport(code=code)
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="u")

    assert result.outcome is ProviderOutcome.ERROR
    assert provider.operation_state("u") is NativeOperationState.INCIERTO
    # Uncertain operations can never be confirmed by the provider's own word.
    assert provider.operation_state("u") is not NativeOperationState.CONFIRMADO


# --------------------------------------------------------------------------- #
# 5. HTTP 200 with an error body (via the real HttpJsonTransport + a fake client)
# --------------------------------------------------------------------------- #
class _FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class _FakeClient:
    def __init__(self, response):
        self._response = response

    def post(self, *args, **kwargs):
        return self._response

    def get(self, *args, **kwargs):
        return self._response


def _http_transport(response):
    return HttpJsonTransport(
        base_url="https://provider.invalid",
        api_key="placeholder",
        read_path="/check",
        dispatch_path="/like",
        regions=("BR",),
        client=_FakeClient(response),
    )


def test_http_200_with_error_body_is_a_rejection():
    transport = _http_transport(_FakeResponse(200, {"success": False, "error": "AUTH_001"}))
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="eb")

    assert result.outcome is ProviderOutcome.RECHAZADO
    assert result.outcome is not ProviderOutcome.ACEPTADO
    assert result.error_code == "no_autorizado"


def test_http_200_with_success_is_accepted():
    transport = _http_transport(
        _FakeResponse(200, {"success": True, "request_id": "x1", "likes_enviados": 10})
    )
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="ok")

    assert result.outcome is ProviderOutcome.ACEPTADO
    assert result.provider_request_id == "x1"
    assert result.reported_likes == 10


def test_http_429_is_rejected_safe():
    transport = _http_transport(_FakeResponse(429, {"error": "rate"}))
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="r")

    assert result.outcome is ProviderOutcome.RECHAZADO
    assert result.error_code == "cuota_excedida"


def test_http_500_is_uncertain():
    transport = _http_transport(_FakeResponse(503, {"error": "down"}))
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="s")

    assert result.outcome is ProviderOutcome.ERROR
    assert provider.operation_state("s") is NativeOperationState.INCIERTO


def test_http_transport_is_inert_until_fully_configured():
    transport = HttpJsonTransport(base_url="https://x.invalid", api_key="k")

    assert transport.configured is False
    provider = _native(transport)
    assert provider.configured is False

    with pytest.raises(ProviderError) as exc:
        provider.request_likes("123456789", "BR", 10, dry_run=False)

    assert exc.value.code == "salida_no_configurada"


# --------------------------------------------------------------------------- #
# 6. Secret non-leakage
# --------------------------------------------------------------------------- #
def test_transport_secrets_are_redacted_in_raw_response():
    transport = AcceptingTransport()
    provider = _native(transport)

    result = provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="sec")

    assert "should-be-redacted" not in str(result.raw_response)
    assert result.raw_response["token"] == "<redactado>"


def test_api_key_is_never_exposed_by_describe():
    transport = _http_transport(_FakeResponse(200, {"likes": 5}))
    provider = _native(transport)

    assert "placeholder" not in str(provider.describe())


# --------------------------------------------------------------------------- #
# 7. Independent confirmation
# --------------------------------------------------------------------------- #
def test_reconcile_confirms_only_with_an_independent_increase():
    transport = AcceptingTransport()
    provider = _native(transport)
    provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="conf")

    state = provider.reconcile("conf", likes_before=1000)

    assert state is NativeOperationState.CONFIRMADO


def test_reconcile_without_an_increase_does_not_confirm():
    transport = AcceptingTransport(delta=0)  # accepts, but the counter does not move
    provider = _native(transport)
    provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="noconf")

    state = provider.reconcile("noconf", likes_before=1000)

    assert state is not NativeOperationState.CONFIRMADO


def test_reconcile_is_refused_without_independent_reads():
    transport = NonIndependentTransport()
    provider = _native(transport)
    provider.request_likes("123456789", "BR", 50, dry_run=False, operation_id="ni")

    state = provider.reconcile("ni", likes_before=1000)

    assert state is not NativeOperationState.CONFIRMADO


# --------------------------------------------------------------------------- #
# 8. Fail-closed, validation and status query
# --------------------------------------------------------------------------- #
def test_null_transport_refuses_every_real_dispatch():
    provider = _native(NullTransport())

    assert provider.performs_real_side_effects is False
    with pytest.raises(ProviderError) as exc:
        provider.request_likes("123456789", "BR", 10, dry_run=False)

    assert exc.value.code == "salida_no_configurada"


def test_undeclared_region_is_refused():
    provider = _native(AcceptingTransport())

    with pytest.raises(ProviderError) as exc:
        provider.request_likes("123456789", "SAC", 10, dry_run=False)

    assert exc.value.code == "region_no_soportada"


def test_invalid_uid_is_refused_before_dispatch():
    transport = AcceptingTransport()
    provider = _native(transport)

    with pytest.raises(ProviderError) as exc:
        provider.request_likes("not-a-uid", "BR", 10, dry_run=False)

    assert exc.value.code == "uid_invalido"
    assert transport.calls == []


def test_status_query_reports_the_recorded_state():
    provider = _native(AcceptingTransport())
    provider.request_likes("123456789", "BR", 10, dry_run=False, operation_id="sq")

    status = provider.query_status("sq")

    assert status.state == "aceptado"
    assert provider.query_status("unknown").state == "desconocido"


def test_read_counter_requires_a_configured_transport():
    provider = _native(NullTransport())

    with pytest.raises(ProviderError) as exc:
        provider.read_counter("123456789", "BR")

    assert exc.value.code == "lectura_no_disponible"


# --------------------------------------------------------------------------- #
# 9. End-to-end through the pipeline (service.submit_request)
# --------------------------------------------------------------------------- #
def _activate(provider, set_setting):
    from app.providers import register

    register(provider)
    set_setting("active_provider", provider.key)


def test_pipeline_confirms_a_native_dispatch_with_independent_evidence(
    session, set_setting, temp_db
):
    """A real (fake-transport) native dispatch is confirmed only by the delta."""
    from app.service import submit_request

    provider = _native(AcceptingTransport())
    # The pipeline only performs a real dispatch when the adapter is authorized
    # *and* names the authorization; both are set here for the test.
    provider.authorized = True
    provider.authorization_reference = "test-fixture"
    _activate(provider, set_setting)
    set_setting("dry_run", False)

    result = submit_request(
        session,
        uid="123456789",
        region="BR",
        amount=50,
        force_dry_run=False,
        idempotency_key="e2e-native-1",
    )

    assert result.accepted is True
    assert result.request.status == "confirmado"
    assert result.request.likes_before == 1000
    assert result.request.likes_after == 1050
    assert result.request.likes_added == 50


def test_pipeline_keeps_native_dispatch_uncertain_on_timeout(
    session, set_setting, temp_db
):
    from app.service import submit_request

    provider = _native(UncertainTransport("timeout"))
    provider.authorized = True
    provider.authorization_reference = "test-fixture"
    _activate(provider, set_setting)
    set_setting("dry_run", False)

    result = submit_request(
        session,
        uid="123456789",
        region="BR",
        amount=10,
        force_dry_run=False,
        idempotency_key="e2e-native-2",
    )

    # A timeout is never a confirmed failure and never a success.
    assert result.request.status == "incierto"
    assert result.request.status not in {"confirmado", "fallido"}


def test_pipeline_refuses_native_dispatch_without_authorization(
    session, set_setting, temp_db
):
    from app.service import submit_request

    transport = AcceptingTransport()
    provider = _native(transport)  # authorized defaults to False
    _activate(provider, set_setting)
    set_setting("dry_run", False)

    result = submit_request(
        session, uid="123456789", region="BR", amount=10, force_dry_run=False
    )

    assert result.accepted is False
    assert result.rejection_code == "proveedor_no_autorizado"
    assert transport.calls == []


def test_pipeline_dry_run_never_touches_the_native_transport(
    session, set_setting, temp_db
):
    from app.service import submit_request

    transport = AcceptingTransport()
    provider = _native(transport)
    _activate(provider, set_setting)

    result = submit_request(
        session, uid="123456789", region="BR", amount=10, force_dry_run=True
    )

    assert result.request.status == "simulado"
    assert transport.calls == []


def test_idempotency_key_maps_to_the_same_native_operation(
    session, set_setting, temp_db
):
    """A duplicate request returns the original and sends nothing new."""
    from app.service import submit_request

    transport = AcceptingTransport()
    provider = _native(transport)
    provider.authorized = True
    provider.authorization_reference = "test-fixture"
    _activate(provider, set_setting)
    set_setting("dry_run", False)

    first = submit_request(
        session,
        uid="123456789",
        region="BR",
        amount=10,
        force_dry_run=False,
        idempotency_key="dup-native",
    )
    second = submit_request(
        session,
        uid="123456789",
        region="BR",
        amount=10,
        force_dry_run=False,
        idempotency_key="dup-native",
    )

    assert second.accepted is False
    assert second.rejection_code == "idempotencia_duplicada"
    assert second.request.id == first.request.id
    assert len(transport.calls) == 1


# --------------------------------------------------------------------------- #
# 10. Configuration wiring (build_native_provider)
# --------------------------------------------------------------------------- #
_PROVIDER_FIELDS = (
    "active_provider",
    "provider_base_url",
    "provider_api_key",
    "provider_read_path",
    "provider_dispatch_path",
    "provider_regions",
    "provider_authorization_reference",
)


@pytest.fixture()
def configured_settings():
    from app.config import settings

    saved = {name: getattr(settings, name) for name in _PROVIDER_FIELDS}

    def _set(**values):
        for name in _PROVIDER_FIELDS:
            object.__setattr__(settings, name, values.get(name, ""))
        if "provider_regions" not in values:
            object.__setattr__(settings, "provider_regions", [])

    yield _set

    for name, value in saved.items():
        object.__setattr__(settings, name, value)


def test_build_native_returns_none_when_not_active(configured_settings):
    from app.providers import build_native_provider

    configured_settings(active_provider="simulated")

    assert build_native_provider() is None


def test_build_native_without_transport_is_inert(configured_settings):
    from app.providers import build_native_provider, dispatch_allowed

    configured_settings(active_provider="native")

    provider = build_native_provider()
    assert isinstance(provider, Likes999NativeProvider)
    assert provider.configured is False
    assert provider.performs_real_side_effects is False
    # The provider itself refuses, even though the coarse gate lets dry-run by.
    with pytest.raises(ProviderError) as exc:
        provider.request_likes("123456789", "BR", 10, dry_run=False)
    assert exc.value.code == "salida_no_configurada"


def test_build_native_with_transport_but_no_authorization_is_gated(
    configured_settings,
):
    from app.providers import build_native_provider, dispatch_allowed

    configured_settings(
        active_provider="native",
        provider_base_url="https://provider.invalid",
        provider_api_key="placeholder",
        provider_read_path="/check",
        provider_dispatch_path="/like",
        provider_regions=["BR"],
    )

    provider = build_native_provider()
    assert provider.configured is True
    assert provider.performs_real_side_effects is True
    assert provider.authorized is False
    assert dispatch_allowed(provider)[0] is False


def test_build_native_with_authorization_is_enabled(configured_settings):
    from app.providers import build_native_provider, dispatch_allowed

    configured_settings(
        active_provider="native",
        provider_base_url="https://provider.invalid",
        provider_api_key="placeholder",
        provider_read_path="/check",
        provider_dispatch_path="/like",
        provider_regions=["BR"],
        provider_authorization_reference="contrato-1",
    )

    provider = build_native_provider()
    assert provider.authorized is True
    assert dispatch_allowed(provider) == (True, "")


