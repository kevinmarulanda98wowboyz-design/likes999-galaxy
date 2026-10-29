"""M62 — Provider discovery catalog and response normalisation tests.

Covers the sixteen cases the mission lists, plus the arithmetic checks on the
user's Example A/B and the real defect fixed in ``verification.assess``.
"""

from __future__ import annotations

import json

import pytest

from app.providers.discovery import LEVELS, by_key, catalog, comparable
from app.providers.normalization_pipeline import run
from app.providers.response_schema import (
    NormalizedResponse,
    detect_shape,
    explain_fields,
    normalize,
)
from app.verification import (
    LikeVerificationEngine,
    Observation,
    ObservationSource,
    ObservationValidity,
    VerificationPolicy,
    VerificationVerdict,
)

# --------------------------------------------------------------------------- #
# The user's examples
# --------------------------------------------------------------------------- #
EXAMPLE_A = {
    "Success": True,
    "speed": "1.5s",
    "Likes Added": 219,
    "Likes Before": 13143,
    "Likes After": 13362,
    "remaining_today": 21,
    "UID": "7340922937",
    "region": "VN",
}

EXAMPLE_B = {
    "Success": True,
    "speed": "5.1s",
    "tokens_http_success": 116,
    "tokens_used": 158,
    "Likes Added": 116,
    "Likes Before": 2139,
    "Likes After": 2255,
    "UID": "10964782575",
    "region": "VN",
}


def test_example_a_arithmetic_is_consistent():
    n = normalize(EXAMPLE_A)
    assert n.likes_added_claimed == 219
    assert n.measured_delta == 219
    assert n.arithmetic_consistent is True


def test_example_b_arithmetic_is_consistent():
    n = normalize(EXAMPLE_B)
    assert n.likes_added_claimed == 116
    assert n.measured_delta == 116
    assert n.arithmetic_consistent is True


def test_examples_are_not_confirmed_without_independent_reading():
    for payload in (EXAMPLE_A, EXAMPLE_B):
        n = normalize(payload)
        assert n.verdict() == "no_confirmado"
        assert n.verdict(independent_reading=True) == "confirmado"


def test_tokens_are_recorded_but_not_interpreted():
    n = normalize(EXAMPLE_B)
    assert n.tokens_http_success == 116
    assert n.tokens_used == 158
    # The docs do not define these; we must not claim they mean "accepted likes".
    assert "NO tiene definicion publica" in explain_fields()["tokens_http_success"]


def test_remaining_today_is_not_claimed_as_per_uid_quota():
    # In HL Gaming it is a per-key counter; in Example A there is no definition.
    assert "no una cuota por jugador" in explain_fields()["remaining_today"]


# --------------------------------------------------------------------------- #
# Shape detection and refusal
# --------------------------------------------------------------------------- #
def test_unknown_shape_is_refused_not_guessed():
    with pytest.raises(ValueError, match="forma_de_respuesta_desconocida"):
        normalize({"foo": "bar"})


def test_shape_detection_prefers_specific_fields():
    assert detect_shape({"LikesBeforeCommand": 1}) == "likes_command"
    assert detect_shape({"Likes Before": 1}) == "friendly"
    assert detect_shape({"tokens_used": 1}) == "tokens"
    assert detect_shape({"nothing": 1}) is None


def test_tokens_shape_wins_over_friendly_when_both_present():
    # Example B carries friendly counters *and* token fields; the tokens shape
    # must win so the token counts are not silently dropped.
    assert detect_shape(EXAMPLE_B) == "tokens"
    n = normalize(EXAMPLE_B)
    assert n.tokens_http_success == 116
    assert n.likes_before == 2139 and n.likes_after == 2255


def test_likes_command_shape_matches_hl_gaming_docs():
    payload = {
        "source": "HL Gaming Official",
        "result": {
            "LikesAfterCommand": 6233,
            "LikesBeforeCommand": 6193,
            "LikesGivenByAPI": 40,
            "PlayerNickname": "PlayerOne",
            "TokensUsed": 41,
            "UID": 8651617771,
            "status": 1,
        },
        "usage": {"usedToday": 52, "dailyLimit": 100, "remainingToday": 48},
    }
    # The real payload nests the counters under "result"; our normaliser reads
    # the flat form. A nested payload is therefore *not* recognised as flat and
    # must not be silently misread.
    assert detect_shape(payload) is None


