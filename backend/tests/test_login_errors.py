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
    plain = cipher.decrypt_cbc(body, cipher.main_key(), cipher.main_iv())
    req = login_pb2.LoginReq()
    req.ParseFromString(plain)
    assert req.open_id == "9"
    assert req.login_token == "abc"
    assert req.orign_platform_type == login.PLATFORM_VALUE


def test_el_cuerpo_no_viaja_en_claro():
    body = login.build_login_request(open_id="9", login_token="secreto")
    assert b"secreto" not in body
    assert b"login_token" not in body


def test_sin_claves_es_config(monkeypatch):
    monkeypatch.delenv("GARENA_MAIN_KEY", raising=False)
    with pytest.raises(login.LoginConfigError):
        login.build_login_request(open_id="9", login_token="abc")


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
