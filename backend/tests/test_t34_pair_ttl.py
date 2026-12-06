"""T-34 — TTL del par guest→target, apagado por defecto."""

from __future__ import annotations

import base64
import datetime as dt

import pytest

from app.guests import crypto, pool, store

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
GUEST = "guest-0001"
TARGET = "7340922937"


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _db(tmp_path, *, sent_hours_ago: float | None, state: str = "enviado"):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid=GUEST,
            region="BR",
            access_token_cifrado=access,
            refresh_token_cifrado=refresh,
            key_version=version,
            creado_en="2026-02-01T00:00:00+00:00",
            state="libre",
            cooldown_until="",
            last_used_at="",
        ),
    )
    if sent_hours_ago is not None:
        sent_at = (NOW - dt.timedelta(hours=sent_hours_ago)).isoformat()
        conn.execute(
            "INSERT INTO like_sent (guest_uid, target_uid, order_id, sent_at, state)"
            " VALUES (?,?,?,?,?)",
            (GUEST, TARGET, "ord-1", sent_at, state),
        )
    conn.commit()
    return path, conn


def test_the_default_is_zero_and_means_permanent(monkeypatch):
    monkeypatch.delenv("LIKES999_LIKE_PAIR_TTL_HOURS", raising=False)
    assert pool.pair_ttl_hours() == 0
    monkeypatch.setenv("LIKES999_LIKE_PAIR_TTL_HOURS", "basura")
    assert pool.pair_ttl_hours() == 0
    monkeypatch.setenv("LIKES999_LIKE_PAIR_TTL_HOURS", "24")
    assert pool.pair_ttl_hours() == 24


def test_with_ttl_zero_a_25h_old_pair_still_blocks_the_claim(tmp_path):
    _, conn = _db(tmp_path, sent_hours_ago=25)
    assert store.claim(conn, TARGET, region="BR", now=NOW, ttl_hours=0) is None
    conn.close()


def test_with_ttl_24_a_25h_old_pair_is_claimable_again(tmp_path):
    _, conn = _db(tmp_path, sent_hours_ago=25)
    assert store.claim(conn, TARGET, region="BR", now=NOW, ttl_hours=24) == GUEST
    conn.close()


def test_with_ttl_24_a_23h_old_pair_is_not_claimable(tmp_path):
    _, conn = _db(tmp_path, sent_hours_ago=23)
    assert store.claim(conn, TARGET, region="BR", now=NOW, ttl_hours=24) is None
    conn.close()


def test_reserve_like_reuses_an_expired_pair(tmp_path):
    _, conn = _db(tmp_path, sent_hours_ago=25)
    assert (
        store.reserve_like(conn, GUEST, TARGET, "ord-2", now=NOW, ttl_hours=24) is True
    )
    row = conn.execute(
        "SELECT state, order_id, sent_at FROM like_sent WHERE guest_uid=? AND target_uid=?",
        (GUEST, TARGET),
    ).fetchone()
    assert row["state"] == "reservado"
    assert row["order_id"] == "ord-2"
    assert row["sent_at"] == NOW.isoformat()
    conn.close()


def test_reserve_like_still_refuses_without_ttl(tmp_path):
    _, conn = _db(tmp_path, sent_hours_ago=25)
    assert (
        store.reserve_like(conn, GUEST, TARGET, "ord-2", now=NOW, ttl_hours=0) is False
    )
    conn.close()


def test_a_pending_reservation_never_expires(tmp_path):
    _, conn = _db(tmp_path, sent_hours_ago=25, state="reservado")
    assert store.claim(conn, TARGET, region="BR", now=NOW, ttl_hours=24) is None
    assert (
        store.reserve_like(conn, GUEST, TARGET, "ord-3", now=NOW, ttl_hours=24) is False
    )
    conn.close()


def test_agotamiento_counts_with_the_same_window(tmp_path):
    path, conn = _db(tmp_path, sent_hours_ago=25)
    conn.close()
    without = pool.agotamiento(TARGET, n=1, now=NOW, path=path, ttl_hours=0)
    with_ttl = pool.agotamiento(TARGET, n=1, now=NOW, path=path, ttl_hours=24)
    assert without["regiones"]["BR"]["frescos"] == 0
    assert without["regiones"]["BR"]["reclamables"] == 0
    assert with_ttl["regiones"]["BR"]["frescos"] == 1
    assert with_ttl["regiones"]["BR"]["reclamables"] == 1
