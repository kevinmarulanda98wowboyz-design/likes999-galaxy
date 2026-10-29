"""Mission 7 regression tests: database-level idempotency and atomic admission.

These tests use real threads and independent connections against the real test
database. Nothing here mocks the thing under test, and assertions check the
database contents, not only HTTP responses.

The guarantee under test: the partial unique index on ``idempotency_key`` is the
authority for idempotency, and ``begin_immediate`` makes the read-then-write
admission section atomic across connections.
"""

from __future__ import annotations

import concurrent.futures as cf
import sqlite3

import pytest
from sqlalchemy import func, inspect, select, text

from app import db as db_module
from app import providers as providers_module
from app.db import IDEMPOTENCY_INDEX_NAME, LikeRequest


def _fresh_session():
    return db_module.SessionLocal()


def _submit(session, **kwargs):
    from app.service import submit_request

    return submit_request(session, **kwargs)


# --------------------------------------------------------------------------- #
# Unique index: existence and shape
# --------------------------------------------------------------------------- #
def test_idempotency_unique_index_exists(temp_db):
    """The constraint is the actual fix; assert it is present and partial."""
    indexes = {i["name"]: i for i in inspect(db_module._engine).get_indexes("like_requests")}
    assert IDEMPOTENCY_INDEX_NAME in indexes
    assert indexes[IDEMPOTENCY_INDEX_NAME]["unique"] == 1

    with db_module._engine.connect() as conn:
        ddl = conn.execute(
            text("SELECT sql FROM sqlite_master WHERE type='index' AND name=:n"),
            {"n": IDEMPOTENCY_INDEX_NAME},
        ).scalar()
    # The partial predicate must exclude the "no key supplied" sentinel.
    assert "WHERE" in ddl.upper()
    assert "''" in ddl


def test_empty_idempotency_keys_do_not_collide(temp_db, session, set_setting):
    """Many keyless requests are legitimate and must all be admitted."""
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    for i in range(3):
        r = _submit(session, uid=f"30000000{i}", region="BR", amount=1, client_ip=f"10.1.0.{i}")
        assert r.accepted, r.rejection_message
    rows = session.execute(
        select(func.count()).select_from(LikeRequest).where(LikeRequest.idempotency_key == "")
    ).scalar()
    assert rows == 3


# --------------------------------------------------------------------------- #
# 1. Several simultaneous requests with the SAME key
# --------------------------------------------------------------------------- #
def test_concurrent_same_key_creates_one_row(temp_db, set_setting):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    key = "m7-same-key"

    def attempt(_):
        s = _fresh_session()
        try:
            return _submit(
                s, uid="400000001", region="BR", amount=1,
                client_ip="10.2.0.1", idempotency_key=key,
            ).rejection_code
        finally:
            s.close()

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(attempt, range(8)))

    s = _fresh_session()
    try:
        rows = s.execute(
            select(func.count()).select_from(LikeRequest).where(
                LikeRequest.idempotency_key == key
            )
        ).scalar()
    finally:
        s.close()

    assert rows == 1, f"se esperaba 1 fila, hubo {rows}"
    assert codes.count("") == 1
    assert codes.count("idempotencia_duplicada") == 7


# --------------------------------------------------------------------------- #
# 2. Simultaneous requests with DIFFERENT keys
# --------------------------------------------------------------------------- #
def test_concurrent_different_keys_all_land(temp_db, set_setting):
    set_setting("dry_run", True)
    set_setting("dedup_cooldown_seconds", 0)
    set_setting("max_requests_global_per_hour", 1000)
    set_setting("max_requests_per_uid_per_day", 1000)
    set_setting("max_requests_per_ip_per_hour", 1000)
    providers_module.reset_registry_for_tests()

    def attempt(i):
        s = _fresh_session()
        try:
            return _submit(
                s, uid=f"5000000{i:02d}", region="BR", amount=1,
                client_ip=f"10.3.0.{i}", idempotency_key=f"m7-diff-{i}",
            ).rejection_code
        finally:
            s.close()

    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(attempt, range(6)))

    assert codes.count("") == 6, codes
    s = _fresh_session()
    try:
        rows = s.execute(
            select(func.count()).select_from(LikeRequest).where(
                LikeRequest.idempotency_key.like("m7-diff-%")
            )
        ).scalar()
    finally:
        s.close()
    assert rows == 6


