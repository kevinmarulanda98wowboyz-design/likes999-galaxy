"""Publicaciones de comandos: ADB, Brevent, SetEdit y presets.

El comando no se ejecuta nunca desde GRIID. Se guarda como texto plano para que
el usuario lo lea y lo copie. La publicacion vive en ``social_posts`` y esta
tabla solo anade la ficha tecnica; asi hereda el feed, los comentarios, los
reportes y la moderacion que ya existen.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import social_feed
from .db import CommandEntry, CommandPost, SocialPost, User

CATEGORIES = {"adb", "brevent", "setedit", "sensitivity", "other"}
FORMATS = {"shell", "key_value", "preset"}
RISKS = {"safe", "advanced", "dangerous"}
REQUIREMENTS = {"adb", "root", "shizuku", "brevent", "setedit", "pc"}

MAX_ENTRIES = 20
MAX_ENTRY_TEXT = 2000
MAX_TITLE = 120
MAX_SUMMARY = 300
MAX_REVERT = 2000
MAX_NOTE = 200
MAX_LABEL = 80

_WS_RE = re.compile(r"\s+")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_DANGEROUS_RE = re.compile(
    r"(\brm\s+-rf\b|\bmkfs\b|\bdd\s+if=|\bfastboot\s+(?:flash|erase|format)\b|"
    r"\bpm\s+(?:uninstall|clear)\b|\bfactory[_ ]reset\b|\bwipe\s+data\b|"
    r"\bformat\s+/|\bmke2fs\b)",
    re.IGNORECASE,
)


class CommandError(Exception):
    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _single_line(raw: object, *, field: str, limit: int) -> str:
    text = _WS_RE.sub(" ", str(raw or "")).strip()
    if len(text) > limit:
        raise CommandError("texto_largo", f"{field} supera los {limit} caracteres.")
    return text


def _command_text(raw: object) -> str:
    text = str(raw or "").replace("\r\n", "\n").replace("\r", "\n")
    text = _CTRL_RE.sub("", text).strip()
    if not text:
        raise CommandError("comando_vacio", "Cada comando necesita un texto.")
    if len(text) > MAX_ENTRY_TEXT:
        raise CommandError(
            "comando_largo", f"Cada comando admite hasta {MAX_ENTRY_TEXT} caracteres."
        )
    if _DANGEROUS_RE.search(text):
        raise CommandError(
            "comando_peligroso",
            "Ese comando puede borrar datos o desinstalar componentes. No se publica.",
        )
    return text


def _category(raw: object) -> str:
    value = str(raw or "other").strip().lower()
    if value not in CATEGORIES:
        raise CommandError("categoria_invalida", "Categoria de comando no valida.")
    return value


def _format(raw: object, category: str) -> str:
    value = str(raw or "").strip().lower()
    if not value:
        value = {"setedit": "key_value", "sensitivity": "preset"}.get(
            category, "shell"
        )
    if value not in FORMATS:
        raise CommandError("formato_invalido", "Formato de comando no valido.")
    return value


def _risk(raw: object) -> str:
    value = str(raw or "advanced").strip().lower()
    if value not in RISKS:
        raise CommandError("riesgo_invalido", "Nivel de riesgo no valido.")
    return value


def _requirement_list(raw: object) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        values = raw.split(",")
    else:
        values = list(raw)  # type: ignore[arg-type]
    result: list[str] = []
    for item in values:
        value = str(item or "").strip().lower()
        if value and value in REQUIREMENTS and value not in result:
            result.append(value)
    return result


def _source_url(raw: object) -> str:
    value = str(raw or "").strip()[:255]
    if value and not re.match(r"^https?://", value, re.IGNORECASE):
        return ""
    return value


def create_command(
    session: Session,
    *,
    user: User,
    title: object,
    summary: object = "",
    category: object = "other",
    format: object = "",
    risk: object = "advanced",
    requirements: object = None,
    revert_text: object = "",
    tested_on: object = "",
    android_min: object = "",
    android_max: object = "",
    source_url: object = "",
    cover_url: object = "",
    entries: list[object] | None = None,
    allow_feed_publish: bool = True,
) -> SocialPost:
    """Crea un post normal y le adjunta una o varias lineas de comando."""
    clean_title = _single_line(title, field="El titulo", limit=MAX_TITLE)
    if not clean_title:
        raise CommandError("titulo_vacio", "El comando necesita un titulo.")
    clean_category = _category(category)
    clean_entries: list[dict[str, str]] = []
    for index, raw in enumerate(entries or []):
        if isinstance(raw, dict):
            label = raw.get("label")
            text = raw.get("text")
            note = raw.get("note")
        else:
            label = getattr(raw, "label", "")
            text = getattr(raw, "text", "")
            note = getattr(raw, "note", "")
        clean_label = _single_line(
            label or f"Comando {index + 1}", field="La etiqueta", limit=MAX_LABEL
        )
        clean_entries.append(
            {
                "label": clean_label or f"Comando {index + 1}",
                "text": _command_text(text),
                "note": _single_line(note, field="La nota", limit=MAX_NOTE),
            }
        )
    if not clean_entries:
        raise CommandError("comandos_vacios", "Anade al menos un comando.")
    if len(clean_entries) > MAX_ENTRIES:
        raise CommandError(
            "demasiados_comandos",
            f"Una publicacion admite hasta {MAX_ENTRIES} comandos.",
        )

    post = social_feed.publish(
        session,
        user=user,
        body=clean_title,
        media_url=cover_url,
        allow_feed_publish=allow_feed_publish,
        commit=False,
    )
    session.add(
        CommandPost(
            post_id=int(post.id),
            category=clean_category,
            format=_format(format, clean_category),
            risk=_risk(risk),
            requirements=",".join(_requirement_list(requirements)),
            summary=_single_line(summary, field="El resumen", limit=MAX_SUMMARY),
            revert_text=_command_text(revert_text) if revert_text else "",
            tested_on=_single_line(tested_on, field="El dispositivo probado", limit=120),
            android_min=_single_line(android_min, field="Android minimo", limit=16),
            android_max=_single_line(android_max, field="Android maximo", limit=16),
            source_url=_source_url(source_url),
        )
    )
    for position, entry in enumerate(clean_entries):
        session.add(
            CommandEntry(
                post_id=int(post.id),
                label=entry["label"],
                text=entry["text"],
                note=entry["note"],
                position=position,
            )
        )
    session.commit()
    session.refresh(post)
    return post


def _visible(stmt):
    return stmt.where(
        SocialPost.deleted_at.is_(None),
        SocialPost.allow_feed_publish.is_(True),
        SocialPost.archived_at.is_(None),
        SocialPost.restricted.is_(False),
    )


def list_commands(
    session: Session,
    *,
    limit: int = 30,
    category: str = "",
    author_id: int | None = None,
) -> list[SocialPost]:
    stmt = (
        select(SocialPost)
        .join(CommandPost, CommandPost.post_id == SocialPost.id)
        .order_by(SocialPost.created_at.desc(), SocialPost.id.desc())
        .limit(max(1, min(int(limit), 60)))
    )
    stmt = _visible(stmt)
    if author_id is not None:
        stmt = stmt.where(SocialPost.user_id == int(author_id))
    if category in CATEGORIES:
        stmt = stmt.where(CommandPost.category == category)
    return list(session.execute(stmt).scalars())


def _entries(session: Session, post_id: int) -> list[dict[str, Any]]:
    rows = session.execute(
        select(CommandEntry)
        .where(CommandEntry.post_id == int(post_id))
        .order_by(CommandEntry.position)
    ).scalars()
    return [
        {
            "id": int(row.id),
            "label": row.label or "",
            "text": row.text or "",
            "note": row.note or "",
            "position": int(row.position or 0),
        }
        for row in rows
    ]


def command_for_post(session: Session, post_id: int) -> dict[str, Any] | None:
    meta = session.get(CommandPost, int(post_id))
    if meta is None:
        return None
    return {
        "category": meta.category or "other",
        "format": meta.format or "shell",
        "risk": meta.risk or "advanced",
        "requirements": [
            item for item in (meta.requirements or "").split(",") if item
        ],
        "summary": meta.summary or "",
        "revert_text": meta.revert_text or "",
        "tested_on": meta.tested_on or "",
        "android_min": meta.android_min or "",
        "android_max": meta.android_max or "",
        "source_url": meta.source_url or "",
        "copy_count": int(meta.copy_count or 0),
        "entries": _entries(session, post_id),
    }


def increment_copy(session: Session, post_id: int) -> int:
    meta = session.get(CommandPost, int(post_id))
    if meta is None:
        raise CommandError("no_encontrada", "Ese comando no existe.", 404)
    post = session.get(SocialPost, int(post_id))
    if (
        post is None
        or post.deleted_at is not None
        or not post.allow_feed_publish
        or post.archived_at is not None
        or post.restricted
    ):
        raise CommandError("no_encontrada", "Ese comando no existe.", 404)
    meta.copy_count = int(meta.copy_count or 0) + 1
    session.commit()
    return int(meta.copy_count)
