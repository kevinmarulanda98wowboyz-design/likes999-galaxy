"""Mission 42: an uncertain dispatch outcome must stay *uncertain* end to end.

Mission 38/39 classified a transport failure at the *adapter* level: a timeout
or a dropped connection during a real dispatch yields
``ErrorClass.INCIERTO``. This file pins down the other half of the contract,
which the pipeline was still missing: the *lifecycle* of the request must carry
that uncertainty through to the database and the public vocabulary.

The rule under test is the project's own rule: a number may only be presented
as what the evidence supports. A timeout, a dropped connection, or a 5xx
produced after the side effect may have been applied is neither a confirmed
failure nor a success, so it must be recorded as ``incierto`` -- never as
``fallido`` (a confirmed failure the evidence does not support), never as
``confirmado``, and never auto-retried.

Nothing here enables a real provider: the simulated adapter is registered
explicitly and performs no real side effect.
"""

from __future__ import annotations

import pytest

from app.domain import PublicStatus, RequestStatus, public_status_for
from app.providers import register
from app.providers.gateway import ErrorClass, classify_error
from app.providers.simulated import SimulatedProvider
from app.service import submit_request


def _submit(session, set_setting, fail_mode: str):
    provider = SimulatedProvider(fail_mode=fail_mode, base_latency_ms=0)
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)
    return submit_request(
        session, uid="123456789", region="BR", amount=10, force_dry_run=False
    )


# =========================================================================== #
# 1. The lifecycle status reflects the uncertainty
# =========================================================================== #
def test_transport_timeout_is_recorded_as_incierto(session, set_setting, temp_db):
    result = _submit(session, set_setting, "timeout")

    assert result.request.status == RequestStatus.INCIERTO.value
    assert result.request.error_code == "timeout"
    assert result.request.is_confirmed is False


def test_post_dispatch_5xx_is_recorded_as_incierto(session, set_setting, temp_db):
    # fail_mode="error" returns a 502: it may have been produced after the side
    # effect was applied, so the outcome is unknown, not a confirmed failure.
    result = _submit(session, set_setting, "error")

    assert result.request.status == RequestStatus.INCIERTO.value
    assert result.request.http_status == 502
    assert result.request.is_confirmed is False


def test_outright_rejection_stays_a_confirmed_failure(session, set_setting, temp_db):
    # A rejection (429) means the provider refused: nothing was dispatched, so
    # it is a confirmed ``fallido`` and must NOT be downgraded to uncertain.
    result = _submit(session, set_setting, "reject")

    assert result.request.status == RequestStatus.FALLIDO.value
    assert result.request.http_status == 429
    assert result.request.is_confirmed is False


# =========================================================================== #
# 2. The public vocabulary never presents uncertainty as success or as error
# =========================================================================== #
def test_uncertain_maps_to_its_own_public_status():
    assert (
        public_status_for(RequestStatus.INCIERTO.value) is PublicStatus.INCIERTA
    )


def test_uncertain_is_not_a_proven_status():
    from app.domain import PROVEN_STATUSES, UNPROVEN_STATUSES

    assert RequestStatus.INCIERTO not in PROVEN_STATUSES
    assert RequestStatus.INCIERTO in UNPROVEN_STATUSES


# =========================================================================== #
# 3. The classification agrees with the adapter layer (single source of truth)
# =========================================================================== #
@pytest.mark.parametrize(
    "code,http_status",
    [("timeout", None), ("conexion_interrumpida", None), ("algo_raro", 500)],
)
def test_uncertain_codes_classify_as_incierto(code, http_status):
    assert classify_error(code, http_status) is ErrorClass.INCIERTO


# =========================================================================== #
# 4. An uncertain request consumes its dedup slot (no silent auto-retry)
# =========================================================================== #
def test_uncertain_request_counts_towards_the_cooldown(session, set_setting, temp_db):
    set_setting("dedup_cooldown_seconds", 3600)
    first = _submit(session, set_setting, "timeout")
    assert first.request.status == RequestStatus.INCIERTO.value

    # A second attempt for the same uid+region is refused while the cooldown
    # holds: an uncertain operation must not be re-sent automatically, because
    # that could duplicate it.
    second = submit_request(
        session, uid="123456789", region="BR", amount=10, force_dry_run=False
    )
    assert second.accepted is False
    assert second.rejection_code == "duplicado_en_espera"
