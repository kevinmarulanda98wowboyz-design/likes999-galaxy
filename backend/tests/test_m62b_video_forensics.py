"""M62B — tests for video forensics artefacts.

Covers the three new modules (player info, key provenance, clan method), the
internal API-key store, and the CLI commands that expose them. Everything here
is offline: no network, no provider, no dispatch.
"""

from __future__ import annotations

import json

import pytest

from app.api_keys import KEY_PREFIX, ApiKeyStore, hash_key
from app.providers.clan_method import (
    DEMOSTRADO,
    HIPOTESIS,
    SIN_EVIDENCIA,
    demonstrated,
    hypotheses,
    method_claims,
    unevidenced,
)
from app.providers.discovery import SEEN, by_key, catalog
from app.providers.key_provenance import (
    AUTHORIZES,
    KEY_KINDS,
    KeyVerdict,
    classify_key,
    may_authorize_likes,
)
from app.providers.player_info import (
    SOURCES,
    normalize_player_info,
)

# --------------------------------------------------------------------------- #
# Player Info
# --------------------------------------------------------------------------- #

REST_PAYLOAD = {
    "basicInfo": {
        "accountId": "10000001",
        "nickname": "Harold",
        "level": 65,
        "rank": 323,
        "region": "SG",
    },
    "captainBasicInfo": {"accountId": "310531180", "nickname": "GMAndrewYeti"},
    "clanBasicInfo": {
        "clanId": "1027439077",
        "clanName": "Cpt.BOOYAH",
        "clanLevel": 7,
        "memberNum": 40,
        "capacity": 55,
    },
    "socialInfo": {"accountId": "10000001", "signature": "@freefireharold"},
}

TCP_PAYLOAD = {
    "uid": "7340922937",
    "nickname": "ExampleA",
    "likes": 13362,
    "region": "VN",
    "level": 70,
}


def test_rest_profile_shape_detected():
    info = normalize_player_info(REST_PAYLOAD)
    assert info.source == "rest_profile"
    assert info.uid == "10000001"
    assert info.nickname == "Harold"
    assert info.level == 65
    assert info.rank == 323


def test_rest_profile_does_not_carry_like_counter():
    """The published REST example has no likes; it must not be invented."""
    info = normalize_player_info(REST_PAYLOAD)
    assert info.likes is None
    assert info.carries_like_counter is False


def test_rest_profile_clan_fields():
    info = normalize_player_info(REST_PAYLOAD)
    assert info.clan.clan_id == "1027439077"
    assert info.clan.clan_name == "Cpt.BOOYAH"
    assert info.clan.clan_level == 7
    assert info.clan.member_num == 40
    assert info.clan.capacity == 55
    assert info.clan.captain_uid == "310531180"
    assert info.clan.is_empty is False


def test_tcp_profile_carries_like_counter():
    info = normalize_player_info(TCP_PAYLOAD)
    assert info.source == "tcp_profile"
    assert info.likes == 13362
    assert info.carries_like_counter is True


def test_tcp_profile_likes_absent_is_none_not_zero():
    info = normalize_player_info({"uid": "1", "nickname": "x"})
    assert info.likes is None
    assert info.likes != 0


def test_source_can_be_forced():
    info = normalize_player_info({"uid": "1", "likes": 5}, source="tcp_profile")
    assert info.source == "tcp_profile"
    assert info.likes == 5


def test_unknown_payload_raises():
    with pytest.raises(ValueError):
        normalize_player_info({"totally": "unknown"})


def test_invalid_source_raises():
    with pytest.raises(ValueError):
        normalize_player_info({"uid": "1"}, source="not_a_source")


def test_player_info_to_dict_is_json_serialisable():
    for payload in (REST_PAYLOAD, TCP_PAYLOAD):
        json.dumps(normalize_player_info(payload).to_dict())


def test_sources_are_exactly_two():
    assert SOURCES == ("rest_profile", "tcp_profile")


def test_empty_clan_is_detected():
    info = normalize_player_info({"uid": "1", "nickname": "n"})
    assert info.clan.is_empty is True


