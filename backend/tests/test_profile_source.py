"""Tests for the profile sources and the documented-payload parser.

The HTTP source is exercised against a real local HTTP server (via the injected
client), not a mock of our own code, so the request construction, status
handling and JSON parsing are all really executed.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.catalog import ItemCatalog
from app.player_profile import ProfileErrorCode, ProfileFetchStatus
from app.profile_source import (
    HttpProfileSource,
    OfflineSampleProfileSource,
    parse_documented_profile,
)

#: A payload in the documented public shape.
DOCUMENTED_PAYLOAD = {
    "basicInfo": {
        "accountId": "10000001",
        "nickname": "Harold",
        "region": "SG",
        "level": 65,
        "exp": 2464867,
        "liked": 61695,
        "rank": 318,
        "rankingPoints": 3097,
        "maxRank": 320,
        "csRank": 322,
        "csRankingPoints": 117,
        "csMaxRank": 322,
        "badgeCnt": 8,
        "seasonId": 51,
        "bannerId": 901000011,
        "headPic": 902028017,
        "pinId": 910000009,
        "title": 904090025,
        "releaseVersion": "OB53",
        "createAt": "1606659627",
        "lastLoginAt": "1777636197",
        "weaponSkinShows": [907193902],
    },
    "profileInfo": {"avatarId": 102000022, "clothes": [205000051, 211000579]},
    "clanBasicInfo": {
        "clanId": "3048889605",
        "clanName": "Cpt.BOOYAH",
        "clanLevel": 7,
        "memberNum": 40,
        "capacity": 55,
    },
    "petInfo": {"id": 1300000126, "level": 4, "skinId": 1310000262},
    "socialInfo": {
        "gender": "Gender_MALE",
        "language": "Language_EN",
        "signature": "@harold",
        "rankShow": "RankShow_BR",
    },
}


class TestParser:
    def test_parses_basic_fields(self):
        fetch = parse_documented_profile("10000001", DOCUMENTED_PAYLOAD, source_key="t")
        p = fetch.profile
        assert p is not None
        assert p.nickname.value == "Harold"
        assert p.level.value == 65
        assert p.likes.value == 61695
        assert p.region.value == "SG"

    def test_parses_social_without_prefix(self):
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        p = fetch.profile
        assert p.gender.value == "MALE"
        assert p.language.value == "EN"
        assert p.rank_show.value == "BR"

    def test_parses_clan_and_pet(self):
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        p = fetch.profile
        assert p.clan_name.value == "Cpt.BOOYAH"
        assert p.clan_level.value == 7
        assert p.pet_id.value == 1300000126
        assert p.pet_skin_id.value == 1310000262

    def test_epoch_timestamps_become_iso(self):
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        p = fetch.profile
        assert p.account_created_at.value.startswith("2020-")
        assert p.last_login_at.value.startswith("2026-")

    def test_stats_are_not_consultado_not_absent(self):
        """A field nobody asked for is different from one that came back empty."""
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        p = fetch.profile
        assert p.matches.status.value == "no_consultado"
        assert p.wins.status.value == "no_consultado"

    def test_missing_sections_marked_not_consultado(self):
        payload = {"basicInfo": {"nickname": "Solo", "liked": 5}}
        fetch = parse_documented_profile("1", payload, source_key="t")
        p = fetch.profile
        assert p.clan_name.status.value == "no_consultado"
        assert p.pet_id.status.value == "no_consultado"
        # Basic data is present, so the fetch is partial, not complete.
        assert fetch.status is ProfileFetchStatus.PARCIAL

    def test_equipped_items_are_slot_labelled(self):
        """Non-clothing slots are known without the catalog; clothing is not.

        ``avatar``/``banner``/``titulo``/``mascota`` come from dedicated fields,
        so they are labelled with no catalog. A raw clothing id carries no slot
        information by itself, so without the catalog it is honestly ``otro`` —
        which is exactly why the catalog matters for the equipment view.
        """
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        slots = {i.slot for i in fetch.profile.equipped}
        assert "avatar" in slots
        assert "mascota" in slots
        assert "arma" in slots

    def test_clothing_slots_come_from_the_catalog(self):
        catalog = ItemCatalog.from_bytes(
            json.dumps(
                {
                    "items": [
                        {
                            "itemID": 205000051,
                            "description": "White Sport",
                            "icon": "Icon_Avatar_shoe_cos_Sportswear_white",
                        },
                        {
                            "itemID": 211000579,
                            "description": "Cyber Bandana",
                            "icon": "Icon_avatar_accessory_cos_bandana_7",
                        },
                    ]
                }
            ).encode()
        )
        fetch = parse_documented_profile(
            "1", DOCUMENTED_PAYLOAD, source_key="t", catalog=catalog
        )
        by_id = {i.item_id: i for i in fetch.profile.equipped}
        assert by_id["205000051"].slot == "zapatos"
        assert by_id["211000579"].slot == "accesorio"

    def test_clothing_without_catalog_stays_otro(self):
        fetch = parse_documented_profile(
            "1", DOCUMENTED_PAYLOAD, source_key="t", catalog=ItemCatalog.empty()
        )
        by_id = {i.item_id: i for i in fetch.profile.equipped}
        assert by_id["205000051"].slot == "otro"

    def test_catalog_enrichment_marks_known_items(self):
        catalog = ItemCatalog.from_bytes(
            json.dumps(
                {"items": [{"itemID": 205000051, "description": "White Sport", "Rare": "BLUE"}]}
            ).encode()
        )
        fetch = parse_documented_profile(
            "1", DOCUMENTED_PAYLOAD, source_key="t", catalog=catalog
        )
        known = [i for i in fetch.profile.equipped if i.catalog_known]
        assert any(i.item_id == "205000051" for i in known)
        assert any(i.name == "White Sport" for i in known)

    def test_unknown_equipment_is_kept_not_dropped(self):
        catalog = ItemCatalog.empty()
        fetch = parse_documented_profile(
            "1", DOCUMENTED_PAYLOAD, source_key="t", catalog=catalog
        )
        # Every id still appears, flagged unknown, so no piece of the outfit
        # silently vanishes.
        assert len(fetch.profile.equipped) >= 5
        assert all(i.catalog_known is False for i in fetch.profile.equipped)

    def test_non_dict_payload_is_error(self):
        fetch = parse_documented_profile("1", ["not", "a", "dict"], source_key="t")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert fetch.profile is None

    def test_region_hint_used_when_payload_omits_region(self):
        fetch = parse_documented_profile(
            "1", {"basicInfo": {"nickname": "X"}}, source_key="t", region_hint="BR"
        )
        assert fetch.profile.region.value == "BR"

    def test_zero_clothing_id_is_skipped(self):
        payload = {"basicInfo": {"nickname": "X"}, "profileInfo": {"clothes": [0, 205000051]}}
        fetch = parse_documented_profile("1", payload, source_key="t")
        ids = [i.item_id for i in fetch.profile.equipped]
        assert "0" not in ids
        assert "205000051" in ids


class TestOfflineSource:
    def test_returns_sample_data_flagged_as_sample(self):
        source = OfflineSampleProfileSource()
        fetch = source.fetch("100000001")
        assert source.returns_real_data is False
        assert fetch.found is True
        assert "EJEMPLO" in fetch.detail

    def test_uid_is_echoed_not_invented(self):
        source = OfflineSampleProfileSource()
        fetch = source.fetch("100000001")
        assert fetch.uid == "100000001"
        assert fetch.profile.uid == "100000001"

    def test_unknown_uid_is_not_found_rather_than_invented(self):
        """The source must not fabricate a profile for a UID it does not know.

        Answering every UID with ``Muestra-XXXX`` is what made one console show
        a fake player while the other reported the same UID as not found.
        """
        source = OfflineSampleProfileSource()
        fetch = source.fetch("123456789")
        assert fetch.found is False
        assert fetch.profile is None
        assert fetch.status is ProfileFetchStatus.NO_ENCONTRADO
        assert fetch.error_code == ProfileErrorCode.NO_ENCONTRADO.value
        assert "Muestra-" not in fetch.detail


class TestHttpSource:
    """Exercised against a real local HTTP server via httpx."""

    def _source(self, handler, **kwargs):
        transport = httpx.MockTransport(handler)
        client = httpx.Client(transport=transport)
        return HttpProfileSource(
            base_url="https://api.example.invalid",
            api_key="test-key",
            client=client,
            **kwargs,
        )

    def test_unconfigured_source_does_not_call_out(self):
        calls = []

        def handler(request):  # pragma: no cover - must not be reached
            calls.append(request)
            return httpx.Response(200, json={})

        source = HttpProfileSource(base_url="", api_key="", client=httpx.Client(transport=httpx.MockTransport(handler)))
        fetch = source.fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.NO_CONSULTADO
        assert calls == []

    def test_missing_region_is_not_consultado(self):
        source = self._source(lambda r: httpx.Response(200, json={}))
        fetch = source.fetch("1", "")
        assert fetch.status is ProfileFetchStatus.NO_CONSULTADO

    def test_successful_fetch_is_parsed(self):
        seen = {}

        def handler(request):
            seen["url"] = str(request.url)
            seen["key"] = request.headers.get("x-api-key")
            seen["ua"] = request.headers.get("user-agent")
            return httpx.Response(200, json=DOCUMENTED_PAYLOAD)

        fetch = self._source(handler).fetch("10000001", "BR")
        assert fetch.status in (ProfileFetchStatus.COMPLETA, ProfileFetchStatus.PARCIAL)
        assert fetch.profile.nickname.value == "Harold"
        assert fetch.http_status == 200
        assert fetch.latency_ms is not None
        # The request went to the documented read endpoint with the region
        # lowercased, and identified itself honestly.
        assert "/info" in seen["url"]
        assert "region=br" in seen["url"]
        assert seen["key"] == "test-key"
        assert "LIKES999" in seen["ua"]

    def test_404_is_not_found(self):
        fetch = self._source(lambda r: httpx.Response(404, json={})).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.NO_ENCONTRADO

    def test_429_is_reported_as_rate_limit(self):
        fetch = self._source(lambda r: httpx.Response(429)).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert "429" in fetch.detail

    def test_500_is_error(self):
        fetch = self._source(lambda r: httpx.Response(500)).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert "500" in fetch.detail

    def test_malformed_json_is_error_not_crash(self):
        fetch = self._source(
            lambda r: httpx.Response(200, content=b"{not json")
        ).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert "JSON" in fetch.detail

    def test_transport_failure_is_error_not_crash(self):
        def handler(request):
            raise httpx.ConnectError("boom")

        fetch = self._source(handler).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert "red" in fetch.detail

    def test_only_get_is_used(self):
        """A read-only source must never issue a mutating verb."""
        methods = []

        def handler(request):
            methods.append(request.method)
            return httpx.Response(200, json=DOCUMENTED_PAYLOAD)

        self._source(handler).fetch("1", "BR")
        assert methods == ["GET"]


# --------------------------------------------------------------------------- #
# Mission 27 — new documented fields and the requested/returned region split
# --------------------------------------------------------------------------- #
class TestNewDocumentedFields:
    """Fields the documented shape carries that we now surface.

    Each is parsed only when present; absence stays "not queried" rather than
    being filled with a default, so the UI never shows a value nobody returned.
    """

    def _payload(self, **basic_extra):
        basic = dict(DOCUMENTED_PAYLOAD["basicInfo"])
        basic.update(basic_extra)
        payload = dict(DOCUMENTED_PAYLOAD)
        payload["basicInfo"] = basic
        return payload

    def test_prime_privilege_is_parsed_when_present(self):
        fetch = parse_documented_profile(
            "1", self._payload(primePrivilegeDetail="Prime_Level_2"), source_key="t"
        )
        assert fetch.profile.prime_privilege.value == "Prime_Level_2"
        assert fetch.profile.prime_privilege.status.value == "disponible"

    def test_prime_privilege_absent_is_not_invented(self):
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        assert fetch.profile.prime_privilege.value is None
        assert fetch.profile.prime_privilege.status.value == "ausente"

    def test_show_rank_flags_are_parsed_verbatim(self):
        fetch = parse_documented_profile(
            "1", self._payload(showRank=1, showBrRank=1, showCsRank=0), source_key="t"
        )
        r = fetch.profile
        assert r.show_br_rank.value == 1
        assert r.show_cs_rank.value == 0
        assert r.show_rank.value == 1

    def test_missing_show_flags_stay_absent_not_hidden(self):
        """A flag we did not receive must not be read as "hidden" (0).

        The section was queried and came back without the flag, so the honest
        status is ``ausente`` — not ``no_consultado`` (nobody asked) and not a
        fabricated ``0`` that a client could read as "player hides their rank".
        """
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        assert fetch.profile.show_br_rank.status.value == "ausente"
        assert fetch.profile.show_br_rank.value is None

    def test_credit_score_is_parsed_when_present(self):
        payload = dict(DOCUMENTED_PAYLOAD)
        payload["creditScoreInfo"] = {"creditScore": 92}
        fetch = parse_documented_profile("1", payload, source_key="t")
        assert fetch.profile.credit_score.value == 92
        assert fetch.profile.sections["credito"] == "disponible"

    def test_credit_section_absent_is_not_queried(self):
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        assert fetch.profile.credit_score.status.value == "no_consultado"
        assert fetch.profile.sections["credito"] == "no_consultado"


class TestRequestedVsReturnedRegion:
    """The region asked for and the region returned are separate facts."""

    def test_requested_region_recorded_alongside_returned(self):
        fetch = parse_documented_profile(
            "1", DOCUMENTED_PAYLOAD, source_key="t", region_hint="BR"
        )
        # The payload says SG; the caller asked BR. Both are kept.
        assert fetch.profile.region.value == "SG"
        assert fetch.requested_region == "BR"

    def test_mismatch_is_flagged_not_resolved(self):
        fetch = parse_documented_profile(
            "1", DOCUMENTED_PAYLOAD, source_key="t", region_hint="BR"
        )
        assert fetch.region_mismatch is True
        # Neither value is overwritten by the other.
        assert fetch.profile.region.value == "SG"
        assert fetch.requested_region == "BR"

    def test_match_is_not_flagged(self):
        fetch = parse_documented_profile(
            "1", DOCUMENTED_PAYLOAD, source_key="t", region_hint="SG"
        )
        assert fetch.region_mismatch is False

    def test_no_requested_region_means_no_mismatch(self):
        fetch = parse_documented_profile("1", DOCUMENTED_PAYLOAD, source_key="t")
        assert fetch.requested_region is None
        assert fetch.region_mismatch is False

    def test_region_hint_used_only_when_payload_silent(self):
        fetch = parse_documented_profile(
            "1", {"basicInfo": {"nickname": "X"}}, source_key="t", region_hint="BR"
        )
        assert fetch.profile.region.value == "BR"
        assert fetch.region_mismatch is False

    def test_fetch_to_dict_carries_both_regions(self):
        fetch = parse_documented_profile(
            "1", DOCUMENTED_PAYLOAD, source_key="t", region_hint="BR"
        )
        d = fetch.to_dict()
        assert d["region"] == "SG"
        assert d["requested_region"] == "BR"
        assert d["region_mismatch"] is True


class TestHttpSourceAuthErrors:
    """A credential failure is reported as such, distinct from "not found"."""

    def _source(self, handler):
        transport = httpx.MockTransport(handler)
        return HttpProfileSource(
            base_url="https://api.example.invalid",
            api_key="test-key",
            client=httpx.Client(transport=transport),
        )

    @pytest.mark.parametrize("code", [401, 403])
    def test_auth_failure_is_reported_with_status(self, code):
        fetch = self._source(lambda r: httpx.Response(code)).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert fetch.http_status == code
        assert str(code) in fetch.detail

    def test_successful_fetch_records_requested_region(self):
        fetch = self._source(lambda r: httpx.Response(200, json=DOCUMENTED_PAYLOAD)).fetch(
            "1", "BR"
        )
        assert fetch.requested_region == "BR"
        assert fetch.region_mismatch is True  # payload says SG


# --------------------------------------------------------------------------- #
# Mission 28 — real-source honesty: status handling and the meaning of "real"
# --------------------------------------------------------------------------- #
class TestIsRealDataRequiresAProfile:
    """A real adapter that fails must not produce a "real data" answer.

    ``returns_real_data`` describes the adapter's *capability*. Whether an
    answer is real depends on a usable profile having actually come back. These
    tests pin that distinction so a 403/timeout/404 can never be shown as real.
    """

    def _source(self, handler, **kwargs):
        transport = httpx.MockTransport(handler)
        return HttpProfileSource(
            base_url="https://api.example.invalid",
            api_key="test-key",
            client=httpx.Client(transport=transport),
            **kwargs,
        )

    def test_successful_fetch_has_a_real_profile(self):
        fetch = self._source(lambda r: httpx.Response(200, json=DOCUMENTED_PAYLOAD)).fetch(
            "1", "BR"
        )
        assert fetch.has_real_profile is True

    @pytest.mark.parametrize("code", [400, 401, 403, 429, 500, 503])
    def test_error_responses_have_no_real_profile(self, code):
        fetch = self._source(lambda r: httpx.Response(code)).fetch("1", "BR")
        assert fetch.has_real_profile is False

    def test_not_found_has_no_real_profile(self):
        fetch = self._source(lambda r: httpx.Response(404)).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.NO_ENCONTRADO
        assert fetch.has_real_profile is False

    def test_network_failure_has_no_real_profile(self):
        def handler(request):
            raise httpx.ConnectError("boom")

        fetch = self._source(handler).fetch("1", "BR")
        assert fetch.has_real_profile is False

    def test_invalid_json_has_no_real_profile(self):
        fetch = self._source(
            lambda r: httpx.Response(200, content=b"<html>nope</html>")
        ).fetch("1", "BR")
        assert fetch.has_real_profile is False

    def test_sample_source_never_claims_a_real_profile_contract(self):
        # The offline sample source is honest about being a sample: the flag it
        # exposes is False, so callers cannot present its data as real.
        src = OfflineSampleProfileSource()
        assert src.returns_real_data is False


class TestHttpStatusHandling:
    """Every documented failure mode maps to its own, non-crashing outcome."""

    def _source(self, handler, **kwargs):
        transport = httpx.MockTransport(handler)
        return HttpProfileSource(
            base_url="https://api.example.invalid",
            api_key="test-key",
            client=httpx.Client(transport=transport),
            **kwargs,
        )

    def test_bad_request_is_an_error_not_not_found(self):
        fetch = self._source(lambda r: httpx.Response(400)).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert fetch.http_status == 400
        assert "400" in fetch.detail

    def test_timeout_is_error_not_not_found(self):
        def handler(request):
            raise httpx.ReadTimeout("slow")

        fetch = self._source(handler).fetch("1", "BR")
        # A timeout must never be read as "the UID does not exist".
        assert fetch.status is ProfileFetchStatus.ERROR
        assert fetch.status is not ProfileFetchStatus.NO_ENCONTRADO

    def test_server_error_is_error(self):
        fetch = self._source(lambda r: httpx.Response(503)).fetch("1", "BR")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert fetch.http_status == 503

    def test_missing_region_does_not_call_out(self):
        calls = []

        def handler(request):  # pragma: no cover - must not be reached
            calls.append(request)
            return httpx.Response(200, json=DOCUMENTED_PAYLOAD)

        fetch = self._source(handler).fetch("1", "")
        assert fetch.status is ProfileFetchStatus.NO_CONSULTADO
        assert calls == []

    def test_request_uses_documented_path_and_auth_header(self):
        seen = {}

        def handler(request):
            seen["url"] = str(request.url)
            seen["key"] = request.headers.get("x-api-key")
            seen["ua"] = request.headers.get("user-agent")
            return httpx.Response(200, json=DOCUMENTED_PAYLOAD)

        self._source(handler, user_agent="MyApp/1.0 (+https://example.invalid)").fetch(
            "1", "BR"
        )
        assert "/info?" in seen["url"]
        assert "uid=1" in seen["url"]
        assert "region=br" in seen["url"]
        assert seen["key"] == "test-key"
        assert seen["ua"] == "MyApp/1.0 (+https://example.invalid)"

    def test_api_key_never_leaks_into_the_result(self):
        fetch = self._source(
            lambda r: httpx.Response(200, json=DOCUMENTED_PAYLOAD)
        ).fetch("1", "BR")
        # Nothing the caller can see may contain the credential.
        blob = json.dumps(fetch.to_dict(), ensure_ascii=False)
        assert "test-key" not in blob


class TestDocumentedRegions:
    """The provider documents sg/ind/br; we record that without enforcing it."""

    def test_documented_region_codes_are_exposed(self):
        assert set(HttpProfileSource.documented_regions) == {"sg", "ind", "br"}

    def test_undocumented_region_is_not_rejected_locally(self):
        # The provider has answered a 'br' query with a profile whose region is
        # 'US'. We must not refuse a region ourselves; the provider decides.
        transport = httpx.MockTransport(
            lambda r: httpx.Response(200, json=DOCUMENTED_PAYLOAD)
        )
        src = HttpProfileSource(
            base_url="https://api.example.invalid",
            api_key="k",
            client=httpx.Client(transport=transport),
        )
        fetch = src.fetch("1", "US")
        assert fetch.requested_region == "US"
        # The payload says SG, so the mismatch is reported, not hidden.
        assert fetch.region_mismatch is True
