"""MajorLogin: mapeo de estado HTTP a excepción, sin red real."""

from __future__ import annotations

import httpx
import pytest

from app.guests import garena, login
from app.guests.proto import login_pb2

JWT = "eyJ" + "a" * 60


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("GARENA_MAIN_KEY", "00" * 16)
    monkeypatch.setenv("GARENA_MAIN_IV", "11" * 16)


def _client(handler) -> garena.GarenaClient:
    return garena.GarenaClient(transport=httpx.MockTransport(handler), retries=0)


@pytest.mark.parametrize(
    "status, esperado",
    [
        (503, login.LoginTransientError),
        (500, login.LoginTransientError),
        (429, login.LoginTransientError),
        (401, login.LoginAuthError),
        (403, login.LoginAuthError),
    ],
)
def test_mapeo_de_estado(status, esperado):
    def handler(_request):
        return httpx.Response(status, content=b"x")

    with pytest.raises(esperado):
        _client(handler).major_login(open_id="1", login_token="t")


def test_singerror_no_quema():
    def handler(_request):
        return httpx.Response(200, content=b"SignErrorN: firma")

    with pytest.raises(login.LoginSignError):
        _client(handler).major_login(open_id="1", login_token="t")


def test_singerror_en_400_tambien_es_firma():
    """Garena devuelve el gate de firma como 400 + ``SignErrorN``."""

    def handler(_request):
        return httpx.Response(400, content=b"SignError1\n")

    with pytest.raises(login.LoginSignError):
        _client(handler).major_login(open_id="1", login_token="t")


def test_gop_token_failed_es_auth_por_cuenta():
    """Token OAuth caducado: es por cuenta (quema), no host-wide."""

    def handler(_request):
        return httpx.Response(400, content=b"\x00" * 64 + b"BR_GOP_TOKEN_AUTH_FAILED\n")

    with pytest.raises(login.LoginAuthError):
        _client(handler).major_login(open_id="1", login_token="t")


def test_envia_x_ga_sv_uno():
    """MajorLogin exige un ``X-GA-SV`` Unix fresco; un valor fijo da SignError1."""
    seen = {}

    def handler(request):
        seen["x-ga-sv"] = request.headers.get("X-GA-SV")
        payload = login_pb2.LoginRes(token=JWT, server_url="s").SerializeToString()
        return httpx.Response(200, content=payload)

    _client(handler).major_login(open_id="1", login_token="t")
    assert seen["x-ga-sv"].isdigit() and int(seen["x-ga-sv"]) > 1_700_000_000


def test_ob56_x_ga_sv_es_timestamp_no_el_sign():
    seen = {}

    def handler(request):
        seen["x-ga-sv"] = request.headers.get("X-GA-SV")
        payload = login_pb2.LoginRes(token=JWT, server_url="s").SerializeToString()
        return httpx.Response(200, content=payload)

    _client(handler).major_login(
        open_id="1", login_token="t", ob56=True, ob56_sign="1.abc"
    )
    assert seen["x-ga-sv"].isdigit() and int(seen["x-ga-sv"]) > 1_700_000_000


def test_ok_parsea_sesion():
    payload = login_pb2.LoginRes(token=JWT, server_url="https://srv").SerializeToString()

    def handler(_request):
        return httpx.Response(200, content=payload)

    ses = _client(handler).major_login(open_id="1", login_token="t")
    assert ses.token == JWT
    assert ses.server_url == "https://srv"


def test_respuesta_enmarcada_con_prefijo():
    payload = b"\x00" + login_pb2.LoginRes(
        token=JWT, server_url="https://srv"
    ).SerializeToString()

    def handler(_request):
        return httpx.Response(200, content=payload)

    ses = _client(handler).major_login(open_id="1", login_token="t")
    assert ses.token == JWT


def test_payload_lleva_campo_77():
    from app.guests import cipher

    seen = {}

    def handler(request):
        seen["plain"] = cipher.decrypt_cbc(
            request.content, login.LOGIN_KEY, login.LOGIN_IV
        )
        return httpx.Response(
            200, content=login_pb2.LoginRes(token=JWT).SerializeToString()
        )

    _client(handler).major_login(
        open_id="1", login_token="t", classic_marker=True
    )
    assert b"\xea\x04\x01\x34" in seen["plain"]


def test_open_id_type_configurable():
    from app.guests import cipher

    seen = {}

    def handler(request):
        seen["plain"] = cipher.decrypt_cbc(
            request.content, login.LOGIN_KEY, login.LOGIN_IV
        )
        return httpx.Response(
            200, content=login_pb2.LoginRes(token=JWT).SerializeToString()
        )

    _client(handler).major_login(open_id="1", login_token="t", open_id_type="1")
    assert b"\xba\x01\x01\x31" in seen["plain"]


def test_ob56_usa_host_headers_y_payload_completo():
    from app.guests import cipher

    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["method"] = request.method
        seen["release"] = request.headers.get("ReleaseVersion")
        seen["unity"] = request.headers.get("X-Unity-Version")
        seen["ua"] = request.headers.get("User-Agent")
        seen["ct"] = request.headers.get("Content-Type")
        seen["authorization"] = request.headers.get("Authorization")
        seen["plain"] = cipher.decrypt_cbc(
            request.content, login.LOGIN_KEY, login.LOGIN_IV
        )
        return httpx.Response(
            200, content=login_pb2.LoginRes(token=JWT).SerializeToString()
        )

    ses = _client(handler).major_login(
        open_id="1",
        login_token="t",
        platform_type="3",
        ob56=True,
        region="SAC",
        device_id="Google|fixed-device",
    )
    from app.guests import register

    assert ses.token == JWT
    assert seen["url"] == "https://loginbp.ppmainecoonghj.com/MajorLogin"
    assert seen["authorization"] == "Bearer"
    assert seen["method"] == "POST"
    assert seen["release"] == "OB56"
    assert seen["unity"] == "2018.4.12f1"
    assert seen["ua"].startswith("UnityPlayer/2018.4.12f1")
    assert "libcurl/8.5.0-DEV" in seen["ua"]
    assert seen["ct"] == "application/x-www-form-urlencoded"
    assert "x-ga-rv" not in {key.lower() for key in seen}
    fields = register.decode_fields(seen["plain"])
    assert fields[22] == [b"1"]
    assert fields[23] == [b"4"]
    assert fields[29] == [b"t"]
    assert fields[99] == [b"3"]
    assert 57 in fields


def test_ob56_envia_x_ga_sv_timestamp():
    seen = {}

    def handler(request):
        seen["sv"] = request.headers.get("X-GA-SV")
        return httpx.Response(
            200, content=login_pb2.LoginRes(token=JWT).SerializeToString()
        )

    _client(handler).major_login(
        open_id="1", login_token="t", ob56=True, platform_type="3", region="US"
    )
    assert seen["sv"].isdigit() and int(seen["sv"]) > 1_700_000_000