# --------------------------------------------------------------------------- #
# Key provenance
# --------------------------------------------------------------------------- #


def test_all_kinds_have_an_authorizes_entry():
    for kind in KEY_KINDS:
        assert kind in AUTHORIZES


def test_access_token_is_not_an_authorization():
    verdict = classify_key("extract access token and bind email with security code")
    assert verdict.kind == "external_access_token"
    assert may_authorize_likes(verdict) is False
    assert verdict.to_dict()["authorizes_third_party_data"] is False


def test_guest_token_is_an_account_credential():
    verdict = classify_key("we need 50+ valid free fire guest account files")
    assert verdict.kind == "account_credential"
    assert may_authorize_likes(verdict) is False


def test_coupon_is_provider_commercial():
    verdict = classify_key("send likes with coupon LIKES-XXXXXXXX")
    assert verdict.kind == "provider_commercial"
    assert may_authorize_likes(verdict) is False


def test_provider_api_key_is_commercial():
    verdict = classify_key("pass useruid and api key as query parameters")
    assert verdict.kind == "provider_commercial"


def test_unknown_text_is_unknown_low_confidence():
    verdict = classify_key("something completely unrelated")
    assert verdict.kind == "unknown"
    assert verdict.confidence == "baja"
    assert may_authorize_likes(verdict) is False


def test_empty_text_is_unknown():
    assert classify_key("").kind == "unknown"


def test_only_authorization_grant_may_authorize():
    grant = KeyVerdict(
        kind="authorization_grant",
        confidence="alta",
        issuer="titular del UID",
        scope=AUTHORIZES["authorization_grant"],
        evidence="consentimiento escrito",
    )
    assert may_authorize_likes(grant) is True
    for kind in KEY_KINDS:
        if kind == "authorization_grant":
            continue
        other = KeyVerdict(kind, "alta", "x", "y", "z")
        assert may_authorize_likes(other) is False


def test_verdict_dict_never_claims_third_party_authorization():
    for text in ("coupon", "api key", "guest token", "access token", ""):
        assert classify_key(text).to_dict()["authorizes_third_party_data"] is False


# --------------------------------------------------------------------------- #
# Clan method
# --------------------------------------------------------------------------- #


def test_every_claim_has_a_known_level_and_source():
    valid = {DEMOSTRADO, HIPOTESIS, SIN_EVIDENCIA}
    for claim in method_claims():
        assert claim.level in valid
        assert claim.source
        assert claim.statement


def test_levels_partition_the_claims():
    total = len(demonstrated()) + len(hypotheses()) + len(unevidenced())
    assert total == len(method_claims())


def test_clan_eligibility_is_not_claimed_as_demonstrated():
    statements = " ".join(c.statement.lower() for c in demonstrated())
    assert "elegibilidad" not in statements
    assert "cuota" not in statements


def test_clan_as_profile_field_is_demonstrated():
    assert any("perfil" in c.statement.lower() for c in demonstrated())


def test_member_accounts_hypothesis_is_labelled_as_hypothesis():
    assert any("miembro" in c.statement.lower() for c in hypotheses())


def test_guest_pool_is_demonstrated():
    assert any("pool" in c.statement.lower() for c in demonstrated())


# --------------------------------------------------------------------------- #
# Internal API keys
# --------------------------------------------------------------------------- #


def test_issued_key_has_prefix_and_is_not_stored_in_plaintext():
    store = ApiKeyStore()
    issued = store.issue(scope="read")
    assert issued.plaintext.startswith(KEY_PREFIX)
    assert issued.record.key_hash == hash_key(issued.plaintext)
    assert issued.plaintext not in issued.record.to_dict().values()


def test_verify_accepts_the_issued_key():
    store = ApiKeyStore()
    issued = store.issue(scope="read")
    assert store.verify(issued.plaintext).ok is True


def test_verify_rejects_a_wrong_key():
    store = ApiKeyStore()
    store.issue(scope="read")
    result = store.verify("lk999_wrong")
    assert result.ok is False
    assert result.reason == "clave_desconocida"


