"""Public read-only profile source: real fields, one GET, no credentials."""

from __future__ import annotations

import json

from app.profile_source import PublicProfileSource


PAYLOAD = {
    "basicInfo": {
        "accountId": "449151906",
        "nickname": "Jugador",
        "region": "US",
        "level": 61,
        "exp": 1109016,
        "liked": 1610,
        "rank": 301,
        "rankingPoints": 1000,
        "csRank": 301,
        "maxRank": 301,
        "csMaxRank": 301,
        "seasonId": 54,
        "createAt": "1539830074",
        "lastLoginAt": "1568855263",
    },
    "clanBasicInfo": {
        "clanId": "60938381",
        "clanName": "TRVP_LIFE",
        "memberNum": 36,
        "capacity": 50,
    },
    "petInfo": {"id": 1300000021, "level": 7, "skinId": 1310000022},
    "profileInfo": {"avatarId": 102000007},
    "socialInfo": {"signature": "Juego limpio"},
}


class _Response:
    status_code = 200
    content = json.dumps(PAYLOAD).encode()

    def json(self):
        return PAYLOAD


class _Client:
    def __init__(self):
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return _Response()


def test_public_source_reads_real_fields_with_one_get():
    client = _Client()
    source = PublicProfileSource(client=client)

    fetch = source.fetch("449151906")

    assert fetch.found
    assert fetch.error_code is None
    assert fetch.profile is not None
    assert fetch.profile.nickname.value == "Jugador"
    assert fetch.profile.reported_uid == "449151906"
    assert fetch.profile.region.value == "US"
    assert fetch.profile.likes.value == 1610
    assert fetch.profile.level.value == 61
    assert fetch.profile.clan_name.value == "TRVP_LIFE"
    assert fetch.profile.pet_level.value == 7
    assert fetch.profile.signature.value == "Juego limpio"

    assert len(client.calls) == 1
    url, kwargs = client.calls[0]
    assert url == PublicProfileSource.DEFAULT_URL
    assert kwargs["params"] == {"uid": "449151906"}
    assert "x-api-key" not in kwargs["headers"]


def test_public_source_is_configured_without_a_key():
    assert PublicProfileSource().configured is True
    assert PublicProfileSource().requires_region is False


def test_public_source_reports_http_503_as_temporary():
    class _Down(_Response):
        status_code = 503
        content = b"{}"

    class _Client:
        def get(self, url, **kwargs):
            return _Down()

    fetch = PublicProfileSource(client=_Client()).fetch("449151906")

    assert not fetch.found
    assert fetch.error_code == "error_temporal"
    assert fetch.http_status == 503
