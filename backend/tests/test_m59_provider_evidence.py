"""M59 — provider modularity and evidence integration tests.

Confirms the four clearly-separated sources the mission asks for, that the lab is
unmistakably synthetic, and that the M57 evidence states still hold when the
engine drives them. It also re-checks the M52–M58 regression surface the engine
depends on.
"""

from __future__ import annotations

import datetime as dt

from app.event_trace import Provenance
from app.observation_ledger import ObservationLedger, RecordKind
from app.profile_readings import Reading, ReadingProvenance, ReadingStatus
from app.providers import (
    OfflineCatalogResolver,
    RemoteProfileResolver,
    SimulatedProvider,
    TemplateLikeProvider,
    active_resolver,
    dispatch_allowed,
    list_providers,
)
from app.profile_source import OfflineSampleProfileSource

T0 = dt.datetime(2026, 10, 29, 6, 0, tzinfo=dt.timezone.utc)


def _reading(likes, *, minutes=0, prov=ReadingProvenance.REAL, source="remote-http"):
    return Reading(
        target_uid="100000001",
        reported_uid="100000001",
        reported_uid_issuer="free_fire",
        region="BR",
        requested_region="BR",
        likes=likes,
        observed_at=T0 + dt.timedelta(minutes=minutes),
        status=ReadingStatus.VALIDA,
        provenance=prov,
        source=source,
    )


# --------------------------------------------------------------------------- #
# 1. The four sources are distinct and honestly labelled
# --------------------------------------------------------------------------- #
def test_simulated_provider_has_no_real_side_effect():
    provider = SimulatedProvider()
    assert provider.performs_real_side_effects is False
    allowed, _ = dispatch_allowed(provider)
    assert allowed is True  # nothing real happens; dry-run governs


def test_template_provider_is_inert_and_unauthorized():
    provider = TemplateLikeProvider()
    assert provider.performs_real_side_effects is True
    assert provider.authorized is False
    allowed, reason = dispatch_allowed(provider)
    assert allowed is False and "no esta autorizado" in reason


def test_lab_source_is_labelled_synthetic():
    source = OfflineSampleProfileSource()
    assert source.returns_real_data is False
    assert "sample" in source.key


def test_authorized_read_source_is_separate_from_dispatch():
    """A read-only resolver is a different capability from a dispatch provider."""
    resolver = RemoteProfileResolver()
    assert resolver.configured is False  # unconfigured: reports INDETERMINADA, no network


def test_active_resolver_defaults_to_offline():
    assert isinstance(active_resolver(), OfflineCatalogResolver)


def test_registry_never_contains_a_garena_adapter():
    keys = {p.key for p in list_providers()}
    assert "garena" not in keys
    assert "freefire" not in keys


# --------------------------------------------------------------------------- #
# 2. Evidence states still hold under the engine (M57 regression)
# --------------------------------------------------------------------------- #
def test_real_readings_give_correlacion_temporal():
    led = ObservationLedger(uid="100000001", region="BR")
    led.add_reading(_reading(23705), kind=RecordKind.BASELINE)
    led.add_event(declared_added=86)
    led.add_reading(_reading(23791, minutes=5), kind=RecordKind.CLOSING)
    assert led.classify().state == "correlacion_temporal"


def test_synthetic_readings_are_inconcluso():
    led = ObservationLedger(uid="100000001", region="BR")
    led.add_reading(_reading(23705, prov=ReadingProvenance.SANDBOX, source="lab"), kind=RecordKind.BASELINE)
    led.add_event(declared_added=86)
    led.add_reading(
        _reading(23791, minutes=5, prov=ReadingProvenance.SANDBOX, source="lab"),
        kind=RecordKind.CLOSING,
    )
    verdict = led.classify()
    assert verdict.state == "inconcluso"
    assert "fuente_no_real" in verdict.labels


def test_all_six_states_are_present_in_the_vocabulary():
    from app.observation_ledger import LEDGER_STATES

    assert set(LEDGER_STATES) == {
        "sin_datos",
        "cambio_observado",
        "correlacion_temporal",
        "discrepancia",
        "inconcluso",
        "error",
    }


# --------------------------------------------------------------------------- #
# 3. Invariants unchanged
# --------------------------------------------------------------------------- #
def test_security_invariants_unchanged():
    from app.config import settings

    assert settings.dry_run is True
    assert settings.active_provider == "simulated"
    assert settings.provider_base_url == ""
    assert settings.profile_api_base_url == ""
