"""MajorRegister: payload OB55, XOR y cabeceras."""

from __future__ import annotations

import httpx
import pytest

from app.guests import garena, login, register


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("GARENA_MAIN_KEY", "00" * 16)
    monkeypatch.setenv("GARENA_MAIN_IV", "11" * 16)


def test_xor_open_id_es_determinista_y_no_identidad():
    first = register.xor_open_id("abc")
    assert first == register.xor_open_id("abc")
    assert first != b"abc"
    assert len(first) == 3


def test_payload_campos_clave():
    raw = register.build_register_payload(
        open_id="oid", access_token="tok", nickname="Nick1", region="US", ip="1.2.3.4"
    )
    fields = register.decode_fields(raw)
    assert fields[1] == [b"Nick1"]
    assert fields[2] == [b"tok"]
    assert fields[3] == [b"oid"]
    assert fields[14] == [register.xor_open_id("oid")]
    assert fields[15] == [b"US"]
    assert fields[22] == [b"oid"]
    assert fields[23] == [b"4"]
    assert fields[29] == [b"tok"]
    assert fields[99] == [b"4"]


def test_register_envia_bearer_y_x_ga_sv_unix():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("Authorization")
        seen["sv"] = request.headers.get("X-GA-SV")
        return httpx.Response(200, content=b"")

    client = garena.GarenaClient(transport=httpx.MockTransport(handler), retries=0)
    client.major_register(
        open_id="o", access_token="tok", nickname="Nick1", region="US"
    )
    assert seen["auth"] == "Bearer tok"
    assert seen["sv"].isdigit() and len(seen["sv"]) >= 10


def test_register_mapea_estado():
    def handler(_request):
        return httpx.Response(500, content=b"x")

    client = garena.GarenaClient(transport=httpx.MockTransport(handler), retries=0)
    with pytest.raises(login.LoginTransientError):
        client.major_register(
            open_id="o", access_token="t", nickname="Nick1", region="US"
        )


def test_seed_reproducible():
    def payload(seed):
        return register.build_register_payload(
            open_id="o", access_token="t", nickname="N", region="US", seed=seed
        )

    a = register.decode_fields(payload("s1"))
    b = register.decode_fields(payload("s1"))
    c = register.decode_fields(payload("s2"))
    assert a[57] == b[57]
    assert a[57] != c[57]


def test_version_en_yaml():
    from pathlib import Path

    from app.guests import version

    yaml_text = (
        Path(__file__).resolve().parents[2] / "config" / "garena.yaml"
    ).read_text(encoding="utf-8")
    assert version.RELEASE in yaml_text
    assert version.UNITY in yaml_text
    assert version.UA_LOGIN in yaml_text
    assert version.UA_REGISTER in yaml_text


def test_decode_likes():
    inner = register.encode_fields({1: [123], 21: [99]})
    raw = register.encode_fields({1: [inner], 2: [b"x"]})
    assert register.decode_likes(raw) == 99
    assert register.decode_likes(b"\x00\x00" + raw) == 99
    assert register.decode_likes(b"") is None