# --------------------------------------------------------------------------- #
# 4. A direct insert that violates the constraint is rejected
# --------------------------------------------------------------------------- #
def test_direct_duplicate_insert_is_rejected(temp_db, session, set_setting):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    r = _submit(
        session, uid="600000001", region="BR", amount=1,
        client_ip="10.4.0.1", idempotency_key="m7-direct",
    )
    assert r.accepted

    with pytest.raises(Exception) as exc:
        with db_module._engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO like_requests (uid, region, status, provider, "
                    "provider_version, source, requested_amount, provider_outcome, "
                    "verification_outcome, provider_request_id, reported_likes, "
                    "evidence_kind, provenance, "
                    "error_code, error_message, response_excerpt, "
                    "client_ip, idempotency_key, actor, created_at, updated_at) "
                    "VALUES ('600000001','BR','solicitado','simulated','1','api_client',1,"
                    "'','','',NULL,'none','','','','','','m7-direct','',datetime('now'),datetime('now'))"
                )
            )
    assert "UNIQUE" in str(exc.value).upper()


# --------------------------------------------------------------------------- #
# 5. Two requests racing for the same cooldown
# --------------------------------------------------------------------------- #
def test_concurrent_same_uid_respects_cooldown(temp_db, set_setting):
    set_setting("dry_run", True)
    set_setting("dedup_cooldown_seconds", 3600)
    providers_module.reset_registry_for_tests()

    def attempt(_):
        s = _fresh_session()
        try:
            return _submit(
                s, uid="700000777", region="BR", amount=1, client_ip="10.5.0.9"
            ).rejection_code
        finally:
            s.close()

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(attempt, range(8)))

    assert codes.count("") == 1, codes
    assert all(c in ("", "duplicado_en_espera") for c in codes)


# --------------------------------------------------------------------------- #
# 6. Time limits just before, during and after a window
# --------------------------------------------------------------------------- #
def test_per_uid_daily_limit_boundary(temp_db, set_setting):
    set_setting("dry_run", True)
    set_setting("dedup_cooldown_seconds", 0)
    set_setting("max_requests_per_uid_per_day", 2)
    providers_module.reset_registry_for_tests()

    outcomes = []
    for i in range(3):
        s = _fresh_session()
        try:
            outcomes.append(
                _submit(s, uid="800000001", region="BR", amount=1,
                        client_ip=f"10.6.0.{i}").rejection_code
            )
        finally:
            s.close()

    # Exactly the limit is admitted; the request that crosses it is rejected.
    assert outcomes[:2] == ["", ""], outcomes
    assert outcomes[2] == "limite_uid", outcomes


def test_global_hourly_limit_boundary(temp_db, set_setting):
    set_setting("dry_run", True)
    set_setting("dedup_cooldown_seconds", 0)
    set_setting("max_requests_global_per_hour", 2)
    set_setting("max_requests_per_uid_per_day", 100)
    providers_module.reset_registry_for_tests()

    codes = []
    for i in range(3):
        s = _fresh_session()
        try:
            codes.append(
                _submit(s, uid=f"9000000{i:02d}", region="BR", amount=1,
                        client_ip=f"10.7.0.{i}").rejection_code
            )
        finally:
            s.close()
    assert codes[:2] == ["", ""], codes
    assert codes[2] == "limite_global", codes


# --------------------------------------------------------------------------- #
# 7. Recovery after a failed transaction
# --------------------------------------------------------------------------- #
def test_failed_transaction_does_not_block_later_admission(temp_db, session, set_setting):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    # Force a constraint violation inside the admission transaction.
    _submit(session, uid="110000001", region="BR", amount=1,
            client_ip="10.8.0.1", idempotency_key="m7-fail")
    # A duplicate is refused, but the session must remain usable afterwards.
    dup = _submit(session, uid="110000001", region="BR", amount=1,
                  client_ip="10.8.0.1", idempotency_key="m7-fail")
    assert dup.rejection_code == "idempotencia_duplicada"
    # The session still works for a fresh request.
    ok = _submit(session, uid="110000002", region="BR", amount=1, client_ip="10.8.0.2")
    assert ok.accepted, ok.rejection_message


