"""Retencion de historias: filas expiradas y media huerfana.

La historia vive 24 h. Este modulo concentra el borrado para que el cron, el
script manual y las pruebas usen exactamente la misma regla. No se ejecuta al
arrancar: un job externo decide cuando llamar.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import uploads
from .db import Story, StoryHighlight, StoryHighlightItem, StoryMusic, StoryReaction, StoryView


@dataclass
class StoryPurgeReport:
    expired: int = 0
    deleted_views: int = 0
    deleted_music: int = 0
    deleted_reactions: int = 0
    orphan_files: int = 0
    preserved_highlights: int = 0
    errors: int = 0

    def to_dict(self) -> dict:
        return {
            "expired_stories": self.expired,
            "deleted_views": self.deleted_views,
            "deleted_music": self.deleted_music,
            "deleted_reactions": self.deleted_reactions,
            "orphan_files": self.orphan_files,
            "preserved_highlights": self.preserved_highlights,
            "errors": self.errors,
        }


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _story_file(value: str, owner_id: int) -> Path | None:
    return uploads.story_media_path(value, owner_id=int(owner_id))


def _unlink(path: Path | None) -> bool:
    if path is None:
        return False
    try:
        path.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def purge_expired_stories(
    session: Session,
    *,
    dry_run: bool = False,
    now: dt.datetime | None = None,
    retention_days: int = 0,
) -> StoryPurgeReport:
    """Borra historias expiradas o descartadas y su media privada.

    ``retention_days`` conserva el archivo y las destacadas antes de borrar.
    Una historia fijada en una destacada nunca se purga por caducidad: la
    destacada seguiria apuntando a una fila inexistente. La media solo se borra
    cuando ninguna otra historia la referencia.
    """
    report = StoryPurgeReport()
    moment = now or _utcnow()
    cutoff = moment - dt.timedelta(days=max(0, int(retention_days)))
    rows = session.execute(
        select(Story).where(
            (Story.expires_at <= cutoff) | (Story.deleted_at.is_not(None))
        )
    ).scalars().all()
    for story in rows:
        if story.deleted_at is None and session.execute(
            select(StoryHighlightItem.highlight_id)
            .join(StoryHighlight, StoryHighlight.id == StoryHighlightItem.highlight_id)
            .where(
                StoryHighlightItem.story_id == story.id,
                StoryHighlight.deleted_at.is_(None),
            )
        ).first():
            report.preserved_highlights += 1
            continue
        referenced = session.execute(
            select(Story.id).where(
                Story.id != story.id,
                (Story.media_url == story.media_url)
                | (Story.poster_url == story.poster_url),
            )
        ).first()
        if not dry_run:
            report.deleted_views += session.execute(
                delete(StoryView).where(StoryView.story_id == story.id)
            ).rowcount or 0
            report.deleted_music += session.execute(
                delete(StoryMusic).where(StoryMusic.story_id == story.id)
            ).rowcount or 0
            report.deleted_reactions += session.execute(
                delete(StoryReaction).where(StoryReaction.story_id == story.id)
            ).rowcount or 0
            session.execute(
                delete(StoryHighlightItem).where(
                    StoryHighlightItem.story_id == story.id
                )
            )
            session.delete(story)
        report.expired += 1
        if referenced:
            continue
        if not dry_run:
            _unlink(_story_file(str(story.media_url or ""), int(story.user_id)))
            _unlink(_story_file(str(story.poster_url or ""), int(story.user_id)))
    if not dry_run and rows:
        session.commit()
    return report


def purge_orphan_story_media(
    session: Session,
    *,
    dry_run: bool = False,
    min_age_seconds: int = 3600,
    directory: Path | None = None,
) -> StoryPurgeReport:
    """Borra archivos privados de historia que ninguna fila referencia.

    ``min_age_seconds`` evita borrar un archivo entre la subida y la creacion de
    la fila. Nunca toca archivos fuera del directorio privado de historias.
    """
    report = StoryPurgeReport()
    root = directory or uploads.STORY_UPLOADS_DIR
    if not root.is_dir():
        return report
    referenced: set[str] = set()
    for story in session.execute(select(Story)).scalars():
        for raw in (story.media_url, story.poster_url):
            filename = uploads.parse_story_media_key(
                str(raw or ""), owner_id=int(story.user_id)
            )
            if filename:
                referenced.add(filename)
    cutoff = _utcnow() - dt.timedelta(seconds=max(0, int(min_age_seconds)))
    for path in root.iterdir():
        if not path.is_file() or path.name in referenced:
            continue
        try:
            modified = dt.datetime.fromtimestamp(path.stat().st_mtime, tz=dt.timezone.utc)
        except OSError:
            report.errors += 1
            continue
        if modified > cutoff:
            continue
        if not dry_run and not _unlink(path):
            report.errors += 1
            continue
        report.orphan_files += 1
    return report
