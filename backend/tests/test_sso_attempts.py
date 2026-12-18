"""Intentos SSO idempotentes: un código se reclama una sola vez."""

from __future__ import annotations

from app.wire import sso_attempts


def _use_tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(sso_attempts, "_db_path", lambda: tmp_path / "attempts.db")
    sso_attempts.init()


def test_claim_is_atomic_and_replay_returns_result(tmp_path, monkeypatch):
    _use_tmp_db(tmp_path, monkeypatch)
    code_hash = sso_attempts.digest("eat:abc")

    assert sso_attempts.claim(code_hash) == (True, None)
    claimed, row = sso_attempts.claim(code_hash)
    assert claimed is False
    assert row is not None and row["state"] == sso_attempts.STATE_EXCHANGING

    sso_attempts.update(
        code_hash,
        state=sso_attempts.STATE_LINKED,
        result={"ok": True, "uid": "123"},
        region_used="SAC",
    )
    replay = sso_attempts.wait(code_hash, timeout=0)
    assert replay is not None
    assert replay["state"] == sso_attempts.STATE_LINKED
    assert replay["result"] == {"ok": True, "uid": "123"}
    assert replay["region_used"] == "SAC"


def test_failed_attempt_keeps_diagnostics(tmp_path, monkeypatch):
    _use_tmp_db(tmp_path, monkeypatch)
    code_hash = sso_attempts.digest("code:xyz")
    sso_attempts.claim(code_hash)
    sso_attempts.update(
        code_hash,
        state=sso_attempts.STATE_FAILED,
        error_code="major_login_500",
        major_status=500,
        major_len=64,
        major_hex="00ff",
    )
    row = sso_attempts.get(code_hash)
    assert row is not None
    assert row["error_code"] == "major_login_500"
    assert row["major_status"] == 500
    assert row["major_len"] == 64
