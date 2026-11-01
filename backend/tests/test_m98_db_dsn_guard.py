"""Un DSN que no sea SQLite debe fallar con un mensaje claro, no con un import roto.

``app/db.py`` construye su motor en tiempo de import. Antes de este guard, un
``LIKES999_DATABASE_URL`` apuntando a Postgres moria con un
``ModuleNotFoundError: psycopg`` lanzado desde dentro del dialecto de
SQLAlchemy: el proceso se caia *antes* de que
``Settings.validate_for_environment`` pudiera explicarlo. En Render eso se ve
como un "Deploy failed" sin causa legible.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from app.db import UnsupportedDatabaseError, _build_engine


class TestNonSqliteDsnIsRefused:
    def test_postgres_dsn_raises_the_project_error(self):
        with pytest.raises(UnsupportedDatabaseError) as exc:
            _build_engine("postgresql://user:pw@host/db")
        message = str(exc.value)
        assert "no es SQLite" in message
        assert "postgresql://user:pw@host/db" in message

    def test_the_error_never_leaks_a_driver_import_error(self):
        with pytest.raises(UnsupportedDatabaseError):
            _build_engine("postgresql://host/db")

    def test_memory_sqlite_still_builds(self):
        assert _build_engine("sqlite://") is not None

    def test_relative_sqlite_still_builds(self, tmp_path):
        assert _build_engine(f"sqlite:///{tmp_path/'x.db'}") is not None


class TestBootWithABadDsnExplainsItself:
    def test_importing_the_app_reports_the_refusal_in_plain_language(self):
        """El arranque debe decir que el DSN no vale, no que falta un modulo."""
        env = {
            "LIKES999_ENV": "production",
            "LIKES999_API_KEY_PEPPER": "a" * 32,
            "LIKES999_SESSION_SECRET": "b" * 36,
            "LIKES999_ADMIN_PASSWORD_HASH": "pbkdf2_sha256$1$x$y",
            "LIKES999_SESSION_COOKIE_SECURE": "true",
            "LIKES999_DATABASE_URL": "postgresql://host/db",
        }
        proc = subprocess.run(
            [sys.executable, "-c", "import app.main"],
            env=env,
            capture_output=True,
            text=True,
            cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]),
        )
        assert proc.returncode != 0
        combined = proc.stdout + proc.stderr
        assert "no es SQLite" in combined, combined[-600:]
        assert "ModuleNotFoundError" not in combined, combined[-600:]