# --------------------------------------------------------------------------- #
# 8. Reopening the database keeps the constraint
# --------------------------------------------------------------------------- #
def test_constraint_survives_database_reopen(temp_db, set_setting):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    s = _fresh_session()
    try:
        _submit(s, uid="120000001", region="BR", amount=1,
                client_ip="10.9.0.1", idempotency_key="m7-reopen")
    finally:
        s.close()

    # Rebind to the same file: the index must still be there and enforced.
    db_module.reset_engine(f"sqlite:///{temp_db}")
    indexes = {i["name"] for i in inspect(db_module._engine).get_indexes("like_requests")}
    assert IDEMPOTENCY_INDEX_NAME in indexes
    with pytest.raises(Exception) as exc:
        with db_module._engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO like_requests (uid, region, status, provider, "
                    "provider_version, source, requested_amount, provider_outcome, "
                    "verification_outcome, provider_request_id, reported_likes, "
                    "evidence_kind, provenance, "
                    "error_code, error_message, response_excerpt, "
                    "client_ip, idempotency_key, actor, created_at, updated_at) "
                    "VALUES ('1','BR','solicitado','simulated','1','api_client',1,"
                    "'','','',NULL,'none','','','','','','m7-reopen','',datetime('now'),datetime('now'))"
                )
            )
    assert "UNIQUE" in str(exc.value).upper()


# --------------------------------------------------------------------------- #
# 9-12. Migration behaviour
# --------------------------------------------------------------------------- #
_LEGACY_TABLE = """
CREATE TABLE like_requests (
  id INTEGER PRIMARY KEY, uid VARCHAR(32) NOT NULL, region VARCHAR(8) NOT NULL,
  status VARCHAR(24) NOT NULL, provider VARCHAR(64) NOT NULL,
  provider_version VARCHAR(32) NOT NULL, source VARCHAR(24) NOT NULL,
  requested_amount INTEGER NOT NULL, likes_before INTEGER, likes_after INTEGER,
  likes_added INTEGER, provider_outcome VARCHAR(24) NOT NULL,
  verification_outcome VARCHAR(24) NOT NULL, http_status INTEGER, latency_ms INTEGER,
  error_code VARCHAR(64) NOT NULL, error_message TEXT NOT NULL,
  response_excerpt TEXT NOT NULL, client_ip VARCHAR(64) NOT NULL,
  idempotency_key VARCHAR(64) NOT NULL, created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL)
"""

_LEGACY_INSERT = (
    "INSERT INTO like_requests (uid, region, status, provider, provider_version, "
    "source, requested_amount, provider_outcome, verification_outcome, error_code, "
    "error_message, response_excerpt, client_ip, idempotency_key, created_at, "
    "updated_at) VALUES (:uid,'BR','solicitado','simulated','1','api_client',1,"
    "'','','','','','',:key,'2026-01-01','2026-01-01')"
)


def _make_legacy_db(path: str, keys: list[str]) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript(_LEGACY_TABLE)
        for i, key in enumerate(keys):
            con.execute(_LEGACY_INSERT, {"uid": str(i), "key": key})
        con.commit()
    finally:
        con.close()


def test_migration_on_empty_database(tmp_path):
    db_module.reset_engine(f"sqlite:///{tmp_path/'empty.db'}")
    db_module.init_db()
    indexes = {i["name"] for i in inspect(db_module._engine).get_indexes("like_requests")}
    assert IDEMPOTENCY_INDEX_NAME in indexes


def test_migration_on_valid_history_preserves_rows(tmp_path):
    path = tmp_path / "valid.db"
    _make_legacy_db(str(path), ["A", "B", ""])  # no duplicates
    db_module.reset_engine(f"sqlite:///{path}")
    db_module.init_db()

    indexes = {i["name"] for i in inspect(db_module._engine).get_indexes("like_requests")}
    assert IDEMPOTENCY_INDEX_NAME in indexes
    columns = {c["name"] for c in inspect(db_module._engine).get_columns("like_requests")}
    assert "actor" in columns  # the older column migration also ran
    # Columns added by the HyperLikes-contract mission migrate too.
    assert "provider_request_id" in columns
    assert "reported_likes" in columns
    with db_module._engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM like_requests")).scalar() == 3


