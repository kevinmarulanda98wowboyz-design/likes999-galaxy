"""T-29 — resolver la región de un guest recién importado (fila sin región)."""

from __future__ import annotations

import base64
import datetime as dt

import pytest

from app.guests import crypto, garena, identity, store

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
    def __init__(self, *, data=None):
        self.data = data or {}
        self.calls: list[tuple] = []

    def read_profile(self, uid, region, **kwargs):
        self.calls.append((uid, region, kwargs))
        return _Response(self.data)


def _row(conn):
    return conn.execute(
        "SELECT uid, region, game_uid FROM guest WHERE uid=?", (OPEN_ID,)
    ).fetchone()


class TestResolveWithoutRegion:
    def test_a_row_without_region_is_resolved_from_the_profile(self, db):
        path, conn = db
        client = FakeClient(data={"data": {"region": "br", "uid": 7340922937}})
        result = identity.resolve(OPEN_ID, db_path=path, client=client)
        assert result["estado"] == "resuelto"
        assert result["region"] == "BR"
        assert _row(conn)["region"] == "BR"

    def test_the_empty_region_is_sent_with_the_marker_left_literal(self, db):
        path, _ = db
        client = FakeClient(data={"region": "BR", "uid": "1"})
        identity.resolve(OPEN_ID, db_path=path, client=client)
        uid, region, kwargs = client.calls[0]
        assert (uid, region) == (OPEN_ID, "")
        assert kwargs.get("keep_unfilled_region") is True

    def test_a_profile_without_region_leaves_the_row_untouched(self, db):
        path, conn = db
        client = FakeClient(data={"likes": 10, "uid": "1"})
        result = identity.resolve(OPEN_ID, db_path=path, client=client)
        assert result["estado"] == "sin_datos"
        assert result["motivo"] == "sin_region"
        assert _row(conn)["region"] == ""
        assert _row(conn)["game_uid"] == ""

    def test_the_open_id_is_never_replaced(self, db):
        path, conn = db
        identity.resolve(
            OPEN_ID,
            db_path=path,
            client=FakeClient(data={"region": "SG", "uid": "7340922937"}),
        )
        assert _row(conn)["uid"] == OPEN_ID
        assert _row(conn)["game_uid"] == "7340922937"


class TestSeedRegion:
    def test_it_seeds_the_region_before_resolving(self, db):
        path, conn = db
        seeded = identity.seed_region(OPEN_ID, "br", db_path=path)
        assert seeded["estado"] == "sembrada"
        assert seeded["region"] == "BR"
        assert _row(conn)["region"] == "BR"

        client = FakeClient(data={"region": "BR", "uid": "1"})
        identity.resolve(OPEN_ID, db_path=path, client=client)
        assert client.calls[0][1] == "BR"
        assert client.calls[0][2].get("keep_unfilled_region") is False

    def test_a_region_outside_the_whitelist_is_refused(self, db):
        path, conn = db
        result = identity.seed_region(OPEN_ID, "XX", db_path=path)
        assert result["estado"] == "region_no_permitida"
        assert "BR" in result["permitidas"]
        assert _row(conn)["region"] == ""

    def test_an_unknown_guest_is_reported(self, db):
        path, _ = db
        assert identity.seed_region("no-existe", "BR", db_path=path)["estado"] == (
            "guest_no_encontrado"
        )

    def test_a_known_region_is_always_substituted(self):
        rendered = garena.render_template(
            {"region": "{region}", "uid": "{uid}"},
            {"region": "BR", "uid": "1"},
            keep_unfilled=("region",),
        )
        assert rendered == {"region": "BR", "uid": "1"}