def test_verify_rejects_empty_key():
    store = ApiKeyStore()
    assert store.verify("").reason == "clave_ausente"


def test_quota_is_enforced():
    store = ApiKeyStore()
    issued = store.issue(scope="read", quota=1)
    assert store.verify(issued.plaintext).ok is True
    assert store.verify(issued.plaintext).reason == "cuota_agotada"


def test_scope_is_enforced():
    store = ApiKeyStore()
    issued = store.issue(scope="read")
    assert store.verify(issued.plaintext, scope="admin").reason == "scope_insuficiente"


def test_expired_key_is_rejected():
    store = ApiKeyStore()
    issued = store.issue(scope="read", expires_at="2000-01-01T00:00:00+00:00")
    assert store.verify(issued.plaintext).reason == "clave_caducada"


def test_revoked_key_is_rejected():
    store = ApiKeyStore()
    issued = store.issue(scope="read")
    assert store.revoke(issued.record.key_id) is True
    assert store.verify(issued.plaintext).reason == "clave_revocada"


def test_revoke_unknown_key_returns_false():
    assert ApiKeyStore().revoke("nope") is False


def test_invalid_scope_rejected():
    with pytest.raises(ValueError):
        ApiKeyStore().issue(scope="superuser")


def test_negative_quota_rejected():
    with pytest.raises(ValueError):
        ApiKeyStore().issue(scope="read", quota=-1)


def test_two_keys_differ():
    store = ApiKeyStore()
    assert store.issue().plaintext != store.issue().plaintext


# --------------------------------------------------------------------------- #
# Catalog additions
# --------------------------------------------------------------------------- #


def test_catalog_includes_m62b_entries():
    for key in ("ffcommunity_info", "tokito_apis", "fflikebot_tcp", "hl_gaming_guest_barter"):
        assert by_key(key) is not None


def test_m62b_entries_are_not_integrable():
    for key in ("ffcommunity_info", "tokito_apis", "fflikebot_tcp", "hl_gaming_guest_barter"):
        assert by_key(key).integrates_today is False


def test_only_simulated_integrates():
    assert [r.key for r in catalog() if r.integrates_today] == ["simulated"]


def test_fflikebot_records_missing_license():
    record = by_key("fflikebot_tcp")
    assert "SIN LICENCIA" in record.license


def test_guest_barter_is_marked_rejected():
    record = by_key("hl_gaming_guest_barter")
    assert "RECHAZADO" in record.note


def test_catalog_entries_keep_dated_evidence():
    for record in catalog():
        assert record.evidence, record.key
        for ev in record.evidence:
            assert ev.observed_at == SEEN


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def test_cli_player_info_rest(capsys):
    from scripts.galaxy_engine import main

    code = main(["player-info", "--json", json.dumps(REST_PAYLOAD)])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["player"]["likes"] is None
    assert out["player"]["carries_like_counter"] is False


def test_cli_player_info_tcp(capsys):
    from scripts.galaxy_engine import main

    code = main(["player-info", "--json", json.dumps(TCP_PAYLOAD)])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["player"]["likes"] == 13362
    assert out["player"]["carries_like_counter"] is True


def test_cli_player_info_rejects_bad_json(capsys):
    from scripts.galaxy_engine import main

    code = main(["player-info", "--json", "{not json"])
    assert code != 0
    assert json.loads(capsys.readouterr().out)["error"] == "json_invalido"


def test_cli_key_origin(capsys):
    from scripts.galaxy_engine import main

    code = main(["key-origin", "--text", "guest account files"])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"]["kind"] == "account_credential"
    assert out["may_authorize_likes"] is False


def test_cli_key_origin_fields(capsys):
    from scripts.galaxy_engine import main

    assert main(["key-origin", "--fields"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert "authorizes" in out


def test_cli_clan_method(capsys):
    from scripts.galaxy_engine import main

    assert main(["clan-method"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["counts"]["sin_evidencia"] >= 1


def test_cli_player_info_fields(capsys):
    from scripts.galaxy_engine import main

    assert main(["player-info", "--fields"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["carries_like_counter"] == {"rest_profile": False, "tcp_profile": True}