def test_migration_on_conflicting_history_stops_without_deleting(tmp_path):
    path = tmp_path / "dup.db"
    _make_legacy_db(str(path), ["DUP", "DUP"])  # a genuine conflict
    db_module.reset_engine(f"sqlite:///{path}")

    with pytest.raises(RuntimeError) as exc:
        db_module.init_db()
    assert "duplicada" in str(exc.value)

    # No data was destroyed and the index was not created.
    with db_module._engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM like_requests")).scalar() == 2
    indexes = {i["name"] for i in inspect(db_module._engine).get_indexes("like_requests")}
    assert IDEMPOTENCY_INDEX_NAME not in indexes


def test_migration_is_idempotent_on_rerun(tmp_path):
    path = tmp_path / "rerun.db"
    db_module.reset_engine(f"sqlite:///{path}")
    db_module.init_db()
    db_module.init_db()  # must not raise
    db_module.init_db()
    indexes = {i["name"] for i in inspect(db_module._engine).get_indexes("like_requests")}
    assert IDEMPOTENCY_INDEX_NAME in indexes


# --------------------------------------------------------------------------- #
# The process lock is not the guarantee: prove the DB rejects without it
# --------------------------------------------------------------------------- #
def test_db_rejects_duplicate_even_when_lock_is_bypassed(temp_db, set_setting):
    """Simulate a second worker by writing directly, bypassing the lock."""
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    s = _fresh_session()
    try:
        _submit(s, uid="130000001", region="BR", amount=1,
                client_ip="10.10.0.1", idempotency_key="m7-bypass")
    finally:
        s.close()

    # A raw second connection stands in for another process.
    con = sqlite3.connect(str(temp_db))
    try:
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(_LEGACY_INSERT, {"uid": "9", "key": "m7-bypass"})
            con.commit()
    finally:
        con.close()


# --------------------------------------------------------------------------- #
# The strongest evidence: the guarantee holds ACROSS PROCESSES.
#
# A ``threading.Lock`` cannot do this; it is per process. The Mission 6 fix
# relied on that lock, so it silently failed the moment a second worker (for
# example ``uvicorn --workers 2``) existed. This test runs several real OS
# processes against one database file and checks that exactly one row lands.
# --------------------------------------------------------------------------- #
def _multiproc_worker(db_url: str, key: str, queue) -> None:
    """Run one admission in a separate OS process.

    The URL is applied with ``reset_engine`` rather than through the
    environment: under ``spawn`` the child re-imports this module, which
    imports ``app.config`` and freezes settings before this function runs, so
    setting an env var here would be too late.
    """
    from app import db as dbm
    from app import providers as pm
    from app.service import submit_request

    dbm.reset_engine(db_url)
    pm.reset_registry_for_tests()
    s = dbm.SessionLocal()
    try:
        result = submit_request(
            s, uid="140000001", region="BR", amount=1,
            client_ip="10.11.0.1", idempotency_key=key,
        )
        queue.put(("code", result.rejection_code))
    except Exception as exc:  # pragma: no cover - failure path
        queue.put(("exc", f"{type(exc).__name__}: {exc}"))
    finally:
        s.close()


def test_concurrent_admission_across_processes_creates_one_row(tmp_path):
    import multiprocessing as mp

    ctx = mp.get_context("spawn")
    db_path = tmp_path / "multiproc.db"
    db_url = f"sqlite:///{db_path}"

    from app.config import settings

    previous_url = settings.database_url
    db_module.reset_engine(db_url)
    try:
        db_module.init_db()
        key = "m7-cross-process"
        queue = ctx.Queue()
        procs = [
            ctx.Process(target=_multiproc_worker, args=(db_url, key, queue))
            for _ in range(4)
        ]
        for p in procs:
            p.start()
        for p in procs:
            p.join(60)
        outcomes = [queue.get(timeout=10) for _ in procs]
    finally:
        db_module.reset_engine(previous_url)

    codes = [v for kind, v in outcomes if kind == "code"]
    errors = [v for kind, v in outcomes if kind == "exc"]
    assert not errors, errors

    con = sqlite3.connect(str(db_path))
    try:
        rows = con.execute(
            "SELECT COUNT(*) FROM like_requests WHERE idempotency_key=?", (key,)
        ).fetchone()[0]
    finally:
        con.close()

    assert rows == 1, f"se esperaba 1 fila entre procesos, hubo {rows}"
    assert codes.count("") == 1, codes
    assert codes.count("idempotencia_duplicada") == 3, codes

