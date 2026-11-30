"""Structured preflight checks for legacy private story media."""

from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import db, uploads
from app.db import Story
from app.main import app
from scripts import preflight_story_media


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient) -> dict:
    email = f"preflight-{uuid.uuid4().hex}@example.com"
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": "Preflight"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _legacy_story(client: TestClient, session, filename: str) -> Story:
    account = _register(client)
    response = client.post(
        "/api/v2/stories",
        json={"body": "Legacy preflight"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 201, response.text
    story = session.get(Story, response.json()["story"]["id"])
    assert story is not None
    story.media_url = f"{uploads.PUBLIC_UPLOADS_URL}/{filename}"
    session.commit()
    return story


def test_missing_schema_is_blocked(tmp_path: Path) -> None:
    path = tmp_path / "empty.db"
    sqlite3.connect(path).close()

    report = preflight_story_media.inspect_database(path)

    assert report["status"] == "blocked"
    assert report["reason"] == "schema_missing"
    assert "stories" in report["missing_tables"]


def test_valid_schema_without_legacy_stories_is_safe(session, temp_db, tmp_path: Path) -> None:
    schema = preflight_story_media.inspect_database(temp_db)
    assert schema["status"] == "schema_ok"

    report = preflight_story_media.build_report(
        session,
        public_dir=tmp_path / "public",
        private_dir=tmp_path / "private",
    )

    assert report["status"] == "safe"
    assert report["legacy_stories_total"] == 0


def test_missing_required_table_is_blocked(session, temp_db) -> None:
    session.execute(text("DROP TABLE social_posts"))
    session.commit()

    report = preflight_story_media.inspect_database(temp_db)

    assert report["status"] == "blocked"
    assert report["reason"] == "schema_incomplete"
    assert report["missing_tables"] == ["social_posts"]


def test_corrupt_database_is_blocked(tmp_path: Path) -> None:
    path = tmp_path / "corrupt.db"
    path.write_bytes(b"this is not a sqlite database")

    report = preflight_story_media.inspect_database(path)

    assert report["status"] == "blocked"
    assert report["reason"] == "database_corrupt"


def test_legacy_story_is_reported(client, session, tmp_path: Path) -> None:
    filename = f"legacy-{uuid.uuid4().hex}.png"
    public_dir = tmp_path / "public"
    public_dir.mkdir()
    (public_dir / filename).write_bytes(b"legacy-image")
    _legacy_story(client, session, filename)

    report = preflight_story_media.build_report(
        session,
        public_dir=public_dir,
        private_dir=tmp_path / "private",
    )

    assert report["legacy_stories_total"] == 1
    assert report["legacy_public_stories"] == 1
    assert report["status"] == "safe"


def test_main_reports_missing_schema_as_json(monkeypatch, tmp_path: Path, capsys) -> None:
    path = tmp_path / "missing.db"
    sqlite3.connect(path).close()
    monkeypatch.setattr(
        preflight_story_media.db,
        "_engine",
        db._build_engine(f"sqlite:///{path}"),
    )

    assert preflight_story_media.main() == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "blocked"
    assert payload["reason"] == "schema_missing"
