"""T-36 — autonomía del pool: cuántos días aguanta a un ritmo diario."""

from __future__ import annotations

import base64
import datetime as dt

import pytest

from app import boost
from app.guests import crypto, pool, store

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _make_db(path, count, *, region="BR", cooldown=""):
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    for index in range(count):
        store.insert_guest(
            conn,
            store.GuestRow(
                uid=f"g{index:04d}",
                region=region,
                access_token_cifrado=access,
                refresh_token_cifrado=refresh,
                key_version=version,
                creado_en="2026-02-01T00:00:00+00:00",
                state="libre",
                cooldown_until=cooldown,
                last_used_at="",
            ),
        )
    conn.commit()
    conn.close()
    return path


def test_140_guests_at_100_a_day_last_one_day_without_ttl(tmp_path):
    db = _make_db(tmp_path / "g.db", 140)
    report = pool.autonomia(100, now=NOW, path=db, ttl_hours=0)
    assert report["dias"] == 1
    assert report["regiones"]["BR"]["estado"] == "limitado"
    assert "Te quedan 1 dia" in report["frase"]


def test_with_ttl_24_the_pool_is_sustainable(tmp_path):
    db = _make_db(tmp_path / "g.db", 140)
    report = pool.autonomia(100, now=NOW, path=db, ttl_hours=24)
    assert report["dias"] is None
    assert report["regiones"]["BR"]["estado"] == "sostenible"
    assert "sostiene" in report["frase"]


def test_an_empty_pool_is_zero_days_and_says_so(tmp_path):
    report = pool.autonomia(100, now=NOW, path=tmp_path / "nada.db")
    assert report["dias"] == 0
    assert report["estado"] == "sin_pool"
    assert "vacio" in report["frase"]


def test_without_a_volume_it_does_not_estimate(tmp_path):
    db = _make_db(tmp_path / "g.db", 10)
    report = pool.autonomia(0, now=NOW, path=db)
    assert report["estado"] == "sin_datos"
    assert report["regiones"] == {}


def test_the_api_exposes_the_autonomy(tmp_path, monkeypatch):
    db = _make_db(tmp_path / "g.db", 140)
    monkeypatch.setenv("LIKES999_GUESTS_DB", str(db))
    report = boost.autonomia("123456789")
    assert report["volumen_diario"] > 0
    assert "frase" in report


def test_the_card_paints_the_days_and_marks_zero_in_red(tmp_path, monkeypatch):
    db = _make_db(tmp_path / "g.db", 140)
    monkeypatch.setenv("LIKES999_GUESTS_DB", str(db))
    from app.profile_page import _potenciar_card

    report = boost.autonomia("123456789")
    card = _potenciar_card(
        csrf="tok",
        can_send=True,
        reason="",
        remaining="",
        balance=50,
        days_line=report["frase"],
        days_bad=report["estado"] == "sin_pool",
    )
    assert report["frase"] in card
    assert "potpool" in card

    empty = boost.autonomia("123456789") if False else pool.autonomia(
        100, now=NOW, path=tmp_path / "nada.db"
    )
    bad_card = _potenciar_card(
        csrf="tok",
        can_send=True,
        reason="",
        remaining="",
        balance=50,
        days_line=empty["frase"],
        days_bad=True,
    )
    assert 'class="pdim potpool warn"' in bad_card
