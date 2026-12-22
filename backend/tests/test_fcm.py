"""Pruebas del transporte FCM HTTP v1 sin llamar a Google."""

from __future__ import annotations

import base64
import json

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app import fcm
from app.config import settings


def _account() -> str:
    return json.dumps(
        {
            "type": "service_account",
            "project_id": "griid-demo",
            "client_email": "push@griid-demo.iam.gserviceaccount.com",
            "private_key": "-----BEGIN PRIVATE KEY-----\nfake\n-----END PRIVATE KEY-----\n",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )


@pytest.fixture()
def fcm_account():
    previous_account = settings.fcm_service_account
    previous_project = settings.fcm_project_id
    object.__setattr__(settings, "fcm_service_account", _account())
    object.__setattr__(settings, "fcm_project_id", "")
    try:
        yield
    finally:
        object.__setattr__(settings, "fcm_service_account", previous_account)
        object.__setattr__(settings, "fcm_project_id", previous_project)


def test_fcm_is_disabled_without_a_service_account():
    previous = settings.fcm_service_account
    object.__setattr__(settings, "fcm_service_account", "")
    try:
        assert fcm.enabled() is False
    finally:
        object.__setattr__(settings, "fcm_service_account", previous)


def test_fcm_accepts_a_long_base64_service_account():
    payload = json.loads(_account())
    payload["padding"] = "x" * 400
    raw = base64.b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    assert len(raw) > 255
    assert fcm._decode_account(raw)["project_id"] == "griid-demo"


def test_fcm_reads_project_and_builds_android_message(fcm_account):
    assert fcm.enabled() is True
    assert fcm.project_id() == "griid-demo"
    message = fcm._message(
        "token-123",
        {
            "title": "Nuevo mensaje",
            "body": "Hola",
            "link": "/v2/chat/7",
            "kind": "mensaje",
            "tag": "msg:7",
        },
    )
    assert message["token"] == "token-123"
    assert message["notification"]["title"] == "Nuevo mensaje"
    assert message["data"]["link"] == "/v2/chat/7"
    assert message["android"]["priority"] == "HIGH"
    assert message["android"]["notification"]["channel_id"] == "griid_chat_v2"


def test_fcm_uses_activity_channel_for_non_chat(fcm_account):
    message = fcm._message(
        "token-123",
        {"title": "Nuevo seguidor", "body": "Alguien te sigue", "kind": "seguidor"},
    )
    assert message["android"]["notification"]["channel_id"] == "griid_activity_v2"


def test_fcm_signs_a_valid_service_account_jwt():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    assertion = fcm._signed_assertion(
        {
            "client_email": "push@griid-demo.iam.gserviceaccount.com",
            "private_key": pem,
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )
    header, claims, signature = assertion.split(".")
    decoded = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))
    assert decoded["iss"] == "push@griid-demo.iam.gserviceaccount.com"
    assert decoded["aud"] == "https://oauth2.googleapis.com/token"
    key.public_key().verify(
        base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)),
        f"{header}.{claims}".encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )


def test_fcm_reports_an_unregistered_token(fcm_account, monkeypatch):
    class Response:
        status_code = 404
        text = "UNREGISTERED"

    monkeypatch.setattr(fcm, "_access_token", lambda force=False: "access")
    monkeypatch.setattr(fcm, "_post", lambda message, token: Response())
    assert fcm.send("token-123", {"title": "Hola"}) == (False, True)


def test_fcm_accepts_a_valid_delivery(fcm_account, monkeypatch):
    class Response:
        status_code = 200
        text = "{}"

    monkeypatch.setattr(fcm, "_access_token", lambda force=False: "access")
    monkeypatch.setattr(fcm, "_post", lambda message, token: Response())
    assert fcm.send("token-123", {"title": "Hola"}) == (True, False)
