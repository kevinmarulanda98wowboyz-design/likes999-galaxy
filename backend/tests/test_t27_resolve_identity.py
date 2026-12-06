"""T-27 — región y UID numérico del guest resueltos desde el perfil."""

from __future__ import annotations

import base64
import datetime as dt
import json

import pytest

from app.guests import crypto, identity, store
from app.guests.garena import EndpointPending
from app.guests.pool import pool_health

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
OPEN_ID = "ef0e2091c1ddcfd692bd05b1d54367a0"


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")
    monkeypatch.setenv("LIKES999_GUEST_REGIONS", "BR,SG,IND,US,NA")


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid=OPEN_ID,
            region="",
            access_token_cifrado=access,
            refresh_token_cifrado=refresh,
            key_version=version,
            creado_en="2026-02-01T00:00:00+00:00",
            state="libre",
            cooldown_until="",
            last_used_at="",
        ),
    )
    yield path, conn
    conn.close()


class _Response:
    def __init__(self, data):
        self.data = data


class FakeClient:
    def __init__(self, *, data=None, pending=None, error=None):
        self.data = data
        self.pending = pending
        self.error = error
        self.calls = 0

    def read_profile(self, uid, region, **kwargs):
        self.calls += 1
        if self.pending is not None:
            raise EndpointPending("profile", self.pending)
        if self.error is not None:
            raise self.error
        return _Response(self.data)


def _row(conn):
    return conn.execute(
        "SELECT uid, region, game_uid FROM guest WHERE uid=?", (OPEN_ID,)
    ).fetchone()


class TestPoolGate:
    def test_a_guest_without_region_is_not_reclaimable(self, db):
        path, conn = db
        assert pool_health(now=NOW, path=path).reclamables == 0
        assert store.claim(conn, "999", region="BR", now=NOW) is None

    def test_after_resolving_it_becomes_reclaimable(self, db):
        path, conn = db
        identity.resolve(
            OPEN_ID,
            db_path=path,
            client=FakeClient(data={"basicInfo": {"region": "BR", "accountId": "7340922937"}}),
        )
        assert pool_health(now=NOW, path=path).reclamables == 1
        assert store.claim(conn, "999", region="BR", now=NOW) == OPEN_ID


class TestResolve:
    def test_it_writes_region_and_numeric_uid_apart(self, db):
        path, conn = db
        result = identity.resolve(
            OPEN_ID,
            db_path=path,
            client=FakeClient(
                data={"basicInfo": {"region": "sg", "accountId": "7340922937", "uid": "7340922937"}}
            ),
        )
        assert result["estado"] == "resuelto"
        assert result["region"] == "SG"
        assert result["game_uid"] == "7340922937"
        row = _row(conn)
        assert row["uid"] == OPEN_ID          # el openId no se sustituye
        assert row["region"] == "SG"
        assert row["game_uid"] == "7340922937"

    def test_a_pending_endpoint_changes_nothing(self, db):
        path, conn = db
        result = identity.resolve(
            OPEN_ID,
            db_path=path,
            client=FakeClient(pending=["host", "path", "estado:capturado"]),
        )
        assert result["estado"] == "endpoint_pendiente"
        assert "host" in result["faltan"]
        row = _row(conn)
        assert row["region"] == "" and row["game_uid"] == ""

    def test_a_region_outside_the_whitelist_is_not_written(self, db):
        path, conn = db
        result = identity.resolve(
            OPEN_ID, db_path=path, client=FakeClient(data={"region": "XX", "uid": "1"})
        )
        assert result["estado"] == "sin_datos"
        assert result["motivo"] == "region_no_permitida"
        assert _row(conn)["region"] == ""

    def test_a_missing_numeric_uid_is_not_invented(self, db):
        path, conn = db
        result = identity.resolve(
            OPEN_ID, db_path=path, client=FakeClient(data={"region": "BR"})
        )
        assert result["estado"] == "sin_datos"
        assert result["motivo"] == "sin_uid_numerico"
        assert _row(conn)["game_uid"] == ""

    def test_a_network_error_does_not_touch_the_row(self, db):
        path, conn = db
        result = identity.resolve(
            OPEN_ID, db_path=path, client=FakeClient(error=TimeoutError("timeout"))
        )
        assert result["estado"] == "error"
        assert _row(conn)["region"] == ""

    def test_an_unknown_guest_is_reported(self, db):
        path, _ = db
        result = identity.resolve("no-existe", db_path=path, client=FakeClient(data={}))
        assert result["estado"] == "guest_no_encontrado"


class TestExtraction:
    def test_it_finds_values_in_nested_payloads(self):
        region, uid = identity.extract_identity(
            {"data": {"player": [{"server": "br", "player_id": 42}]}}
        )
        assert (region, uid) == ("BR", "42")

    def test_a_non_numeric_uid_is_rejected(self):
        with pytest.raises(identity.IdentityError) as exc:
            identity.extract_identity({"region": "BR", "uid": OPEN_ID})
        assert exc.value.code == "sin_uid_numerico"
