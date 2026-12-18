"""El JWT capturado entra al pool por el mismo vault, sin imprimirlo."""

from __future__ import annotations

import base64
import importlib.util
import json
import time
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from app.wire import garena_link, like_pool
from app.wire.user_vault import UserCreds

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "garena" / "pool_ingest.py"


def _load():
    spec = importlib.util.spec_from_file_location("garena_pool_ingest", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _b64(value: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


def _jwt(*, exp: int | None = None) -> str:
    now = int(time.time())
    claims = {
        "account_id": "8587184740",
        "external_uid": "8587184740",
        "lock_region": "US",
        "region": "US",
        "iat": now,
        "exp": exp if exp is not None else now + 3600,
        "platform": "1",
    }
    return f"{_b64({'alg': 'HS256'})}.{_b64(claims)}.abcdefghijklmnop"


@pytest.fixture()
def creds(tmp_path, monkeypatch):
    monkeypatch.setenv("LIKES999_LIKE_POOL_DB", str(tmp_path / "pool.db"))
    monkeypatch.setattr(garena_link, "verify_session", lambda session: (10, "US"))
    return UserCreds(tmp_path / "creds.db", key=Fernet.generate_key().decode())


def test_captured_jwt_enters_the_pool(creds):
    module = _load()
    token = _jwt()
    payload = {
        "token_values": [token],
        "entries": [
            {
                "bearer": token,
                "url": "https://client.us.freefiremobile.com/MajorLogin",
                "body_text": "",
            }
        ],
    }
    result = module.ingest_endpoint(payload, creds)
    assert result["tokens"] == 1
    assert result["ingested"][0]["uid"] == "8587184740"
    assert result["ingested"][0]["alias"] == "farm-8587184740"
    sessions = like_pool.load_sessions(creds)
    assert [(s.uid, s.alias, s.region, s.nivel) for s in sessions] == [
        ("8587184740", "farm-8587184740", "US", 10)
    ]
    assert token not in json.dumps(result)


def test_expired_jwt_is_not_stored(creds):
    module = _load()
    result = module.ingest_endpoint({"token_values": [_jwt(exp=int(time.time()) - 1)]}, creds)
    assert result["tokens"] == 1
    assert result["ingested"] == []
    assert result["skipped"][0]["reason"] == "jwt_expired"
    assert like_pool.load_sessions(creds) == []


def test_oauth_id_token_is_ignored(creds):
    module = _load()
    google = (
        f"{_b64({'alg': 'RS256'})}."
        f"{_b64({'iss': 'https://accounts.google.com', 'aud': 'client', 'exp': 9999999999})}."
        "abcdefghijklmnop"
    )
    result = module.ingest_endpoint({"token_values": [google]}, creds)
    assert result["tokens"] == 0
    assert result["ingested"] == []
    assert like_pool.load_sessions(creds) == []


def test_server_url_is_allowlisted():
    module = _load()
    token = _jwt()
    payload = {
        "entries": [
            {
                "bearer": token,
                "url": "https://client.us.freefiremobile.com/MajorLogin",
            }
        ]
    }
    assert module._server_for(token, payload) == "https://client.us.freefiremobile.com"
    assert module._server_for(token, payload, "https://127.0.0.1") == "https://client.us.freefiremobile.com"
    assert module._server_for(token, {"entries": []}, "https://127.0.0.1") == ""
