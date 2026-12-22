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


def test_six_auth_failures_require_relink(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "likesffx", "refresh-1")

    for _ in range(5):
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


def test_alias_allows_multiple_accounts_for_one_user(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "garena", "session-a", alias="8587184740")
    db.put(7, "garena", "session-b", alias="19391347635")

    assert db.get(7, "garena", alias="8587184740") == "session-a"
    assert db.get(7, "garena", alias="19391347635") == "session-b"
    assert [alias for alias, _ in db.list_user(7, "garena")] == [
        "19391347635",
        "8587184740",
    ]
    assert db.get(7, "garena") is None


def test_old_schema_migrates_to_alias(tmp_path):
    import sqlite3

    from cryptography.fernet import Fernet

    path = tmp_path / "creds.db"
    key = Fernet.generate_key().decode()
    fernet = Fernet(key.encode())
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE wire_user_creds ("
            "user_id TEXT NOT NULL, provider TEXT NOT NULL,"
            "refresh_enc BLOB NOT NULL, status TEXT NOT NULL DEFAULT 'activo',"
            "created_at INTEGER NOT NULL, last_used INTEGER,"
            "failures INTEGER NOT NULL DEFAULT 0,"
            "last_error TEXT NOT NULL DEFAULT '',"
            "PRIMARY KEY(user_id,provider))"
        )
        db.execute(
            "INSERT INTO wire_user_creds(user_id,provider,refresh_enc,created_at)"
            " VALUES(?,?,?,?)",
            ("7", "likesffx", fernet.encrypt(b"old-refresh"), 1),
        )
    db = UserCreds(path, key=key)
    assert db.get(7, "likesffx") == "old-refresh"
    assert db.get(7, "likesffx", alias="") == "old-refresh"


def test_account_metadata_roundtrip(tmp_path):
    db = _creds(tmp_path)
    db.put(
        7,
        "garena",
        "session",
        alias="cuenta-1",
        uid="8587184740",
        nivel=57,
        region="US",
    )
    account = db.list_user_accounts(7, "garena")[0]
    assert account["alias"] == "cuenta-1"
    assert account["uid"] == "8587184740"
    assert account["nivel"] == 57
    assert account["region"] == "US"


def test_status_list_keeps_relink_accounts_visible(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "garena", "session-a", alias="a", uid="111", nivel=20, region="US")
    db.put(7, "garena", "session-b", alias="b", uid="222", nivel=20, region="US")
    db.mark(7, "garena", STATUS_RELINK, alias="b")

    rows = db.list_user_accounts_with_status(7, "garena")
    assert [(row["alias"], row["status"]) for row in rows] == [
        ("a", STATUS_ACTIVE),
        ("b", STATUS_RELINK),
    ]
    assert db.status_counts("garena") == {
        STATUS_ACTIVE: 1,
        STATUS_RELINK: 1,
        "total": 2,
    }


def test_list_relink_returns_only_broken_accounts(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "garena", "session-a", alias="a", uid="111", nivel=20, region="US")
    db.put(7, "garena", "session-b", alias="b", uid="222", nivel=20, region="US")
    db.mark(7, "garena", STATUS_RELINK, alias="b")

    rows = db.list_relink("garena")
    assert [(row["alias"], row["status"]) for row in rows] == [("b", STATUS_RELINK)]


def test_find_account_by_uid_across_users(tmp_path):
    db = _creds(tmp_path)
    db.put(7, "garena", "session-a", alias="a", uid="111", nivel=20, region="US")
    db.put(8, "garena", "session-b", alias="b", uid="222", nivel=20, region="BR")
    found = db.find_account_by_uid("garena", "222")
    assert found == {
        "user_id": "8",
        "alias": "b",
        "uid": "222",
        "nivel": 20,
        "region": "BR",
    }
    assert db.find_account_by_uid("garena", "999") is None


def test_find_region_by_open_id(tmp_path):
    import json

    db = _creds(tmp_path)
    db.put(
        7,
        "garena",
        json.dumps({"open_id": "oid-sac", "region": "SAC"}),
        alias="a",
        uid="111",
        region="SAC",
    )
    assert db.find_region_by_open_id("garena", "oid-sac") == "SAC"
    assert db.find_region_by_open_id("garena", "otro") == ""
