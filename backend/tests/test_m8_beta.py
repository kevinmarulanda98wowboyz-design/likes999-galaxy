"""Backup and verification tests for the beta (Mission 8).

The backup path matters for a private beta: if the operator cannot take a
consistent snapshot of the database, an incident has no recovery. These tests
exercise the real script against real SQLite files, including a deliberately
corrupt one.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import backup_db  # noqa: E402


def _make_db(path: Path) -> None:
    con = sqlite3.connect(path)
    try:
        for table in backup_db.EXPECTED_TABLES:
            con.execute(f"CREATE TABLE {table} (id INTEGER)")
        con.execute("INSERT INTO like_requests (id) VALUES (1)")
        con.commit()
    finally:
        con.close()


class TestResolveDbPath:
    def test_absolute_dsn_keeps_the_leading_slash(self, monkeypatch):
        monkeypatch.setenv("LIKES999_DATABASE_URL", "sqlite:////data/likes999.db")
        assert backup_db._resolve_db_path(None) == "/data/likes999.db"

    def test_relative_dsn_is_relative(self, monkeypatch):
        monkeypatch.setenv("LIKES999_DATABASE_URL", "sqlite:///./likes999.db")
        assert backup_db._resolve_db_path(None) == "./likes999.db"

    def test_explicit_path_wins(self, monkeypatch):
        monkeypatch.setenv("LIKES999_DATABASE_URL", "sqlite:////data/likes999.db")
        assert backup_db._resolve_db_path("/tmp/x.db") == "/tmp/x.db"

    def test_non_sqlite_dsn_is_refused(self, monkeypatch):
        monkeypatch.setenv("LIKES999_DATABASE_URL", "postgresql://host/db")
        with pytest.raises(SystemExit):
            backup_db._resolve_db_path(None)


class TestBackup:
    def test_backup_is_consistent_and_verifies(self, tmp_path):
        src = tmp_path / "src.db"
        _make_db(src)
        dest = backup_db.make_backup(str(src), str(tmp_path / "out"))
        assert Path(dest).exists()
        assert backup_db.verify(dest) == 0

    def test_backup_preserves_rows(self, tmp_path):
        src = tmp_path / "src.db"
        _make_db(src)
        dest = backup_db.make_backup(str(src), str(tmp_path / "out"))
        con = sqlite3.connect(dest)
        try:
            count = con.execute("SELECT COUNT(*) FROM like_requests").fetchone()[0]
        finally:
            con.close()
        assert count == 1

    def test_missing_source_is_refused(self, tmp_path):
        with pytest.raises(SystemExit):
            backup_db.make_backup(str(tmp_path / "nope.db"), str(tmp_path / "out"))

    def test_corrupt_file_fails_verification_without_crashing(self, tmp_path):
        bad = tmp_path / "bad.db"
        bad.write_bytes(b"not a sqlite database" * 100)
        assert backup_db.verify(str(bad)) == 1

    def test_missing_file_fails_verification(self, tmp_path):
        assert backup_db.verify(str(tmp_path / "absent.db")) == 1

    def test_database_without_expected_tables_is_rejected(self, tmp_path):
        partial = tmp_path / "partial.db"
        con = sqlite3.connect(partial)
        try:
            con.execute("CREATE TABLE unrelated (id INTEGER)")
            con.commit()
        finally:
            con.close()
        assert backup_db.verify(str(partial)) == 1

    def test_hot_backup_under_concurrent_writes_is_consistent(self, tmp_path):
        """The real case: snapshot while the server is writing.

        A filesystem copy can capture a torn state here. The backup API must
        produce a file that still passes integrity_check.
        """
        import threading
        import time

        src = tmp_path / "hot.db"
        con = sqlite3.connect(src)
        try:
            for table in backup_db.EXPECTED_TABLES:
                con.execute(f"CREATE TABLE {table} (id INTEGER)")
            con.execute("PRAGMA journal_mode=WAL")
            con.commit()
        finally:
            con.close()

        stop = threading.Event()

        def writer() -> None:
            w = sqlite3.connect(src)
            try:
                i = 0
                while not stop.is_set():
                    w.execute("INSERT INTO like_requests (id) VALUES (?)", (i,))
                    w.commit()
                    i += 1
            finally:
                w.close()

        thread = threading.Thread(target=writer)
        thread.start()
        try:
            time.sleep(0.2)
            dest = backup_db.make_backup(str(src), str(tmp_path / "out"))
        finally:
            stop.set()
            thread.join()

        assert backup_db.verify(dest) == 0

