"""M58 — end-to-end readiness proof over a LOCAL sandbox.

This exercises the whole pipeline — API-shaped ``submit_request`` -> service ->
provider -> HTTP transport -> before/after verification -> persistence — against
:class:`ConformanceSandbox`, a loopback service that speaks the documented
contract. No external host, no real key, no real account, no credentials.

It answers two questions the mission asks:

1. **Is the integration code complete?** Yes: with a compliant, authorized
   service on loopback, a real (non-dry-run) dispatch flows through and is
   confirmed by an independent read.
2. **What is missing for a real send?** Only the two *authorization* items
   (``api_key``, ``authorization_reference``) and the technical endpoints — the
   readiness report names them (see ``test_m58_integration_readiness.py``).

The two "own accounts" of the mission are modelled as two UIDs on the sandbox,
which is the only place we may act: no third party, no game server.
"""

from __future__ import annotations

from app import providers as providers_module
from app.providers import register
from app.providers.conformance_sandbox import DEFAULT_KEY, ConformanceSandbox, SandboxState
from app.providers.native import HttpJsonTransport, Likes999NativeProvider
from app.service import submit_request

ACCOUNT_A = "123456789"
ACCOUNT_B = "987654321"


def _native_provider(sandbox: ConformanceSandbox, *, uid_likes: dict[str, int], regions=("BR",)):
    """A native provider wired to the sandbox, one counter per UID.

    The sandbox keeps a single counter, so we run one sandbox per account and
    keep the code honest: each account has its own independent read.
    """
    transport = HttpJsonTransport(
        base_url=sandbox.base_url,
        api_key=DEFAULT_KEY,
        read_path="/v1/counter",
        dispatch_path="/v1/like",
        regions=regions,
        honours_operation_id=True,
        independent_reads=True,
        timeout=5.0,
    )
    return Likes999NativeProvider(
        transport,
        authorized=True,
        authorization_reference="sandbox-loopback-not-a-real-contract",
        regions=regions,
    )


def _activate(provider, set_setting):
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)


# --------------------------------------------------------------------------- #
# 1. A real dispatch through the full pipeline, confirmed by an independent read
# --------------------------------------------------------------------------- #
def test_pipeline_confirms_a_real_dispatch_on_loopback(session, set_setting):
    with ConformanceSandbox(SandboxState(likes=1000, uid=ACCOUNT_A)) as sandbox:
        provider = _native_provider(sandbox, uid_likes={ACCOUNT_A: 1000})
        _activate(provider, set_setting)

        result = submit_request(
            session, uid=ACCOUNT_A, region="BR", amount=50, idempotency_key="m58-a1"
        )

        assert result.accepted is True
        req = result.request
        assert req.status == "confirmado"
        assert req.likes_before == 1000 and req.likes_after == 1050
        assert req.likes_added == 50
        assert sandbox.state.likes == 1050


# --------------------------------------------------------------------------- #
# 2. A second, independent account behaves the same way
# --------------------------------------------------------------------------- #
def test_second_account_is_also_confirmed(session, set_setting):
    with ConformanceSandbox(SandboxState(likes=500, uid=ACCOUNT_B)) as sandbox:
        provider = _native_provider(sandbox, uid_likes={ACCOUNT_B: 500})
        _activate(provider, set_setting)

        result = submit_request(
            session, uid=ACCOUNT_B, region="BR", amount=25, idempotency_key="m58-b1"
        )
        assert result.request.status == "confirmado"
        assert result.request.likes_added == 25


# --------------------------------------------------------------------------- #
# 3. Idempotency: the same operation id never adds twice
# --------------------------------------------------------------------------- #
def test_idempotent_dispatch_does_not_double_apply(session, set_setting):
    with ConformanceSandbox(SandboxState(likes=1000, uid=ACCOUNT_A)) as sandbox:
        provider = _native_provider(sandbox, uid_likes={ACCOUNT_A: 1000})
        _activate(provider, set_setting)

        first = submit_request(
            session, uid=ACCOUNT_A, region="BR", amount=50, idempotency_key="m58-idem"
        )
        second = submit_request(
            session, uid=ACCOUNT_A, region="BR", amount=50, idempotency_key="m58-idem"
        )
        assert first.request.status == "confirmado"
        assert second.accepted is False
        assert second.rejection_code == "idempotencia_duplicada"
        assert sandbox.state.likes == 1050  # added once, not twice


# --------------------------------------------------------------------------- #
# 4. The sandbox claims success but the counter does not move -> not confirmed
# --------------------------------------------------------------------------- #
def test_claimed_success_without_movement_is_not_confirmed(session, set_setting):
    with ConformanceSandbox(SandboxState(likes=1000, uid=ACCOUNT_A, mode="no_increase")) as sandbox:
        provider = _native_provider(sandbox, uid_likes={ACCOUNT_A: 1000})
        _activate(provider, set_setting)

        result = submit_request(
            session, uid=ACCOUNT_A, region="BR", amount=50, idempotency_key="m58-flat"
        )
        assert result.request.status == "no_confirmado"
        assert result.request.verification_outcome == "sin_cambio"
        assert sandbox.state.likes == 1000


# --------------------------------------------------------------------------- #
# 5. The unauthorized adapter is refused before any network call
# --------------------------------------------------------------------------- #
def test_unauthorized_adapter_is_refused_by_the_gate(session, set_setting):
    from app.providers import TemplateLikeProvider

    provider = TemplateLikeProvider(
        base_url="https://provider.example.invalid",
        api_key="x",
        read_path="/c",
        dispatch_path="/l",
    )
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)

    result = submit_request(session, uid=ACCOUNT_A, region="BR", amount=10)
    assert result.accepted is False
    assert result.rejection_code == "proveedor_no_autorizado"


# --------------------------------------------------------------------------- #
# 6. Dry-run never touches the network, even with a live provider registered
# --------------------------------------------------------------------------- #
def test_dry_run_never_dispatches(session, set_setting):
    with ConformanceSandbox(SandboxState(likes=1000, uid=ACCOUNT_A)) as sandbox:
        provider = _native_provider(sandbox, uid_likes={ACCOUNT_A: 1000})
        register(provider)
        set_setting("active_provider", provider.key)
        set_setting("dry_run", True)

        result = submit_request(session, uid=ACCOUNT_A, region="BR", amount=50)
        assert result.request.status == "simulado"
        assert sandbox.state.likes == 1000  # nothing changed on the service
        assert sandbox.state.dispatch_calls == []  # no dispatch reached it
