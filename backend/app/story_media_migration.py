"""Migracion idempotente de media publica de historias al namespace privado.

La primera fase copia y actualiza la base de datos; no elimina el original.
``purge_public`` es una segunda fase explicita: solo borra el original despues
de comprobar que existe una copia privada valida y un backup.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import shutil
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import uploads
from .db import SocialPost, SpacePost, Story, User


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
    shared: int = 0
    hash_verified: int = 0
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
            "shared": self.shared,
            "hash_verified": self.hash_verified,
            "errors": list(self.errors),
            "items": [item.__dict__ for item in self.items],
        }


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_verified(src: Path, dst: Path, *, label: str) -> None:
    digest = _digest(src)
    if dst.exists():
        if _digest(dst) != digest:
            raise OSError(f"{label} ya existe con contenido distinto: {dst}")
        os.chmod(dst, 0o600)
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(dst.parent, 0o700)
    tmp = dst.with_name(f".{dst.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
    try:
        shutil.copy2(src, tmp)
        os.chmod(tmp, 0o600)
        if _digest(tmp) != digest:
            raise OSError(f"{label} no conserva el SHA-256: {dst}")
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def _backup(src: Path, backup_dir: Path, filename: str) -> None:
    backup_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(backup_dir, 0o700)
    _copy_verified(src, backup_dir / filename, label="El backup")


def _copy_private(src: Path, dst: Path) -> None:
    _copy_verified(src, dst, label="El destino privado")


def _legacy_filename(media: str) -> str | None:
    if not media.startswith(f"{uploads.PUBLIC_UPLOADS_URL}/"):
        return None
    name = media.rsplit("/", 1)[-1]
    return name if uploads.safe_media_filename(name) else None


def media_references(session: Session) -> dict[str, frozenset[tuple[str, int]]]:
    """Devuelve qué registros usan cada archivo de media.

    Incluye historias públicas y privadas, publicaciones, posts de espacios y
    avatares/portadas con URL pública. Se usa para no purgar un archivo que
    también pertenece a otro registro.
    """
    refs: defaultdict[str, set[tuple[str, int]]] = defaultdict(set)
    for story in session.execute(select(Story)).scalars():
        media = str(story.media_url or "")
        filename = _legacy_filename(media)
        if filename is None and media.startswith(uploads.STORY_MEDIA_PREFIX):
            filename = uploads.parse_story_media_key(media, owner_id=story.user_id)
        if filename:
            refs[filename].add(("story", int(story.id)))
    for post in session.execute(select(SocialPost)).scalars():
        for value in (
            post.media_url,
            post.clip_url,
            post.clip_poster_url,
            post.rank_icon_url,
        ):
            filename = _legacy_filename(str(value or ""))
            if filename:
                refs[filename].add(("post", int(post.id)))
    for post in session.execute(select(SpacePost)).scalars():
        filename = _legacy_filename(str(post.media_url or ""))
        if filename:
            refs[filename].add(("space_post", int(post.id)))
    for user in session.execute(select(User)).scalars():
        for value in (user.avatar, user.cover):
            filename = _legacy_filename(str(value or ""))
            if filename:
                refs[filename].add(("user", int(user.id)))
    return {name: frozenset(items) for name, items in refs.items()}


def migrate_story_media(
    session: Session,
    *,
    public_dir: Path,
    private_dir: Path,
    backup_dir: Path,
    apply: bool = False,
    purge_public: bool = False,
    private_only: bool = True,
    include_public: bool = False,
) -> MigrationReport:
    """Copia/actualiza historias legacy y opcionalmente purga el original publico.

    Por defecto solo se migran autores privados. Migrar historias publicas exige
    ``include_public=True`` de forma explicita; ``private_only=False`` por si
    solo no basta. ``purge_public`` nunca borra un archivo compartido con otro
    registro y nunca se activa automaticamente.
    """
    if include_public:
        private_only = False
    elif not private_only:
        raise ValueError("private_only=False requiere include_public=True")
    public_dir = public_dir.resolve()
    private_dir = private_dir.resolve()
    backup_dir = backup_dir.resolve()
    report = MigrationReport(applied=apply)

    legacy_query = select(Story).where(
        Story.media_url.like(f"{uploads.PUBLIC_UPLOADS_URL}/%")
    )
    if private_only:
        legacy_query = legacy_query.join(User, User.id == Story.user_id).where(
            User.is_private.is_(True)
        )
    legacy = session.execute(legacy_query).scalars().all()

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
            if _digest(src) != _digest(dst):
                raise OSError("La copia privada no conserva el SHA-256.")
            story.media_url = uploads.story_media_key(story.user_id, filename)
            report.copied += 1
            report.updated += 1
            report.hash_verified += 1
            report.items.append(
                MigrationItem(story.id, story.user_id, filename, "copied")
            )
        except OSError as exc:
            report.errors.append(f"story={story.id}: {exc}")

    if purge_public:
        private_query = select(Story).where(
            Story.media_url.like(f"{uploads.STORY_MEDIA_PREFIX}%")
        )
        if private_only:
            private_query = private_query.join(User, User.id == Story.user_id).where(
                User.is_private.is_(True)
            )
        private_rows = session.execute(private_query).scalars().all()
        refs = media_references(session)
        private_by_filename: defaultdict[str, set[tuple[str, int]]] = defaultdict(set)
        for story in private_rows:
            filename = uploads.parse_story_media_key(
                story.media_url or "", owner_id=story.user_id
            )
            if filename:
                private_by_filename[filename].add(("story", int(story.id)))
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
            blockers = refs.get(filename, frozenset()) - private_by_filename[filename]
            if blockers:
                report.shared += 1
                report.errors.append(
                    f"story={story.id}: archivo compartido con otro registro; no se purga"
                )
                continue
            if _digest(src) != _digest(dst):
                report.errors.append(
                    f"story={story.id}: SHA-256 distinto entre publico y privado; no se purga"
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
                if _digest(src) != _digest(dst):
                    raise OSError("La copia privada no conserva el SHA-256.")
                src.unlink()
                report.purged += 1
                report.hash_verified += 1
                report.items.append(
                    MigrationItem(story.id, story.user_id, filename, "purged")
                )
            except OSError as exc:
                report.errors.append(f"story={story.id}: no se pudo purgar: {exc}")

    if apply:
        session.commit()
    return report
