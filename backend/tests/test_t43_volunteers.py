"""T-43 — origen, login_ref cifrado y estado `revocada` en el pool."""

from __future__ import annotations

import base64
import datetime as dt
import sqlite3

import pytest

from app.guests import crypto, importer, pool, store

HEADER = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _row(uid="100000001", huella="h1", extra=""):
    return (
        f"{uid},BR,ACCESS-SECRET,REFRESH-SECRET,{huella},Pixel 7,"
        f"2026-01-02T03:04:05+00:00,l1,{extra}\n"
    )


def _import(text, tmp_path, **kwargs):
    return importer.import_csv(
        text,
        db_path=tmp_path / "guests.db",
        cooldown_hours=0,
        now=NOW,
        **kwargs,
    )


def _insert(path, uid="g0001", *, state="libre", origen="propio", login=""):
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid=uid,
            region="BR",
            access_token_cifrado=access,
            refresh_token_cifrado=refresh,
            key_version=version,
            creado_en="2026-01-01T00:00:00+00:00",
            state=state,
            cooldown_until="",
            origen=origen,
            login_ref_cifrado=login,
        ),
    )
    conn.commit()
    return conn


def test_without_a_column_the_default_is_propio(tmp_path):
    result = _import(HEADER + _row(), tmp_path)
    assert result["insertadas"] == 1
    conn = store.connect(tmp_path / "guests.db", create=False)
    try:
        row = conn.execute("SELECT origen FROM guest").fetchone()
        assert row["origen"] == "propio"
    finally:
        conn.close()


def test_the_origen_flag_marks_every_row_as_volunteer(tmp_path):
    result = _import(HEADER + _row(), tmp_path, origen="voluntario")
    assert result["origen"] == "voluntario"
    conn = store.connect(tmp_path / "guests.db", create=False)
    try:
        assert conn.execute("SELECT origen FROM guest").fetchone()["origen"] == "voluntario"
        assert pool.pool_health(now=NOW, path=tmp_path / "guests.db").voluntarios == 1
    finally:
        conn.close()


def test_the_csv_column_wins_over_the_flag(tmp_path):
    header = HEADER.rstrip("\n") + ",origen\n"
    row = (
        "100000001,BR,ACCESS,REFRESH,h1,Pixel 7,"
        "2026-01-02T03:04:05+00:00,l1,,api\n"
    )
    _import(header + row, tmp_path, origen="voluntario")
    conn = store.connect(tmp_path / "guests.db", create=False)
    try:
        assert conn.execute("SELECT origen FROM guest").fetchone()["origen"] == "api"
    finally:
        conn.close()


def test_an_invalid_origen_is_rejected(tmp_path):
    header = HEADER.rstrip("\n") + ",origen\n"
    row = (
        "100000001,BR,ACCESS,REFRESH,h1,Pixel 7,"
        "2026-01-02T03:04:05+00:00,l1,,prestado\n"
    )
    result = _import(header + row, tmp_path)
    assert result["insertadas"] == 0
    assert any("origen_invalido" in p for p in result["rechazos"][0]["problems"])


def test_a_revoked_volunteer_is_neither_reclaimable_nor_burned(tmp_path):
    path = tmp_path / "guests.db"
    conn = _insert(path, origen="voluntario")
    store.mark_revoked(conn, "g0001", now=NOW)
    conn.commit()
    assert store.state_of(conn, "g0001") == "revocada"
    health = pool.pool_health(now=NOW, path=path)
    assert health.revocadas == 1
    assert health.vivas == 0
    assert health.reclamables == 0
    assert health.quemadas_7d == 0
    assert health.voluntarios == 1
    conn.close()


def test_purge_burned_does_not_touch_a_revoked_guest(tmp_path):
    path = tmp_path / "guests.db"
    conn = _insert(path, origen="voluntario")
    store.mark_revoked(conn, "g0001", now=NOW - dt.timedelta(days=30))
    conn.commit()
    assert store.purge_burned(conn, now=NOW, days=7) == 0
    assert store.state_of(conn, "g0001") == "revocada"
    conn.close()


def test_the_login_ref_is_encrypted_at_rest_and_only_its_presence_is_reported(tmp_path):
    header = HEADER.rstrip("\n") + ",login_ref\n"
    row = (
        "100000001,BR,ACCESS,REFRESH,h1,Pixel 7,"
        "2026-01-02T03:04:05+00:00,l1,,usuario@ejemplo.test\n"
    )
    result = _import(header + row, tmp_path)
    assert result["con_login_ref"] == 1
    assert "usuario@ejemplo.test" not in str(result)
    conn = store.connect(tmp_path / "guests.db", create=False)
    try:
        stored = conn.execute("SELECT login_ref_cifrado FROM guest").fetchone()[0]
        assert stored and "usuario@ejemplo.test" not in stored
        assert crypto.decrypt(stored, version="1") == "usuario@ejemplo.test"
        assert store.mask_login_ref(conn, "100000001") == "si"
    finally:
        conn.close()


def test_an_old_database_gains_the_columns_with_the_safe_default(tmp_path):
    path = tmp_path / "viejo.db"
    raw = sqlite3.connect(str(path))
    raw.executescript(
        """
        CREATE TABLE guest (
            uid TEXT PRIMARY KEY,
            access_token_cifrado TEXT NOT NULL,
            refresh_token_cifrado TEXT NOT NULL,
            key_version TEXT NOT NULL,
            region TEXT NOT NULL,
            state TEXT NOT NULL,
            cooldown_until TEXT NOT NULL,
            last_used_at TEXT NOT NULL DEFAULT '',
            creado_en TEXT NOT NULL
        );
        INSERT INTO guest VALUES ('g1','a','r','1','BR','libre','','','2026-01-01');
        """
    )
    raw.commit()
    raw.close()
    conn = store.connect(path, create=False)
    store.ensure_schema(conn)
    try:
        row = conn.execute("SELECT origen, login_ref_cifrado FROM guest").fetchone()
        assert row["origen"] == "propio"
        assert row["login_ref_cifrado"] == ""
    finally:
        conn.close()
