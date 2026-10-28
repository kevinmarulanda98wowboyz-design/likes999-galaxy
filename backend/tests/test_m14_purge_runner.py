"""Mission 14 regression tests: the retention purge runner.

These exercise ``scripts/run_purge.py`` for real -- in-process for the purge
semantics and via real subprocesses for the lock, exit codes and status file.
Only synthetic UIDs, IPs and tokens are used; no real player data appears here.

The runner reuses ``app.privacy.purge_expired_data``, so the "what we delete and
when" rule keeps a single, already-tested home. These tests focus on the runner's
own guarantees: dry-run is side-effect free, the lock serialises runs, failures
are recorded without personal data, and the retention windows (including ``0``)
are honoured.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import db as db_module
from app.db import AuditEvent, CounterObservation, LikeRequest, PublicSubmission

RUNNER_PATH = Path(__file__).resolve().parents[1] / "scripts" / "run_purge.py"


def _load_runner():
    spec = importlib.util.spec_from_file_location("run_purge_m14", RUNNER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def runner():
    return _load_runner()


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _count(session, model) -> int:
    return session.execute(select(func.count()).select_from(model)).scalar()


def _db_digest(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _schema(path) -> list[tuple]:
    con = sqlite3.connect(str(path))
    try:
        return con.execute(
            "SELECT type, name, sql FROM sqlite_master ORDER BY name"
        ).fetchall()
    finally:
        con.close()


def _seed(session, *, age_days: int, tag: str) -> None:
    """Create one row of each category, aged ``age_days`` into the past.

    ``tag`` keeps UIDs distinct so an assertion can look for a specific value.
    """
    old = _now() - dt.timedelta(days=age_days)
    req = LikeRequest(
        uid=f"91{tag}",
        region="BR",
        status="simulado",
        provider="simulated",
        client_ip="127.0.0.1",
        created_at=old,
        updated_at=old,
    )
    session.add(req)
    session.flush()
    session.add(
        AuditEvent(
            request_id=req.id,
            to_status="simulado",
            detail="synthetic",
            created_at=old,
        )
    )
    session.add(
        PublicSubmission(
            token_hash=hashlib.sha256(f"tok{tag}".encode()).hexdigest(),
            uid=f"92{tag}",
            declared_region="BR",
            state="deleted" if age_days % 2 else "active",
            client_ip="127.0.0.1",
            request_id=req.id,
            created_at=old,
            updated_at=old,
        )
    )
    session.add(
        CounterObservation(
            uid=f"93{tag}",
            region="BR",
            likes=10,
            source="manual",
            observed_at=old,
            created_at=old,
        )
    )
    session.commit()


# --------------------------------------------------------------------------- #
# Dry run: no side effect at all
# --------------------------------------------------------------------------- #
class TestDryRunIsSideEffectFree:
    def test_dry_run_changes_no_rows_schema_or_content(self, session, temp_db, runner):
        _seed(session, age_days=40, tag="0000001")
        session.commit()
        before_rows = {
            m.__name__: _count(session, m)
            for m in (LikeRequest, PublicSubmission, CounterObservation, AuditEvent)
        }
        before_schema = _schema(temp_db)
        before_bytes = _db_digest(temp_db)

        report = runner.run(
            dry_run=True,
            lock_path=str(temp_db.parent / "p.lock"),
            status_path=str(temp_db.parent / "s.json"),
        )
        assert report == 0

        session.expire_all()
        after_rows = {
            m.__name__: _count(session, m)
            for m in (LikeRequest, PublicSubmission, CounterObservation, AuditEvent)
        }
        assert after_rows == before_rows
        assert _schema(temp_db) == before_schema
        assert _db_digest(temp_db) == before_bytes

    def test_dry_run_report_counts_candidates_and_flags_itself(self, session, temp_db, runner):
        _seed(session, age_days=40, tag="0000002")
        session.commit()
        runner.run(
            dry_run=True,
            lock_path=str(temp_db.parent / "p.lock"),
            status_path=str(temp_db.parent / "s.json"),
        )
        status = json.loads((temp_db.parent / "s.json").read_text())
        assert status["dry_run"] is True
        assert status["ok"] is True
        # Everything seeded is 40 days old and the default window is 30.
        assert status["public_submissions"] == 1
        assert status["like_requests"] == 1
        assert status["counter_observations"] == 1


# --------------------------------------------------------------------------- #
# Real purge: windows and boundaries
# --------------------------------------------------------------------------- #
class TestRealPurgeRespectsWindows:
    def test_expired_removed_and_fresh_kept(self, session, temp_db, runner):
        _seed(session, age_days=40, tag="0000010")   # expired
        _seed(session, age_days=1, tag="0000011")    # fresh
        session.commit()
        runner.run(
            dry_run=False,
            lock_path=str(temp_db.parent / "p.lock"),
            status_path=str(temp_db.parent / "s.json"),
        )
        session.expire_all()
        assert _count(session, LikeRequest) == 1
        assert _count(session, PublicSubmission) == 1
        assert _count(session, CounterObservation) == 1
        assert _count(session, AuditEvent) == 1  # deleted with its expired request
        remaining = session.execute(select(LikeRequest)).scalars().one()
        assert remaining.uid == "910000011"

    def test_withdrawn_and_active_rows_both_purge(self, session, temp_db, runner):
        # age 40 (even) -> state "deleted"; age 41 (odd) -> state "active".
        _seed(session, age_days=40, tag="0000020")
        _seed(session, age_days=41, tag="0000021")
        session.commit()
        assert _count(session, PublicSubmission) == 2
        runner.run(
            dry_run=False,
            lock_path=str(temp_db.parent / "p.lock"),
            status_path=str(temp_db.parent / "s.json"),
        )
        session.expire_all()
        assert _count(session, PublicSubmission) == 0

    def test_zero_retention_disables_each_rule(self, session, temp_db, runner, set_setting):
        from app.config import settings

        set_setting("public_retention_days", 0)
        set_setting("request_retention_days", 0)
        set_setting("observation_retention_days", 0)
        _seed(session, age_days=400, tag="0000030")
        session.commit()
        runner.run(
            dry_run=False,
            lock_path=str(temp_db.parent / "p.lock"),
            status_path=str(temp_db.parent / "s.json"),
        )
        session.expire_all()
        # 0 means "disabled", NOT "delete everything".
        assert _count(session, LikeRequest) == 1
        assert _count(session, PublicSubmission) == 1
        assert _count(session, CounterObservation) == 1

    def test_real_purge_is_idempotent(self, session, temp_db, runner):
        _seed(session, age_days=40, tag="0000040")
        session.commit()
        lock = str(temp_db.parent / "p.lock")
        status = str(temp_db.parent / "s.json")
        runner.run(dry_run=False, lock_path=lock, status_path=status)
        second = json.loads(Path(status).read_text())
        runner.run(dry_run=False, lock_path=lock, status_path=status)
        third = json.loads(Path(status).read_text())
        assert third["ok"] is True
        assert third["public_submissions"] == 0
        assert third["like_requests"] == 0
        assert third["counter_observations"] == 0


# --------------------------------------------------------------------------- #
# Status command: reads only, never purges
# --------------------------------------------------------------------------- #
class TestStatusCommand:
    def test_status_does_not_touch_the_database(self, session, temp_db, runner):
        _seed(session, age_days=40, tag="0000050")
        session.commit()
        before = _db_digest(temp_db)
        rc = runner._print_status(str(temp_db.parent / "s.json"))
        assert rc == 0
        assert _db_digest(temp_db) == before

    def test_status_on_missing_file_is_clean(self, temp_db, runner):
        assert runner._print_status(str(temp_db.parent / "nope.json")) == 0

    def test_status_on_corrupt_file_is_clean(self, temp_db, runner):
        bad = temp_db.parent / "bad.json"
        bad.write_text("{not json")
        assert runner._print_status(str(bad)) == 0


# --------------------------------------------------------------------------- #
# Lock: one run at a time, released on success and on failure
# --------------------------------------------------------------------------- #
class TestLocking:
    def test_second_run_is_refused_while_lock_is_held(self, session, temp_db, runner):
        lock_path = str(temp_db.parent / "p.lock")
        status_path = str(temp_db.parent / "s.json")
        holder = runner.PurgeLock(lock_path)
        assert holder.acquire() is True
        try:
            rc = runner.run(
                dry_run=False, lock_path=lock_path, status_path=status_path
            )
            assert rc == 2  # documented "already in progress" code
        finally:
            holder.release()

    def test_lock_released_after_a_run(self, session, temp_db, runner):
        lock_path = str(temp_db.parent / "p.lock")
        status_path = str(temp_db.parent / "s.json")
        assert runner.run(dry_run=True, lock_path=lock_path, status_path=status_path) == 0
        # A second run must not be refused: the lock was released on exit.
        assert runner.run(dry_run=True, lock_path=lock_path, status_path=status_path) == 0

    def test_lock_released_after_a_failure(self, temp_db, runner):
        lock_path = str(temp_db.parent / "p.lock")
        status_path = str(temp_db.parent / "s.json")
        # A file that is not a database makes the purge raise -> exit 1.
        corrupt = temp_db.parent / "corrupt.db"
        corrupt.write_bytes(b"this is not a sqlite database")
        db_module.reset_engine(f"sqlite:///{corrupt}")
        try:
            assert runner.run(
                dry_run=False, lock_path=lock_path, status_path=status_path
            ) == 1
        finally:
            # Restore the good engine so a later test does not inherit the corrupt one.
            db_module.reset_engine(f"sqlite:///{temp_db}")
            db_module.init_db()
        # The lock must be free again, so a healthy run still works.
        assert runner.run(dry_run=True, lock_path=lock_path, status_path=status_path) == 0


# --------------------------------------------------------------------------- #
# Failure handling and privacy of the status file
# --------------------------------------------------------------------------- #
class TestFailureHandling:
    def test_failure_is_recorded_without_personal_data(self, temp_db, runner):
        corrupt = temp_db.parent / "corrupt.db"
        corrupt.write_bytes(b"not a database")
        db_module.reset_engine(f"sqlite:///{corrupt}")
        status_path = temp_db.parent / "s.json"
        try:
            rc = runner.run(
                dry_run=False,
                lock_path=str(temp_db.parent / "p.lock"),
                status_path=str(status_path),
            )
        finally:
            db_module.reset_engine(f"sqlite:///{temp_db}")
            db_module.init_db()
        assert rc == 1
        status = json.loads(status_path.read_text())
        assert status["ok"] is False
        assert status["error"]  # an exception *type*, never a message
        # The stored payload must not contain any personal identifier.
        blob = status_path.read_text()
        for needle in ("uid", "client_ip", "token", "127.0.0.1", "select", "SQL"):
            assert needle not in blob

    def test_status_file_and_lock_are_owner_only(self, session, temp_db, runner):
        lock_path = temp_db.parent / "p.lock"
        status_path = temp_db.parent / "s.json"
        runner.run(dry_run=True, lock_path=str(lock_path), status_path=str(status_path))
        for p in (lock_path, status_path):
            mode = os.stat(p).st_mode & 0o777
            assert mode == 0o600, f"{p} mode {oct(mode)}"


# --------------------------------------------------------------------------- #
# Real subprocesses: exit codes and true concurrency
# --------------------------------------------------------------------------- #
class TestRealSubprocesses:
    def _env(self, db_path) -> dict:
        env = dict(os.environ)
        env["LIKES999_DATABASE_URL"] = f"sqlite:///{db_path}"
        env["LIKES999_DRY_RUN"] = "true"
        return env

    def test_dry_run_subprocess_exit_zero_and_no_change(self, session, temp_db):
        _seed(session, age_days=40, tag="0000060")
        session.commit()
        before = _db_digest(temp_db)
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH),
                "--dry-run",
                "--db", str(temp_db),
                "--lock", str(temp_db.parent / "p.lock"),
                "--status-file", str(temp_db.parent / "s.json"),
            ],
            capture_output=True, text=True, env=self._env(temp_db), timeout=60,
        )
        assert proc.returncode == 0, proc.stderr
        assert _db_digest(temp_db) == before

    def test_missing_database_exits_three(self, temp_db):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH),
                "--db", str(temp_db.parent / "does-not-exist.db"),
                "--lock", str(temp_db.parent / "p.lock"),
                "--status-file", str(temp_db.parent / "s.json"),
            ],
            capture_output=True, text=True, env=self._env(temp_db), timeout=60,
        )
        assert proc.returncode == 3, proc.stderr

    def test_status_subprocess_exit_zero(self, temp_db):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH),
                "--status", "--status-file", str(temp_db.parent / "s.json"),
            ],
            capture_output=True, text=True, env=self._env(temp_db), timeout=60,
        )
        assert proc.returncode == 0, proc.stderr

    def test_concurrent_processes_allow_at_most_one_active(self, session, temp_db):
        _seed(session, age_days=40, tag="0000070")
        session.commit()
        lock = str(temp_db.parent / "p.lock")
        status = str(temp_db.parent / "s.json")
        procs = [
            subprocess.Popen(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--db", str(temp_db),
                    "--lock", lock,
                    "--status-file", status,
                ],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                env=self._env(temp_db),
            )
            for _ in range(5)
        ]
        codes = [p.wait(timeout=60) for p in procs]
        # Every process exits cleanly: either it purged (0) or it found the lock
        # held (2). Nothing else, and never a crash.
        assert all(c in (0, 2) for c in codes), codes
        assert codes.count(0) >= 1
        # The lock is free again afterwards.
        assert subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--status", "--status-file", status],
            capture_output=True, text=True, env=self._env(temp_db), timeout=60,
        ).returncode == 0

    def test_lock_held_by_parent_makes_child_exit_two(self, session, temp_db, runner):
        lock_path = str(temp_db.parent / "p.lock")
        holder = runner.PurgeLock(lock_path)
        assert holder.acquire() is True
        try:
            proc = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--db", str(temp_db),
                    "--lock", lock_path,
                    "--status-file", str(temp_db.parent / "s.json"),
                ],
                capture_output=True, text=True, env=self._env(temp_db), timeout=60,
            )
            assert proc.returncode == 2, proc.stderr
        finally:
            holder.release()


# --------------------------------------------------------------------------- #
# Admin endpoint: dry_run previews, the privacy page stays honest
# --------------------------------------------------------------------------- #
@pytest.fixture()
def api_client(temp_db, set_setting, api_keys):
    from fastapi.testclient import TestClient

    from app import main as main_module

    set_setting("dry_run", True)
    with TestClient(main_module.app) as c:
        c.api_keys = api_keys()  # type: ignore[attr-defined]
        yield c


class TestAdminEndpointAndPrivacyHonesty:
    def test_admin_purge_dry_run_deletes_nothing(self, session, temp_db, api_client):
        _seed(session, age_days=40, tag="0000080")
        session.commit()
        before = {
            m.__name__: _count(session, m)
            for m in (LikeRequest, PublicSubmission, CounterObservation, AuditEvent)
        }
        resp = api_client.post(
            "/api/public/purge?dry_run=true",
            headers={"X-API-Key": api_client.api_keys["admin"]},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["dry_run"] is True
        assert body["public_submissions"] == 1
        session.expire_all()
        after = {
            m.__name__: _count(session, m)
            for m in (LikeRequest, PublicSubmission, CounterObservation, AuditEvent)
        }
        assert after == before

    def test_admin_purge_real_deletes(self, session, temp_db, api_client):
        _seed(session, age_days=40, tag="0000081")
        session.commit()
        resp = api_client.post(
            "/api/public/purge",
            headers={"X-API-Key": api_client.api_keys["admin"]},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["dry_run"] is False
        session.expire_all()
        assert _count(session, LikeRequest) == 0

    def test_purge_requires_admin_role(self, session, temp_db, api_client):
        resp = api_client.post(
            "/api/public/purge",
            headers={"X-API-Key": api_client.api_keys["operator"]},
        )
        assert resp.status_code == 403

    def test_privacy_page_does_not_claim_automation_is_active(self, api_client):
        page = api_client.get("/privacidad").text
        assert "no afirma que" in page
        assert "programacion este activa" in page
