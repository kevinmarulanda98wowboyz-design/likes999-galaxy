"""T-31 — el canario avisa cuando ya no tiene cuentas frescas para su UID."""

from __future__ import annotations

import base64
import datetime as dt
from pathlib import Path

import pytest

from app.guests import crypto, pool, store

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
CANARY = "123456789"  # UID ficticio: el real no se escribe en el repo
ROOT = Path(__file__).resolve().parent.parent.parent


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _make_db(path, liked_canary: bool):
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid="g1",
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
    if liked_canary:
        conn.execute(
            "INSERT INTO like_sent (guest_uid, target_uid, order_id, sent_at, state)"
            " VALUES ('g1', ?, 'ord', '2026-02-01T00:00:00+00:00', 'enviado')",
            (CANARY,),
        )
    conn.commit()
    conn.close()
    return path


def test_a_fresh_guest_makes_the_pair_ok(tmp_path):
    db = _make_db(tmp_path / "g.db", liked_canary=False)
    assert pool.canary_pair_ok(CANARY, now=NOW, path=db) is True


def test_a_guest_that_already_liked_the_canary_makes_it_false(tmp_path):
    db = _make_db(tmp_path / "g.db", liked_canary=True)
    assert pool.canary_pair_ok(CANARY, now=NOW, path=db) is False


def test_without_a_pool_the_answer_is_false_not_an_exception(tmp_path):
    assert pool.canary_pair_ok(CANARY, now=NOW, path=tmp_path / "nada.db") is False


def test_the_canary_uid_can_live_in_an_ignored_file():
    script = (ROOT / "tools" / "go_live.sh").read_text(encoding="utf-8")
    assert "--canary-uid-file" in script
    assert "LIKES999_CANARY_UID_FILE" in script
    # Solo digitos: un UID de texto se rechaza antes de tocar nada.
    assert "*[!0-9]*" in script
    # Y el fichero no se ejecuta: se lee con sed, sin `source`.
    assert "sed -n" in script


def test_go_live_warns_and_does_not_abort():
    script = (ROOT / "tools" / "go_live.sh").read_text(encoding="utf-8")
    assert "canary_pair_ok" in script
    assert "no tiene guests frescos" in script
    block = script.split("CANARY_FRESCO=", 1)[1].split("canary_job", 1)[0]
    assert "stop " not in block
