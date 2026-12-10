"""Worker: MajorLogin antes del like y política de no-quema en fallos host-wide."""

from __future__ import annotations

import base64
import datetime as dt

import pytest

from app.guests import crypto, login, store, worker

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    yield path, conn
    conn.close()


def _add(conn, uid, region="BR"):
    access, version = crypto.encrypt(f"ACCESS-{uid}")
    refresh, _ = crypto.encrypt(f"REFRESH-{uid}", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid=uid,
            region=region,
            access_token_cifrado=access,
            refresh_token_cifrado=refresh,
            key_version=version,
            creado_en="2026-02-01T00:00:00+00:00",
            caduca_en="2027-01-01T00:00:00+00:00",
            state="libre",
            last_used_at="2026-03-01T10:00:00+00:00",
        ),
    )


class _Endpoint:
    response_fields = ("transaction_id",)


class _Session:
    def __init__(self, token="JWT", server_url="https://srv"):
        self.token = token
        self.server_url = server_url


class _Client:
    def __init__(self, *, login_error=None, session=None):
        self.login_error = login_error
        self.session = session or _Session()
        self.tokens = []
        self.last_endpoint = _Endpoint()

    def major_login(self, *, open_id, login_token, access_token=""):
        if self.login_error is not None:
            raise self.login_error
        return self.session

    def send_like(self, token, target_uid, region):
        self.tokens.append(token)
        return type("R", (), {"field": staticmethod(lambda name: "txn-1")})()


def _state(conn, uid):
    return conn.execute("SELECT state FROM guest WHERE uid=?", (uid,)).fetchone()["state"]


def test_login_success_uses_the_jwt(db):
    path, conn = db
    _add(conn, "100")
    client = _Client()
    out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
        order_id="o1", target_uid="999", region="BR", now=NOW
    )
    assert out.status == "enviado"
    assert client.tokens == ["JWT"]


def test_sign_error_does_not_burn_and_is_pending(db):
    path, conn = db
    _add(conn, "100")
    client = _Client(login_error=login.LoginSignError("bad sign"))
    out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
        order_id="o1", target_uid="999", region="BR", now=NOW
    )
    assert out.status == "pendiente"
    assert "login:firma" in out.detail
    assert client.tokens == []
    assert _state(conn, "100") != "quemada"


def test_auth_error_burns_the_guest(db):
    path, conn = db
    _add(conn, "100")
    client = _Client(login_error=login.LoginAuthError("HTTP 401"))
    out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
        order_id="o1", target_uid="999", region="BR", now=NOW
    )
    assert out.status == "fallido"
    assert client.tokens == []
    assert _state(conn, "100") == "quemada"
