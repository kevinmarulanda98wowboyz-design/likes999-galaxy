"""T-50 — el techo medido por cuenta llega al pool (``likes_dia``)."""

from __future__ import annotations

import base64
import datetime as dt
import sqlite3

import pytest

from app.guests import importer, pool, store

HEADER = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 6, 1, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _row(uid, extra=""):
    return (
        f"{uid},BR,A,R,h-{uid},Pixel,2026-01-02T03:04:05+00:00,l1,{extra}\n"
    )


def _import(text, tmp_path, **kwargs):
    return importer.import_csv(
        text, db_path=tmp_path / "guests.db", cooldown_hours=0, now=NOW, **kwargs
    )


class TestCeiling:
    def test_without_a_measurement_the_default_is_four(self):
        assert pool.per_guest_ceiling(0) == 4
        assert pool.per_guest_ceiling(None) == 4

    def test_a_measured_seven_raises_the_ceiling(self):
        assert pool.per_guest_ceiling(7) == 7

    def test_the_hard_cap_is_the_garena_ceiling(self):
        assert pool.per_guest_ceiling(500) == pool.MAX_LIKES_PER_GUEST_DAY


class TestCsv:
    def test_a_likes_dia_column_raises_the_daily_ceiling(self, tmp_path):
        result = _import(
            HEADER + _row("100000001", extra="") + "", tmp_path
        )
        assert result["insertadas"] == 1
        _import_with_dia = importer.import_csv(
            "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota,likes_dia\n"
            + "200000002,BR,A,R,h2,Pixel,2026-01-02T03:04:05+00:00,l2,,7\n",
            db_path=tmp_path / "guests.db",
            cooldown_hours=0,
            now=NOW,
        )
        assert _import_with_dia["insertadas"] == 1
        health = pool.pool_health(now=NOW, path=tmp_path / "guests.db")
        assert health.reclamables == 2
        assert health.techo_dia == 4 + 7

    def test_a_non_numeric_value_is_rejected(self, tmp_path):
        result = importer.import_csv(
            "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota,likes_dia\n"
            + "300000003,BR,A,R,h3,Pixel,2026-01-02T03:04:05+00:00,l3,,muchos\n",
            db_path=tmp_path / "guests.db",
            cooldown_hours=0,
            now=NOW,
        )
        assert result["insertadas"] == 0
        assert result["rechazos"][0]["problems"] == ["likes_dia_invalido:muchos"]

    def test_an_old_table_without_the_column_still_counts(self, tmp_path):
        path = tmp_path / "viejo.db"
        conn = sqlite3.connect(path)
        # Base de T-43: tiene ``origen`` pero no la columna nueva ``likes_dia``.
        conn.execute(
            "CREATE TABLE guest (uid TEXT PRIMARY KEY, state TEXT, cooldown_until TEXT,"
            " region TEXT, last_used_at TEXT, origen TEXT)"
        )
        conn.execute(
            "INSERT INTO guest VALUES"
            " ('g1','libre','','BR','','propio'),"
            " ('g2','libre','','BR','','propio')"
        )
        conn.commit()
        conn.close()
        health = pool.pool_health(now=NOW, path=path)
        assert health.reclamables == 2
        assert health.techo_dia == 2 * pool.LIKES_PER_GUEST_DAY
