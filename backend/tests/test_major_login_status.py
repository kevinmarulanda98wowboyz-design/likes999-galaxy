"""MajorLogin: mapeo de estado HTTP a excepción, sin red real."""

from __future__ import annotations

import httpx
import pytest

from app.guests import garena, login
from app.guests.proto import login_pb2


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


def test_ok_parsea_sesion():
    payload = login_pb2.LoginRes(token="jwt-1", server_url="https://srv").SerializeToString()

    def handler(_request):
        return httpx.Response(200, content=payload)

    ses = _client(handler).major_login(open_id="1", login_token="t")
    assert ses.token == "jwt-1"
    assert ses.server_url == "https://srv"