# --------------------------------------------------------------------------- #
# Pipeline: provider claim vs independent reading
# --------------------------------------------------------------------------- #
def test_provider_self_report_cannot_confirm():
    result = run(EXAMPLE_A)
    assert result.confirmed is False
    assert result.verification_verdict != "confirmado"


def test_independent_readings_confirm():
    result = run(
        EXAMPLE_A, before=13143, after=13362,
        before_independent=True, after_independent=True,
    )
    assert result.confirmed is True
    assert result.verification_verdict == "confirmado"
    assert result.measured_delta == 219


def test_claim_disagreeing_with_counters_is_incoherente():
    bad = {"Success": True, "Likes Added": 999, "Likes Before": 100,
           "Likes After": 110, "UID": "1", "region": "BR"}
    n = normalize(bad)
    assert n.arithmetic_consistent is False
    assert n.verdict() == "incoherente"


def test_missing_counters_are_incompleto():
    partial = {"Success": True, "Likes Added": 40, "Likes Before": 100, "UID": "1"}
    n = normalize(partial)
    assert n.likes_after is None
    assert n.verdict() == "incompleto"


def test_http_200_with_application_error_is_not_success():
    # A 200 whose body carries success:false must not read as success.
    payload = {"Success": False, "Likes Before": 100, "Likes After": 100,
               "Likes Added": 0, "UID": "1", "region": "BR"}
    n = normalize(payload)
    assert n.success is False
    assert n.verdict() == "no_confirmado"  # zero delta, no confirmation


def test_region_mismatch_is_reported_by_the_pipeline():
    # Provider says VN, caller declared BR: the classifier must flag it.
    result = run(EXAMPLE_A, uid="7340922937", region="BR",
                 before=13143, after=13362,
                 before_independent=True, after_independent=True)
    codes = {d.code for d in result.discrepancies}
    assert any(c.startswith("D03") for c in codes)  # region declarada != devuelta


def test_uid_mismatch_is_reported_by_the_pipeline():
    result = run(EXAMPLE_A, uid="9999999999",
                 before=13143, after=13362,
                 before_independent=True, after_independent=True)
    codes = {d.code for d in result.discrepancies}
    assert any(c.startswith("D04") for c in codes)  # UID devuelto != solicitado


def test_duplicate_readings_cannot_confirm():
    # Same value twice -> no change -> not a confirmation.
    result = run(EXAMPLE_A, before=13362, after=13362,
                 before_independent=True, after_independent=True)
    assert result.confirmed is False
    assert result.verification_verdict == "sin_cambio"


# --------------------------------------------------------------------------- #
# The defect fixed in verification.assess
# --------------------------------------------------------------------------- #
def test_high_but_legitimate_counter_is_not_flagged_sospechosa():
    """A counter above the jump limit is ordinary; only the delta is checked."""
    engine = LikeVerificationEngine(VerificationPolicy(max_plausible_jump=5000))
    assessed = engine.assess(
        Observation(uid="1", region="BR", likes=13362,
                    source=ObservationSource.PROFILE_READ)
    )
    assert assessed.validity is ObservationValidity.VALIDA


def test_real_world_counter_pair_can_confirm():
    engine = LikeVerificationEngine(VerificationPolicy(max_plausible_jump=5000))
    result = engine.compare(
        Observation(uid="1", region="VN", likes=13143,
                    source=ObservationSource.PROFILE_READ),
        Observation(uid="1", region="VN", likes=13362,
                    source=ObservationSource.PROFILE_READ),
    )
    assert result.confirmed is True
    assert result.verdict is VerificationVerdict.CONFIRMADO


