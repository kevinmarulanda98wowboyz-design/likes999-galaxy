"""T-40 — el like va cifrado (protobuf + PKCS7 + AES-CBC), no en JSON."""

from __future__ import annotations

import base64
import datetime as dt

import httpx
import pytest

from app.guests import cipher, garena, store, worker
from app.guests.proto.like_profile_pb2 import LikeProfile

KEY = bytes(range(16))
IV = bytes(range(16, 32))
NOW = dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.timezone.utc)
VECTOR = "393dd0a8f14674a03069dbd92e758ee88e7f21f66d014881746a2feb0e783043"
POOL_KEY = base64.b64encode(b"k" * 32).decode()


@pytest.fixture(autouse=True)
def _pool_key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", POOL_KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _yaml(tmp_path, *, cuerpo: str = "cifrado") -> str:
    text = f"""
endpoints:
  like:
    estado: capturado
    host: https://like.example.test
    method: POST
    path: /LikeProfile
    cuerpo: {cuerpo}
    body:
      target: "{{target_uid}}"
    response_fields: [transaction_id]
  refresh:
    estado: capturado
    host: https://like.example.test
    method: POST
    path: /RefreshToken
    response_fields: [access_token]
"""
    path = tmp_path / "garena.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_fixed_vector_is_exact():
    payload = cipher.like_payload("123", "BR", count=1, now=NOW, key=KEY, iv=IV)
    assert payload.hex() == VECTOR


def test_the_round_trip_recovers_the_message():
    payload = cipher.like_payload("123", "BR", count=2, now=NOW, key=KEY, iv=IV)
    message = LikeProfile()
    message.ParseFromString(cipher.decrypt_cbc(payload, KEY, IV))
    assert (message.uid, message.region, message.count) == ("123", "BR", 2)
    assert message.timestamp == 1700000000000


def test_without_keys_it_fails_closed_and_opens_no_socket(monkeypatch, tmp_path):
    monkeypatch.delenv("GARENA_MAIN_KEY", raising=False)
    monkeypatch.delenv("GARENA_MAIN_IV", raising=False)
    assert cipher.configured() is False
    with pytest.raises(cipher.CipherNotConfigured) as exc:
        cipher.like_payload("123", "BR", key=None, iv=None)
    assert exc.value.code == "cipher_sin_clave"

    calls = {"n": 0}

    def handler(request):  # pragma: no cover - no debe ejecutarse
        calls["n"] += 1
        return httpx.Response(200, json={})

    client = garena.GarenaClient(
        endpoints_path=_yaml(tmp_path), transport=httpx.MockTransport(handler)
    )
    with pytest.raises(cipher.CipherNotConfigured):
        client.send_like("at", "123", "BR")
    assert calls["n"] == 0


def test_a_cifrado_endpoint_sends_bytes_not_json(monkeypatch, tmp_path):
    monkeypatch.setenv("GARENA_MAIN_KEY", KEY.hex())
    monkeypatch.setenv("GARENA_MAIN_IV", IV.hex())
    seen = {}

    def handler(request):
        seen["content"] = request.content
        seen["type"] = request.headers.get("content-type", "")
        return httpx.Response(200, json={"transaction_id": "tx-1"})

    client = garena.GarenaClient(
        endpoints_path=_yaml(tmp_path), transport=httpx.MockTransport(handler)
    )
    response = client.send_like("at", "123", "BR")
    assert response.data["transaction_id"] == "tx-1"
    assert seen["type"].startswith("application/octet-stream")
    message = LikeProfile()
    message.ParseFromString(cipher.decrypt_cbc(seen["content"], KEY, IV))
    assert (message.uid, message.region) == ("123", "BR")


def test_a_json_endpoint_still_sends_json(monkeypatch, tmp_path):
    seen = {}

    def handler(request):
        seen["content"] = request.content
        seen["type"] = request.headers.get("content-type", "")
        return httpx.Response(200, json={"ok": True})

    client = garena.GarenaClient(
        endpoints_path=_yaml(tmp_path, cuerpo="json"),
        transport=httpx.MockTransport(handler),
    )
    client.send_like("at", "123", "BR")
    assert seen["type"].startswith("application/json")


def test_two_payloads_differ_because_of_the_timestamp():
    later = NOW + dt.timedelta(seconds=1)
    first = cipher.like_payload("123", "BR", now=NOW, key=KEY, iv=IV)
    second = cipher.like_payload("123", "BR", now=later, key=KEY, iv=IV)
    assert first != second


def test_the_yaml_rejects_an_unknown_body_kind(tmp_path):
    with pytest.raises(ValueError):
        garena.load_endpoints(_yaml(tmp_path, cuerpo="xml"))


class RejectingClient:
    """Fake client: el 4xx de negocio llega como GarenaRejectedError."""

    last_endpoint = None

    def send_like(self, token, target, region):
        raise garena.GarenaRejectedError("like: HTTP 400", status_code=400)

    def refresh(self, token):  # pragma: no cover - no hace falta
        raise AssertionError("no se esperaba refresh")


class UnauthorizedClient(RejectingClient):
    def send_like(self, token, target, region):
        raise garena.GarenaAuthError("like: HTTP 401", status_code=401)


def _pool(tmp_path):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = store.crypto.encrypt("ACCESS")
    refresh, _ = store.crypto.encrypt("REFRESH", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid="guest0001",
            region="BR",
            access_token_cifrado=access,
            refresh_token_cifrado=refresh,
            key_version=version,
            creado_en="2026-01-01T00:00:00+00:00",
            caduca_en="2030-01-01T00:00:00+00:00",
            state="libre",
            cooldown_until="",
        ),
    )
    conn.commit()
    conn.close()
    return path


def test_a_business_4xx_does_not_burn_the_guest(tmp_path):
    db = _pool(tmp_path)
    engine = worker.GuestPoolWorker(client=RejectingClient(), db_path=db, sleep=lambda s: None)
    outcome = engine.dispatch_many(
        order_id="o1", target_uid="7340922937", region="BR", amount=1
    )
    assert outcome.status == "fallido"
    assert outcome.detail == "guest:rechazo"
    conn = store.connect(db, create=False)
    try:
        assert store.state_of(conn, "guest0001") == "libre"
        assert conn.execute("SELECT COUNT(*) FROM like_sent").fetchone()[0] == 0
    finally:
        conn.close()


def test_a_401_still_burns_the_guest(tmp_path):
    db = _pool(tmp_path)
    engine = worker.GuestPoolWorker(
        client=UnauthorizedClient(), db_path=db, sleep=lambda s: None
    )
    outcome = engine.dispatch_many(
        order_id="o2", target_uid="7340922937", region="BR", amount=1
    )
    # Con un solo guest, tras quemarlo el claim ya no devuelve candidato.
    assert outcome.status == "fallido"
    assert outcome.detail in ("guest:credenciales", "guests_agotados")
    conn = store.connect(db, create=False)
    try:
        assert store.state_of(conn, "guest0001") == "quemada"
    finally:
        conn.close()
