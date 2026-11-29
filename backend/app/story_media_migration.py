"""Migracion idempotente de media publica de historias al namespace privado.

La primera fase copia y actualiza la base de datos; no elimina el original.
``purge_public`` es una segunda fase explicita: solo borra el original despues
de comprobar que existe una copia privada valida y un backup.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import uploads
from .db import Story


@dataclass(frozen=True)
class MigrationItem:
    story_id: int
    user_id: int
    filename: str
    status: str
    message: str = ""


@dataclass
class MigrationReport:
    applied: bool
    scanned: int = 0
    copied: int = 0
    updated: int = 0
    purged: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    items: list[MigrationItem] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "applied": self.applied,
            "scanned": self.scanned,
            "copied": self.copied,
            "updated": self.updated,
            "purged": self.purged,
            "skipped": self.skipped,
            "errors": list(self.errors),
            "items": [item.__dict__ for item in self.items],
        }


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _backup(src: Path, backup_dir: Path, filename: str) -> None:
    backup_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(backup_dir, 0o700)
    target = backup_dir / filename
    if target.exists():
        if _digest(target) != _digest(src):
            raise OSError(f"El backup ya existe con contenido distinto: {target}")
        os.chmod(target, 0o600)
        return
    shutil.copy2(src, target)
    os.chmod(target, 0o600)


def _copy_private(src: Path, dst: Path) -> None:
    if dst.exists():
        if _digest(dst) != _digest(src):
            raise OSError(f"El destino privado ya existe con contenido distinto: {dst}")
        os.chmod(dst, 0o600)
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(dst.parent, 0o700)
    shutil.copy2(src, dst)
    os.chmod(dst, 0o600)


def _legacy_filename(media: str) -> str | None:
    if not media.startswith(f"{uploads.PUBLIC_UPLOADS_URL}/"):
        return None
    name = media.rsplit("/", 1)[-1]
    return name if uploads.safe_media_filename(name) else None


def migrate_story_media(
    session: Session,
    *,
    public_dir: Path,
    private_dir: Path,
    backup_dir: Path,
    apply: bool = False,
    purge_public: bool = False,
) -> MigrationReport:
    """Copia/actualiza historias legacy y opcionalmente purga el original publico."""
    public_dir = public_dir.resolve()
    private_dir = private_dir.resolve()
    backup_dir = backup_dir.resolve()
    report = MigrationReport(applied=apply)

    legacy = session.execute(
        select(Story).where(Story.media_url.like(f"{uploads.PUBLIC_UPLOADS_URL}/%"))
    ).scalars().all()

    for story in legacy:
        report.scanned += 1
        filename = _legacy_filename(story.media_url or "")
        if filename is None:
            report.errors.append(
                f"story={story.id}: nombre legacy invalido: {story.media_url!r}"
            )
            continue
        src = public_dir / filename
        dst = private_dir / filename
        if not src.is_file():
            report.errors.append(f"story={story.id}: no existe el archivo {src}")
            continue
        if not apply:
            report.copied += 1
            report.items.append(
                MigrationItem(story.id, story.user_id, filename, "would-copy")
            )
            continue
        try:
            _backup(src, backup_dir, filename)
            _copy_private(src, dst)
            story.media_url = uploads.story_media_key(story.user_id, filename)
            report.copied += 1
            report.updated += 1
            report.items.append(
                MigrationItem(story.id, story.user_id, filename, "copied")
            )
        except OSError as exc:
            report.errors.append(f"story={story.id}: {exc}")

    if purge_public:
        private_rows = session.execute(
            select(Story).where(
                Story.media_url.like(f"{uploads.STORY_MEDIA_PREFIX}%")
            )
        ).scalars().all()
        for story in private_rows:
            filename = uploads.parse_story_media_key(
                story.media_url or "", owner_id=story.user_id
            )
            if filename is None:
                report.errors.append(
                    f"story={story.id}: clave privada invalida: {story.media_url!r}"
                )
                continue
            src = public_dir / filename
            dst = private_dir / filename
            if not src.exists():
                report.skipped += 1
                continue
            if not dst.is_file():
                report.errors.append(
                    f"story={story.id}: falta la copia privada {dst}; no se purga"
                )
                continue
            if not apply:
                report.purged += 1
                report.items.append(
                    MigrationItem(story.id, story.user_id, filename, "would-purge")
                )
                continue
            try:
                _backup(src, backup_dir, filename)
                src.unlink()
                report.purged += 1
                report.items.append(
                    MigrationItem(story.id, story.user_id, filename, "purged")
                )
            except OSError as exc:
                report.errors.append(f"story={story.id}: no se pudo purgar: {exc}")

    if apply:
        session.commit()
    return report
