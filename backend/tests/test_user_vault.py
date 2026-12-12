"""Credenciales por usuario: cifrado, rotación y fallo cerrado."""

from __future__ import annotations

from cryptography.fernet import Fernet

from app.wire.user_vault import STATUS_ACTIVE, STATUS_RELINK, UserCreds


def _creds(tmp_path, key: str | None = None) -> UserCreds:
    return UserCreds(tmp_path / "creds.db", key=key or Fernet.generate_key().decode())


def test_put_get_encrypts_and_rotates(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "likesffx", "refresh-1")

    assert db.get(7, "likesffx") == "refresh-1"
    assert db.status(7, "likesffx") == STATUS_ACTIVE
    raw = (tmp_path / "creds.db").read_bytes()
    assert b"refresh-1" not in raw

    db.rotate(7, "likesffx", "refresh-2")
    assert db.get(7, "likesffx") == "refresh-2"
    assert b"refresh-2" not in (tmp_path / "creds.db").read_bytes()


def test_mark_relink_hides_the_token(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "likesffx", "refresh-1")
    db.mark(7, "likesffx", STATUS_RELINK)

    assert db.get(7, "likesffx") is None
    assert db.status(7, "likesffx") == STATUS_RELINK
    assert db.has(7, "likesffx") is False


def test_two_auth_failures_require_relink(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "likesffx", "refresh-1")

    assert db.fail(7, "likesffx", "supabase:auth_401") == STATUS_ACTIVE
    assert db.fail(7, "likesffx", "supabase:auth_401") == STATUS_RELINK
    assert db.get(7, "likesffx") is None


def test_wrong_key_is_closed_not_plaintext(tmp_path):
    first = Fernet.generate_key().decode()
    db = UserCreds(tmp_path / "creds.db", key=first)
    db.put(7, "likesffx", "refresh-1")

    other = UserCreds(tmp_path / "creds.db", key=Fernet.generate_key().decode())
    assert other.get(7, "likesffx") is None
    assert other.status(7, "likesffx") == STATUS_RELINK


def test_delete_removes_the_row(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "likesffx", "refresh-1")
    db.delete(7, "likesffx")

    assert db.get(7, "likesffx") is None
    assert db.status(7, "likesffx") == "sin_cuenta"
