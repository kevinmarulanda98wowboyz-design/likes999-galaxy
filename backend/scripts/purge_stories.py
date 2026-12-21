#!/usr/bin/env python3
"""Purga de historias expiradas y media huerfana (cron cada 10 min).

Uso:
    python scripts/purge_stories.py
    python scripts/purge_stories.py --dry-run
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app import db as db_module  # noqa: E402
from app.config import settings  # noqa: E402
from app.story_lifecycle import purge_expired_stories, purge_orphan_story_media  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Purga historias y media huerfana.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--orphan-min-age", type=int, default=3600)
    args = parser.parse_args()
    session = db_module.SessionLocal()
    try:
        expired = purge_expired_stories(
            session,
            dry_run=args.dry_run,
            retention_days=settings.story_archive_days,
        )
        orphans = purge_orphan_story_media(
            session, dry_run=args.dry_run, min_age_seconds=args.orphan_min_age
        )
    finally:
        session.close()
    payload = {**expired.to_dict(), "orphan_files": orphans.orphan_files, "errors": expired.errors + orphans.errors}
    print(
        "Purga de historias "
        f"{'(simulacion)' if args.dry_run else 'completada'}: {payload}"
    )
    return 0 if payload["errors"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
