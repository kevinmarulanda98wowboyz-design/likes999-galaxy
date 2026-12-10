"""OAuth guest: firma HMAC y parseo con transporte falso."""

from __future__ import annotations

import json

import pytest

from app.guests import oauth


def test_register_firma_y_uid():
    calls = []

    def transport(url, data, headers):
        calls.append((url, data, headers))
        return 200, json.dumps({"data": {"uid": 123}}).encode()

    uid, password = oauth.register_guest(
        client_secret="s" * 64, password="P", transport=transport
    )
    assert uid == "123" and password == "P"
    url, data, headers = calls[0]
    assert url == oauth.REGISTER_JSON_URL
    assert headers["Authorization"].startswith("Signature ")
    assert json.loads(data) == {
        "app_id": 100067,
        "client_type": 2,
        "password": "P",
        "source": 2,
    }


def test_grant_devuelve_token():
    def transport(url, data, headers):
        return 200, json.dumps(
            {"access_token": "a", "open_id": "o", "refresh_token": "r"}
        ).encode()

    token = oauth.grant_token(
        uid="1", password="p", client_secret="s" * 64, transport=transport
    )
    assert token.access_token == "a"
    assert token.open_id == "o"
    assert token.refresh_token == "r"


def test_grant_error_es_oauth():
    def transport(url, data, headers):
        return 400, b'{"error":"bad"}'

    with pytest.raises(oauth.OAuthError):
        oauth.grant_token(
            uid="1", password="p", client_secret="s" * 64, transport=transport
        )


def test_sin_secret_es_config():
    with pytest.raises(oauth.OAuthConfigError):
        oauth.register_guest(client_secret="")
