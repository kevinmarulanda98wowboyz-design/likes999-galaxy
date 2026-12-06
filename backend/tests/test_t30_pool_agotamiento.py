"""T-30 — agotamiento del pool: cuentas frescas y pedidos que caben hoy."""

from __future__ import annotations

import base64
import datetime as dt

import pytest

from app import boost
from app.guests import crypto, pool, store

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
TARGET = "7340922937"


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _make_db(path, rows):
    """``rows``: (uid, region, state, cooldown_until, liked_target|None)."""
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    for uid, region, state, cooldown, liked in rows:
        store.insert_guest(
            conn,
            store.GuestRow(
                uid=uid,
                region=region,
                access_token_cifrado=access,
                refresh_token_cifrado=refresh,
                key_version=version,
                creado_en="2026-02-01T00:00:00+00:00",
                state=state,
                cooldown_until=cooldown,
                last_used_at="",
            ),
        )
        if liked:
            conn.execute(
                "INSERT INTO like_sent (guest_uid, target_uid, order_id, sent_at, state)"
                " VALUES (?,?,?,?,'enviado')",
                (uid, liked, "ord", "2026-02-01T00:00:00+00:00"),
            )
    conn.commit()
    conn.close()
    return path


def test_an_empty_pool_reports_zeros_and_says_so(tmp_path):
    report = pool.agotamiento(TARGET, n=3, now=NOW, path=tmp_path / "nada.db")
    assert report["regiones"] == {}
    assert report["pedidos_totales"] == 0
    assert "no tiene cuentas" in report["frase"]


def test_four_reclaimable_guests_allow_one_order_of_three(tmp_path):
    db = _make_db(
        tmp_path / "g.db",
        [(f"g{i}", "BR", "libre", "", None) for i in range(4)],
    )
    report = pool.agotamiento(TARGET, n=3, now=NOW, path=db)
    assert report["regiones"]["BR"]["vivos"] == 4
    assert report["regiones"]["BR"]["frescos"] == 4
    assert report["regiones"]["BR"]["reclamables"] == 4
    assert report["regiones"]["BR"]["pedidos"] == 1
    assert report["pedidos_totales"] == 1
    assert "1 pedido" in report["frase"]


def test_a_guest_without_region_is_not_counted(tmp_path):
    db = _make_db(
        tmp_path / "g.db",
        [("g1", "", "libre", "", None), ("g2", "BR", "libre", "", None)],
    )
    report = pool.agotamiento(TARGET, n=1, now=NOW, path=db)
    assert list(report["regiones"]) == ["BR"]
    assert report["regiones"]["BR"]["vivos"] == 1


def test_a_guest_that_already_liked_the_target_is_not_fresh(tmp_path):
    db = _make_db(
        tmp_path / "g.db",
        [
            ("g1", "BR", "libre", "", TARGET),
            ("g2", "BR", "libre", "", None),
        ],
    )
    report = pool.agotamiento(TARGET, n=1, now=NOW, path=db)
    assert report["regiones"]["BR"]["vivos"] == 2
    assert report["regiones"]["BR"]["frescos"] == 1
    assert report["regiones"]["BR"]["reclamables"] == 1


def test_a_guest_in_cooldown_is_alive_but_not_reclaimable(tmp_path):
    db = _make_db(
        tmp_path / "g.db",
        [("g1", "BR", "libre", "2026-03-01T18:00:00+00:00", None)],
    )
    report = pool.agotamiento(TARGET, n=1, now=NOW, path=db)
    assert report["regiones"]["BR"]["vivos"] == 1
    assert report["regiones"]["BR"]["reclamables"] == 0
    assert report["pedidos_totales"] == 0
    assert "no caben pedidos" in report["frase"]


def test_the_api_and_the_card_expose_the_same_measure(tmp_path, monkeypatch):
    db = _make_db(tmp_path / "g.db", [("g1", "BR", "libre", "", None)])
    monkeypatch.setenv("LIKES999_GUESTS_DB", str(db))
    report = boost.pool_agotamiento(TARGET)
    assert report["regiones"]["BR"]["reclamables"] == 1

    from app.profile_page import _potenciar_card

    card = _potenciar_card(
        csrf="tok",
        can_send=True,
        reason="",
        remaining="",
        balance=50,
        pool_line=report["frase"],
    )
    assert 'class="pdim potpool"' in card
    assert report["frase"] in card
    assert "potpool" not in _potenciar_card(
        csrf="tok", can_send=True, reason="", remaining="", balance=50
    )