def test_implausible_delta_is_still_blocked():
    engine = LikeVerificationEngine(VerificationPolicy(max_plausible_jump=1000))
    result = engine.compare(
        Observation(uid="1", region="BR", likes=10,
                    source=ObservationSource.PROFILE_READ),
        Observation(uid="1", region="BR", likes=999_999,
                    source=ObservationSource.PROFILE_READ),
    )
    assert result.confirmed is False
    assert result.verdict is VerificationVerdict.INCONCLUSO


def test_cross_region_readings_are_not_comparable():
    engine = LikeVerificationEngine()
    result = engine.compare(
        Observation(uid="1", region="BR", likes=100,
                    source=ObservationSource.PROFILE_READ),
        Observation(uid="1", region="US", likes=150,
                    source=ObservationSource.PROFILE_READ),
    )
    assert result.verdict is VerificationVerdict.NO_VERIFICABLE


# --------------------------------------------------------------------------- #
# Catalog integrity
# --------------------------------------------------------------------------- #
def test_catalog_has_expected_providers():
    keys = {r.key for r in catalog()}
    for expected in ("fflike_thoryx", "emon_axc", "hl_gaming", "ff_community",
                     "minister_likes", "freelikes_ff", "railway", "simulated"):
        assert expected in keys


def test_only_simulated_integrates_today():
    integrable = [r.key for r in catalog() if r.integrates_today]
    assert integrable == ["simulated"]


def test_every_record_has_evidence_and_a_valid_level():
    for record in catalog():
        assert record.level in LEVELS
        assert record.evidence, f"{record.key} sin evidencia"
        for ev in record.evidence:
            # Evidence points either at a public URL or at a file in this repo.
            assert ev.url.startswith("http") or "/" in ev.url or "." in ev.url
            assert ev.observed_at


def test_railway_is_documented_as_infrastructure_not_a_like_source():
    railway = by_key("railway")
    assert railway is not None
    assert "INFRAESTRUCTURA" in railway.note
    assert "NO aporta la capacidad" in railway.note


def test_no_record_claims_verificado():
    for record in catalog():
        assert record.level != "verificado"


def test_comparable_matrix_shape():
    rows = comparable()
    assert len(rows) == len(catalog())
    for row in rows:
        assert set(row) >= {"key", "name", "level", "regions", "integrates_today"}


def test_no_secret_like_strings_in_catalog_json():
    blob = json.dumps([r.to_dict() for r in catalog()], ensure_ascii=False).lower()
    for needle in ("api_key=", "bearer ", "password", "secret", "token="):
        assert needle not in blob


# --------------------------------------------------------------------------- #
# CLI commands
# --------------------------------------------------------------------------- #
def test_cli_catalog_lists_providers(capsys):
    from scripts.galaxy_engine import main

    rc = main(["catalog"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["count"] >= 8
    assert payload["integrables_hoy"] == 1


def test_cli_catalog_unknown_key_is_blocked(capsys):
    from scripts.galaxy_engine import main

    rc = main(["catalog", "--key", "no_existe"])
    assert rc != 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"] == "clave_desconocida"


def test_cli_catalog_single_key(capsys):
    from scripts.galaxy_engine import main

    rc = main(["catalog", "--key", "hl_gaming"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["record"]["key"] == "hl_gaming"
    assert "US" in payload["record"]["regions"]


def test_cli_normalize_without_independent_readings(capsys):
    from scripts.galaxy_engine import main

    rc = main(["normalize", "--json", json.dumps(EXAMPLE_A)])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["confirmed"] is False
    assert payload["independent_readings"] is False


def test_cli_normalize_with_independent_readings_confirms(capsys):
    from scripts.galaxy_engine import main

    rc = main([
        "normalize", "--json", json.dumps(EXAMPLE_A),
        "--before", "13143", "--after", "13362",
        "--before-independent", "--after-independent",
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["confirmed"] is True
    assert payload["measured_delta"] == 219


def test_cli_normalize_bad_json_is_blocked(capsys):
    from scripts.galaxy_engine import main

    rc = main(["normalize", "--json", "{not json"])
    assert rc != 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"] == "json_invalido"


def test_cli_normalize_fields_explains_each_field(capsys):
    from scripts.galaxy_engine import main

    rc = main(["normalize", "--fields"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert "tokens_http_success" in payload["fields"]
