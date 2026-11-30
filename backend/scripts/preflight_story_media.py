#!/usr/bin/env python3
"""Preflight read-only for legacy private story media.

Only SELECTs are executed. It never copies, updates, deletes or commits.
Exit code 0 means the private legacy set is safe to prepare; 2 means blockers.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db, story_media_migration, uploads  # noqa: E402
from app.db import Story, User  # noqa: E402


#: Tables the preflight reads. A valid database must contain all of them.
REQUIRED_TABLES = frozenset({"users", "stories", "social_posts", "space_posts"})


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sqlite_path(database_url: str) -> Path:
    """Resolve a SQLite DSN to its file path without touching the database."""
    if not database_url.startswith("sqlite://"):
        raise ValueError("database_not_sqlite")
    path = database_url[len("sqlite:///"):]
    if database_url.startswith("sqlite:////"):
        path = "/" + database_url[len("sqlite:////"):]
    return Path(path).resolve()


def inspect_database(path: Path) -> dict:
    """Inspect schema and integrity using a read-only SQLite connection."""
    result = {
        "database_backend": "sqlite",
        "database_path": str(path),
        "required_tables": sorted(REQUIRED_TABLES),
    }
    if not path.is_file():
        return {
            **result,
            "status": "blocked",
            "reason": "schema_missing",
            "missing_tables": sorted(REQUIRED_TABLES),
        }
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = connection.execute("PRAGMA integrity_check").fetchone()
            integrity = row[0] if row else "sin resultado"
            if integrity != "ok":
                return {
                    **result,
                    "status": "blocked",
                    "reason": "database_corrupt",
                    "integrity_check": integrity,
                }
            tables = {
                str(row[0])
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
        finally:
            connection.close()
    except (sqlite3.DatabaseError, OSError) as exc:
        return {
            **result,
            "status": "blocked",
            "reason": "database_corrupt",
            "detail": str(exc),
        }
    missing = sorted(REQUIRED_TABLES - tables)
    if missing:
        return {
            **result,
            "status": "blocked",
            "reason": "schema_incomplete" if tables else "schema_missing",
            "missing_tables": missing,
        }
    return {**result, "status": "schema_ok", "tables": sorted(tables)}


def _public_name(media: str) -> str | None:
    if not media.startswith(f"{uploads.PUBLIC_UPLOADS_URL}/"):
        return None
    name = media.rsplit("/", 1)[-1]
    return name if uploads.safe_media_filename(name) else None


def build_report(session, *, public_dir: Path, private_dir: Path) -> dict:
    """Build the read-only report for a session whose schema is already valid."""
    private_rows = session.execute(
        select(Story)
        .join(User, User.id == Story.user_id)
        .where(
            User.is_private.is_(True),
            Story.media_url.like(f"{uploads.PUBLIC_UPLOADS_URL}/%"),
        )
    ).scalars().all()
    public_rows = session.execute(
        select(Story)
        .join(User, User.id == Story.user_id)
        .where(
            User.is_private.is_(False),
            Story.media_url.like(f"{uploads.PUBLIC_UPLOADS_URL}/%"),
        )
    ).scalars().all()
    all_legacy = session.execute(
        select(Story)
        .outerjoin(User, User.id == Story.user_id)
        .where(Story.media_url.like(f"{uploads.PUBLIC_UPLOADS_URL}/%"))
    ).scalars().all()
    private_key_rows = session.execute(
        select(Story)
        .join(User, User.id == Story.user_id)
        .where(
            User.is_private.is_(True),
            Story.media_url.like(f"{uploads.STORY_MEDIA_PREFIX}%"),
        )
    ).scalars().all()
    refs = story_media_migration.media_references(session)
    user_ids = {int(row) for row in session.execute(select(User.id)).scalars()}

    private_ids = {int(row.id) for row in private_rows}
    private_names = set()
    missing_files = 0
    invalid_names = 0
    missing_owners = 0
    shared = 0
    private_copy_matches = 0
    private_copy_missing = 0
    private_copy_mismatch = 0
    for row in all_legacy:
        if int(row.user_id) not in user_ids:
            missing_owners += 1
    for row in private_rows:
        name = _public_name(str(row.media_url or ""))
        if name is None:
            invalid_names += 1
            continue
        private_names.add(name)
        src = public_dir / name
        dst = private_dir / name
        if not src.is_file():
            missing_files += 1
        if dst.is_file():
            try:
                if _digest(src) == _digest(dst):
                    private_copy_matches += 1
                else:
                    private_copy_mismatch += 1
            except OSError:
                private_copy_mismatch += 1
        else:
            private_copy_missing += 1
        blockers = {
            ref for ref in refs.get(name, frozenset())
            if not (ref[0] == "story" and ref[1] in private_ids)
        }
        if blockers:
            shared += 1

    private_key_missing = 0
    private_key_invalid = 0
    for row in private_key_rows:
        name = uploads.parse_story_media_key(
            str(row.media_url or ""), owner_id=int(row.user_id)
        )
        if name is None:
            private_key_invalid += 1
        elif not (private_dir / name).is_file():
            private_key_missing += 1

    public_files = {p.name for p in public_dir.iterdir() if p.is_file()} if public_dir.is_dir() else set()
    private_files = {p.name for p in private_dir.iterdir() if p.is_file()} if private_dir.is_dir() else set()
    public_refs = set(refs)
    orphan_public = public_files - public_refs
    orphan_private = private_files - public_refs

    phase1_blockers = missing_files + invalid_names + missing_owners + private_copy_mismatch
    purge_blockers = (
        phase1_blockers
        + shared
        + private_copy_missing
        + private_key_invalid
        + private_key_missing
    )
    if phase1_blockers:
        status = "blocked"
    elif purge_blockers:
        status = "phase1_safe_purge_blocked"
    else:
        status = "safe"
    report = {
        "status": status,
        "database_backend": "sqlite",
        "legacy_stories_total": len(all_legacy),
        "legacy_private_stories": len(private_rows),
        "legacy_public_stories": len(public_rows),
        "legacy_private_distinct_files": len(private_names),
        "legacy_private_files_missing_public": missing_files,
        "legacy_private_invalid_names": invalid_names,
        "legacy_stories_missing_owner": missing_owners,
        "legacy_private_shared_with_non_private": shared,
        "legacy_private_private_copy_matches": private_copy_matches,
        "legacy_private_private_copy_missing": private_copy_missing,
        "legacy_private_private_copy_mismatch": private_copy_mismatch,
        "private_key_stories": len(private_key_rows),
        "private_key_invalid": private_key_invalid,
        "private_key_files_missing": private_key_missing,
        "public_dir_files": len(public_files),
        "private_dir_files": len(private_files),
        "public_orphan_files": len(orphan_public),
        "private_orphan_files": len(orphan_private),
        "safe_to_phase1": phase1_blockers == 0,
        "safe_to_purge": purge_blockers == 0,
        "phase1_blockers": phase1_blockers,
        "purge_blockers": purge_blockers,
    }
    return report


def main() -> int:
    if db._engine.url.get_backend_name() != "sqlite":
        print(json.dumps({"status": "blocked", "reason": "database_not_sqlite"}))
        return 2

    database = db._engine.url.database
    if not database or database == ":memory:":
        print(
            json.dumps(
                {
                    "status": "blocked",
                    "reason": "schema_missing",
                    "missing_tables": sorted(REQUIRED_TABLES),
                },
                sort_keys=True,
                indent=2,
            )
        )
        return 2

    path = Path(database).resolve()
    schema = inspect_database(path)
    if schema["status"] != "schema_ok":
        print(json.dumps(schema, sort_keys=True, indent=2))
        return 2

    public_dir = Path(uploads.UPLOADS_DIR)
    private_dir = Path(uploads.STORY_UPLOADS_DIR)
    try:
        with db.SessionLocal() as session:
            report = build_report(
                session, public_dir=public_dir, private_dir=private_dir
            )
    except (SQLAlchemyError, sqlite3.DatabaseError) as exc:
        print(
            json.dumps(
                {
                    "status": "blocked",
                    "reason": "database_corrupt",
                    "detail": str(exc),
                },
                sort_keys=True,
                indent=2,
            )
        )
        return 2

    report["database_path"] = str(path)
    report["schema_status"] = "schema_ok"
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["phase1_blockers"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
