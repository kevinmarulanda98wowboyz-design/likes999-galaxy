"""Canje del callback sin red: code directo y callback de Facebook."""

from __future__ import annotations

import base64
import json
import time
import urllib.parse

from app.guests import garena, login, register
from app.wire import garena_link


def _jwt(claims: dict) -> str:
    def part(value: dict) -> str:
        raw = json.dumps(value, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    return f"{part({'alg': 'none'})}.{part(claims)}.firma"


def test_verify_session_reads_profile_with_the_jwt_account_id(monkeypatch):
    seen: list[str] = []
    inner = register.encode_fields({5: [b"US"], 6: [42]})
    raw = register.encode_fields({1: [inner]})

    class Response:
        status_code = 200

        def __init__(self) -> None:
            self.raw = raw

    class Client:
        base_url = ""

        def __init__(self, **kwargs) -> None:
            pass

        def read_profile(self, uid, region, access_token=""):
            seen.append(uid)
            return Response()

    monkeypatch.setattr(garena_link.garena, "GarenaClient", Client)
    session = garena_link.GarenaSession(
        access_token="access",
        refresh_token="",
        open_id="oid",
        uid="9223392704239397670",
        platform="3",
        jwt=_jwt(
            {
                "account_id": "19420719794",
                "lock_region": "US",
                "exp": int(time.time()) + 3600,
            }
        ),
        server_url="https://client.us.freefiremobile.com",
        region="US",
        platform_type="3",
    )
    level, region = garena_link.verify_session(session)
    assert (level, region) == (42, "US")
    assert seen == ["19420719794"]


def _fake_login(monkeypatch):
    def major_login(self, **kwargs):
        assert kwargs["open_id"] == "open"
        assert kwargs["open_id_type"] == "3"
        assert kwargs["platform_type"] == "3"
        return login.LoginSession(
            token="jwt",
            server_url="https://client.us.freefiremobile.com",
            account_id="8587184740",
            lock_region="US",
        )

    monkeypatch.setattr(garena.GarenaClient, "major_login", major_login)
    monkeypatch.setattr(
        garena_link,
        "_inspect_token",
        lambda access: {"open_id": "open", "platform": 3, "region": "US"},
    )


def test_code_callback_exchanges_and_builds_session(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def post(url, form, headers=None):
        calls.append((url, form))
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    session = garena_link.link_from_callback("gop100067://auth/?code=abc")
    assert session.uid == "8587184740"
    assert session.region == "US"
    assert session.platform_type == "3"
    assert calls[0][0] == garena_link.TOKEN_URL
    assert calls[0][1]["code"] == "abc"
    assert calls[0][1]["redirect_uri"] == "gop100067://auth/"


def test_facebook_callback_uses_state_redirect(monkeypatch):
    calls: list[tuple[str, dict]] = []
    redirect = "https://api.ff.garena.co.id/auth/auth/callback_n?site=1"
    state = "fb_state-" + urllib.parse.urlencode(
        {"redirect_uri": redirect, "client_id": "100067"}
    )

    def post(url, form, headers=None):
        calls.append((url, form))
        if url == garena_link.FACEBOOK_EXCHANGE_URL:
            assert form["facebook_access_token"] == "fb-token"
            assert form["redirect_uri"] == redirect
            return {"code": "garena-code"}
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    raw = (
        "https://auth.garena.com/universal/oauth/facebook"
        f"#access_token=fb-token&state={urllib.parse.quote(state)}"
    )
    session = garena_link.link_from_callback(raw)
    assert session.uid == "8587184740"
    assert calls[0][0] == garena_link.FACEBOOK_EXCHANGE_URL
    assert calls[1][1]["redirect_uri"] == redirect
    assert calls[1][1]["code"] == "garena-code"


def test_facebook_consent_state_from_garena_uses_the_game_redirect(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def post(url, form, headers=None):
        calls.append((url, form))
        if url == garena_link.FACEBOOK_EXCHANGE_URL:
            return {"code": "garena-code"}
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    state = (
        "71a226e94d72422eb50ffcc943222e4e-"
        "platform=3&all_platforms=1&client_id=100067&"
        "redirect_uri=gop100067%3A%2F%2Fauth%2F&"
        "response_type=code&locale=en-SG"
    )
    raw = (
        "https://auth.garena.com/universal/oauth/facebook"
        f"#access_token=fb-token&state={urllib.parse.quote(state)}"
    )
    session = garena_link.link_from_callback(raw)
    assert session.platform_type == "3"
    assert calls[0][1]["redirect_uri"] == "gop100067://auth/"
    assert calls[1][1]["redirect_uri"] == "gop100067://auth/"
    assert calls[1][1]["code"] == "garena-code"


def test_decode_level_and_region_from_basic_info():
    from app.guests import register

    basic = register.encode_fields({1: [8587184740], 5: [b"US"], 6: [57]})
    raw = register.encode_fields({1: [basic]})
    assert register.decode_level(raw) == 57
    assert register.decode_region(raw) == "US"


def test_major_login_retries_ob56_on_503(monkeypatch):
    calls: list[dict] = []

    def major_login(self, **kwargs):
        calls.append(kwargs)
        if not kwargs.get("ob56"):
            status = 500
            raise login.LoginTransientError(
                f"MajorLogin HTTP {status}", status=status, body=b""
            )
        return login.LoginSession(
            token="jwt",
            server_url="https://client.us.freefiremobile.com",
            account_id="8587184740",
            lock_region="US",
        )

    monkeypatch.setattr(garena.GarenaClient, "major_login", major_login)
    session = garena_link._major_login(
        garena.GarenaClient(),
        open_id="open",
        access="access",
        platform="3",
        region="US",
    )
    assert session.token == "jwt"
    assert calls[-1]["ob56"] is True


def test_guest_link_uses_uid_password_and_platform_one(monkeypatch):
    class Token:
        access_token = "guest-access"
        refresh_token = "guest-refresh"
        open_id = "guest-open"

    def grant_token(**kwargs):
        assert kwargs == {"uid": "123456789", "password": "pw"}
        return Token()

    def major_login(self, **kwargs):
        assert kwargs["open_id"] == "guest-open"
        assert kwargs["platform_type"] == "1"
        return login.LoginSession(
            token="guest-jwt",
            server_url="https://client.us.freefiremobile.com",
            account_id="123456789",
            lock_region="US",
        )

    monkeypatch.setattr(garena_link.oauth, "grant_token", grant_token)
    monkeypatch.setattr(garena.GarenaClient, "major_login", major_login)
    monkeypatch.setattr(garena_link, "verify_session", lambda session: (57, "US"))
    session = garena_link.link_guest("123456789", "pw")
    assert session.uid == "123456789"
    assert session.jwt == "guest-jwt"
    assert session.platform_type == "1"
    assert session.refresh_token == "guest-refresh"


def test_https_callback_uses_its_own_redirect(monkeypatch):
    calls: list[tuple[str, dict]] = []
    redirect = "https://griid.online/sso/callback"

    def post(url, form, headers=None):
        calls.append((url, form))
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback(
        "https://griid.online/sso/callback?code=abc&app_id=100067"
    )
    assert calls[0][1]["redirect_uri"] == redirect
    assert calls[0][1]["code"] == "abc"


def test_extract_eat_from_discstore_url_and_bare_token():
    token = "a" * 128
    assert (
        garena_link._extract_eat(
            "https://discstore.kiosgamer.co.id/?eat=" + token + "&region=US"
        )
        == token
    )
    assert garena_link._extract_eat(token) == token
    assert garena_link._extract_eat("https://griid.online/sso?code=abc") == ""


def test_eat_callback_uses_support_and_inspect(monkeypatch):
    monkeypatch.setattr(
        garena_link,
        "_support_token",
        lambda eat: {
            "access_token": "access",
            "account_id": "8587184740",
            "region": "US",
            "nickname": "nick",
        },
    )
    monkeypatch.setattr(
        garena_link,
        "_inspect_token",
        lambda access: {"open_id": "open", "platform": 3},
    )
    _fake_login(monkeypatch)
    session = garena_link.link_from_callback(
        "https://discstore.kiosgamer.co.id/?eat=" + "b" * 128 + "&region=US"
    )
    assert session.uid == "8587184740"
    assert session.region == "US"
    assert session.platform_type == "3"
    assert session.open_id == "open"
    assert session.access_token == "access"


def test_major_login_host_does_not_change_with_region(monkeypatch):
    from app.wire import garena_link

    monkeypatch.delenv("GARENA_MAJOR_LOGIN_FALLBACK_HOST", raising=False)
    assert garena_link._login_hosts("US") == ["https://loginbp.ppmainecoonghj.com"]
    assert garena_link._login_hosts("SAC") == ["https://loginbp.ppmainecoonghj.com"]


def test_auth_url_requests_the_game_scope(monkeypatch):
    from app.guests import sso

    monkeypatch.delenv("GARENA_SSO_SCOPE", raising=False)
    url = sso.auth_url("")
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert query["scope"] == [sso.DEFAULT_SCOPE]
    assert "display" not in query
    assert query["platform"] == ["4"]
    assert query["redirect_uri"] == ["gop100067://auth/"]


def test_json_code_uses_the_game_redirect(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def post(url, form, headers=None):
        calls.append((url, form))
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback('{"code":"json-code"}')
    assert calls[0][1]["redirect_uri"] == "gop100067://auth/"


def test_raw_code_is_accepted(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def post(url, form, headers=None):
        calls.append((url, form))
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback("abcdefghijk")
    assert calls[0][1]["code"] == "abcdefghijk"


def test_user_denied_callback_is_not_treated_as_a_code():
    callback = (
        "https://api.ff.garena.co.id/auth/auth/callback_n"
        "?site=https%3A%2F%2Fapi-recompensas-br.pagostore.com"
        "%2Foauth%2Fcallback_redirect1%2F&error=error_user_denied"
    )
    try:
        garena_link.link_from_callback(callback)
    except garena_link.LinkFailure as exc:
        assert exc.code == "sso_denied"
        assert exc.diagnostic.get("reason") == "error_user_denied"
    else:
        raise AssertionError("el callback denegado no debe canjearse")


def test_url_callback_ignores_a_stale_redirect_override(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def post(url, form, headers=None):
        calls.append((url, form))
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback(
        "https://api-recompensas-br.pagostore.com/oauth/callback_redirect1/"
        "?code=" + "a" * 64 + "&app_id=100067",
        redirect_override="https://griid.online/sso/done",
    )
    assert calls[0][1]["redirect_uri"] == garena_link.PAGOSTORE_REDIRECT


def test_json_code_ignores_a_stale_redirect_override(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def post(url, form, headers=None):
        calls.append((url, form))
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback(
        '{"code":"json-code"}',
        redirect_override="https://griid.online/sso/done",
    )
    assert calls[0][1]["redirect_uri"] == "gop100067://auth/"


def test_pagostore_callback_exchanges_against_its_own_redirect(monkeypatch):
    calls: list[tuple[str, dict]] = []
    redirect = garena_link.PAGOSTORE_REDIRECT
    callback = (
        "https://api-recompensas-br.pagostore.com/oauth/callback_redirect1/"
        "?code=pagostore-code&app_id=100067"
    )

    def post(url, form, headers=None):
        calls.append((url, form))
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback(callback)
    assert calls[0][1]["code"] == "pagostore-code"
    assert calls[0][1]["redirect_uri"] == redirect


def test_bare_code_uses_the_game_redirect(monkeypatch):
    calls: list[tuple[str, dict]] = []
    def post(url, form, headers=None):
        calls.append((url, form))
        return {"access_token": "access", "open_id": "open", "platform": "3"}
    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback("a" * 64)
    assert calls[0][1]["redirect_uri"] == "gop100067://auth/"


def test_pagostore_code_does_not_fallback_redirect(monkeypatch):
    calls: list[str] = []
    def post(url, form, headers=None):
        calls.append(form["redirect_uri"])
        return {"access_token": "access", "open_id": "open", "platform": "3"}
    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback(
        "https://api-recompensas-br.pagostore.com/oauth/callback_redirect1/"
        "?code=" + "a" * 64 + "&app_id=100067"
    )
    assert calls == [garena_link.PAGOSTORE_REDIRECT]


def test_major_login_retries_ob56_on_500(monkeypatch):
    calls: list[dict] = []

    def major_login(self, **kwargs):
        calls.append(kwargs)
        if not kwargs.get("ob56"):
            raise login.LoginTransientError(
                "MajorLogin HTTP 500", status=500, body=b""
            )
        return login.LoginSession(
            token="jwt",
            server_url="https://client.us.freefiremobile.com",
            account_id="8587184740",
            lock_region="US",
        )

    monkeypatch.setattr(garena.GarenaClient, "major_login", major_login)
    session = garena_link._major_login(
        garena.GarenaClient(),
        open_id="open",
        access="access",
        platform="3",
        region="US",
    )
    assert session.token == "jwt"
    assert calls[-1]["ob56"] is True


def test_discountstore_callback_uses_the_discountstore_eat(monkeypatch):
    eat = "e" * 128
    monkeypatch.setattr(garena_link, "_eat_from_code", lambda code: eat)
    seen = {}

    def link_eat(value, **kwargs):
        seen["eat"] = value
        return garena_link.GarenaSession(
            access_token="access",
            refresh_token="refresh",
            open_id="open",
            uid="8587184740",
            platform="3",
            jwt="jwt",
            server_url="",
            region="SAC",
            platform_type="3",
        )

    monkeypatch.setattr(garena_link, "_link_eat", link_eat)
    session = garena_link.link_from_callback(
        "https://api-discountstore.kiosgamer.gameid.garena.co.id"
        "/oauth/callback_redirect/?code=" + "a" * 64 + "&app_id=100067"
    )
    assert seen["eat"] == eat
    assert session.region == "SAC"


def test_pagostore_code_skips_discountstore_and_exchanges_directly(monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(garena_link, "_eat_from_code", lambda code: called.append(code) or "")
    calls: list[dict] = []

    def post(url, form, headers=None):
        calls.append(form)
        return {"access_token": "access", "open_id": "open", "platform": "3"}

    _fake_login(monkeypatch)
    monkeypatch.setattr(garena_link, "_post_form", post)
    garena_link.link_from_callback(
        "https://api-recompensas-br.pagostore.com/oauth/callback_redirect1/"
        "?code=" + "a" * 64 + "&app_id=100067"
    )
    assert called == []
    assert calls[0]["redirect_uri"] == garena_link.PAGOSTORE_REDIRECT


def test_auth_url_encodes_configured_scopes_with_plus(monkeypatch):
    from app.guests import sso

    monkeypatch.setenv("GARENA_SSO_SCOPE", "get_friends_info get_user_info")
    url = sso.auth_url("")
    assert "scope=get_friends_info+get_user_info" in url


def test_refresh_session_rotates_access_and_verifies(monkeypatch):
    seen: dict[str, str] = {}

    def post(url, form, headers=None):
        seen["url"] = url
        seen["refresh"] = form["refresh_token"]
        return {"access_token": "new-access", "refresh_token": "new-refresh"}

    def major_login(self, **kwargs):
        assert kwargs["login_token"] == "new-access"
        return login.LoginSession(
            token="new-jwt",
            server_url="https://client.us.freefiremobile.com",
            account_id="123456789",
            lock_region="US",
        )

    monkeypatch.setattr(garena_link, "_post_form", post)
    monkeypatch.setattr(garena.GarenaClient, "major_login", major_login)
    monkeypatch.setattr(garena_link, "verify_session", lambda session: (57, "US"))
    session = garena_link.GarenaSession(
        access_token="old-access",
        refresh_token="old-refresh",
        open_id="open",
        uid="123456789",
        platform="1",
        jwt="old-jwt",
        server_url="https://client.us.freefiremobile.com",
        region="US",
        platform_type="1",
    )
    garena_link.refresh_session(session)
    assert seen["url"] == garena_link.TOKEN_URL
    assert seen["refresh"] == "old-refresh"
    assert session.access_token == "new-access"
    assert session.refresh_token == "new-refresh"
    assert session.jwt == "new-jwt"


def test_ob56_payload_uses_the_token_platform_everywhere():
    from app.guests import register

    raw = login.encode_login_payload_ob56(
        "open", "access", open_id_type="3", platform_type="3", client_using="3"
    )
    fields = register.decode_fields(raw)
    assert fields[22] == [b"open"]
    assert fields[29] == [b"access"]
    assert fields[23] == [b"3"]
    assert len(fields[57][0]) == 32
    assert fields[5] == [3]
    assert fields[88] == [3]


def test_dump_builds_major_login_without_sending(monkeypatch):
    calls: list[dict] = []

    def post(url, form, headers=None):
        return {
            "access_token": "access",
            "open_id": "open",
            "platform": "3",
            "region": "US",
        }

    def major_login(self, **kwargs):
        calls.append(kwargs)
        raise AssertionError("dump no debe enviar MajorLogin")

    monkeypatch.setattr(garena_link, "_post_form", post)
    monkeypatch.setattr(garena.GarenaClient, "major_login", major_login)
    dump = garena_link.dump_from_callback("gop100067://auth/?code=abc")
    assert calls == []
    assert dump["url"] == "https://loginbp.ppmainecoonghj.com/MajorLogin"
    assert dump["platform"] == "3"
    assert dump["open_id"] == "open"
    assert dump["headers"]["X-GA-SV"].isdigit()
    assert int(dump["headers"]["X-GA-SV"]) > 1_700_000_000
    assert dump["body_pb"]["22"] == [b"open".hex()]
    assert len(dump["body_pb"]["57"][0]) == 64
    assert dump["body_hex"]


def test_token_open_id_wins_over_inspect(monkeypatch):
    seen: dict = {}

    def major_login(self, **kwargs):
        seen.update(kwargs)
        return login.LoginSession(token="jwt", account_id="1", lock_region="US")

    monkeypatch.setattr(garena.GarenaClient, "major_login", major_login)
    monkeypatch.setattr(
        garena_link,
        "_inspect_token",
        lambda access: {"open_id": "inspect-open", "platform": 1, "region": "US"},
    )
    garena_link._login_with_token(
        access="access", open_id="token-open", platform="3"
    )
    assert seen["open_id"] == "token-open"
    assert seen["open_id_type"] == "3"
    assert seen["platform_type"] == "3"
