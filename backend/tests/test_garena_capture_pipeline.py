"""El extractor acepta TOKEN y no mezcla el id_token de OAuth."""

from __future__ import annotations

import base64
import importlib.util
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "garena" / "extract.py"


def _load():
    spec = importlib.util.spec_from_file_location("garena_extract", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _b64(value: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


def test_oauth_id_token_is_not_harvested(tmp_path):
    module = _load()
    google = (
        f"{_b64({'alg': 'RS256'})}."
        f"{_b64({'iss': 'https://accounts.google.com', 'aud': 'client', 'exp': 9999999999})}."
        "abcdefghijklmnop"
    )
    raw = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n" + google.encode()
    log = tmp_path / "cap.log"
    log.write_text(f"OAUTH RES k1 {google}\nRES k1 {len(raw)} {raw.hex()}\n")
    out = tmp_path / "endpoint.json"
    assert module.main([str(log), str(out)]) == 0
    data = json.loads(out.read_text())
    assert data["token_values"] == []
    assert data["tokens"] == []


def test_openhands_session_token_is_not_harvested(tmp_path):
    module = _load()
    token = (
        f"{_b64({'alg': 'HS256'})}."
        f"{_b64({'aud': 'openhands:session', 'exp': 9999999999})}."
        "abcdefghijklmnop"
    )
    raw = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n" + token.encode()
    log = tmp_path / "cap.log"
    log.write_text(f"TOKEN RES k1 {token}\nRES k1 {len(raw)} {raw.hex()}\n")
    out = tmp_path / "endpoint.json"
    assert module.main([str(log), str(out)]) == 0
    data = json.loads(out.read_text())
    assert data["token_values"] == []
    assert data["tokens"] == []


def test_token_line_and_http_message_are_extracted(tmp_path):
    module = _load()
    now = int(time.time())
    token = (
        f"{_b64({'alg': 'HS256'})}."
        f"{_b64({'account_id': '123456789', 'lock_region': 'US', 'exp': now + 3600})}."
        "abcdefghijklmnop"
    )
    request = (
        f"GET /MajorLogin HTTP/1.1\r\nHost: client.us.freefiremobile.com\r\n"
        f"Authorization: Bearer {token}\r\n\r\n"
    ).encode()
    log = tmp_path / "cap.log"
    log.write_text(f"TOKEN REQ k1 {token}\nREQ k1 {len(request)} {request.hex()}\n")
    out = tmp_path / "endpoint.json"
    assert module.main([str(log), str(out)]) == 0
    data = json.loads(out.read_text())
    assert data["requests"] == 1
    assert data["token_values"] == [token]
    assert data["bearers"] == [token]
    assert data["urls"] == ["https://client.us.freefiremobile.com/MajorLogin"]
