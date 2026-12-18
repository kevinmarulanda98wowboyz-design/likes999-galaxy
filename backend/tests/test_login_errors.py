"""MajorLogin: construcción del payload y clasificación de errores."""

from __future__ import annotations

import pytest

from app.guests import login
from app.guests.proto import login_pb2


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("GARENA_MAIN_KEY", "00" * 16)
    monkeypatch.setenv("GARENA_MAIN_IV", "11" * 16)


def test_roundtrip_padded_to_block():
    body = login.build_login_request(open_id="9", login_token="abc")
    assert len(body) % 16 == 0
    assert body


def test_cuerpo_cifrado_roundtrip():
    from app.guests import cipher

    body = login.build_login_request(open_id="9", login_token="abc")
    plain = cipher.decrypt_cbc(body, login.LOGIN_KEY, login.LOGIN_IV)
    req = login_pb2.LoginReq()
    req.ParseFromString(plain)
    assert req.open_id == "9"
    assert req.login_token == "abc"
    assert req.orign_platform_type == login.PLATFORM_VALUE


def test_el_cuerpo_no_viaja_en_claro():
    body = login.build_login_request(open_id="9", login_token="secreto")
    assert b"secreto" not in body
    assert b"login_token" not in body


def test_sin_claves_usa_la_clave_del_cliente(monkeypatch):
    monkeypatch.delenv("GARENA_MAIN_KEY", raising=False)
    body = login.build_login_request(open_id="9", login_token="abc")
    assert body


def test_singerror_es_transitorio():
    assert issubclass(login.LoginSignError, login.LoginTransientError)


def test_respuesta_vacia_es_auth():
    with pytest.raises(login.LoginAuthError):
        login.parse_login_response(login_pb2.LoginRes().SerializeToString())


def test_prefijo_singerror_es_firma():
    with pytest.raises(login.LoginSignError):
        login.parse_login_response(b"SignErrorN: firma invalida")


def test_respuesta_valida_devuelve_sesion():
    jwt = "eyJ" + "a" * 60
    raw = login_pb2.LoginRes(token=jwt, server_url="https://srv").SerializeToString()
    ses = login.parse_login_response(raw)
    assert ses.token == jwt
    assert ses.server_url == "https://srv"


def test_payload_ob56_incluye_version_y_codigo():
    raw = login.encode_login_payload_ob56(
        "1", "token", open_id_type="1", platform_type="3", region="US"
    )
    assert b"1.135.1" in raw
    assert b"2019121489" in raw
    from app.guests import register

    assert register.decode_fields(raw)[5] == [3]


def test_vercfg_field_usa_pipe_y_md5():
    gamevar = 'var_name,comment\nfoo,"bar,baz"\n'
    field = login.build_vercfg_field("https://cdn/", "https://ab/", gamevar)
    assert field == (
        "https://cdn/|https://ab/|"
        + login.hashlib.md5(gamevar.encode()).hexdigest()
    )


def test_vercfg_raw_reproduce_ver_info_integrity():
    gamevar = 'var_name,comment\nfoo,"bar,baz"\n'
    raw = login.build_vercfg_raw(
        "https://cdn/", "https://ab/", gamevar, "1.abc"
    )
    assert raw == (
        "https://cdn/"
        "https://ab/"
        + gamevar
        + "1.abc"
        + login.hashlib.md5(gamevar.encode()).hexdigest()
    )


def test_payload_ob56_usa_vercfg_raw_y_sign_en_106_107():
    from app.guests import register

    payload = login.encode_login_payload_ob56(
        "1",
        "token",
        open_id_type="1",
        platform_type="3",
        region="US",
        vercfg_raw="RAW",
        vercfg_sign="1.sign",
    )
    fields = register.decode_fields(payload)
    assert fields[106] == [b"RAW"]
    assert fields[107] == [b"1.sign"]


def test_major_login_reintenta_ob56_tras_gate_de_version():
    from app.wire import garena_link

    class FakeClient:
        def __init__(self):
            self.calls = []

        def major_login(self, **kwargs):
            self.calls.append(kwargs)
            if len(self.calls) == 1:
                raise login.LoginTransientError(
                    "MajorLogin HTTP 400: b'BR_LOGIN_VERSION_NOT_ALLOW\\n'"
                )
            return login.LoginSession(token="jwt")

    client = FakeClient()
    session = garena_link._major_login(
        client, open_id="1", access="token", platform="3", region="SAC"
    )
    assert session.token == "jwt"
    assert len(client.calls) == 2
    assert client.calls[1]["ob56"] is True
    assert client.calls[1]["region"] == "SAC"
