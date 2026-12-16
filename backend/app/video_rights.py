"""M123 — Derechos de autor sobre video propio.

GRIID acepta videos propios de hasta 2 minutos **ya editados**, con su audio o
musica incorporada. La biblioteca musical es opcional: no se sustituye ni se
elimina la pista original del usuario.

Reglas de esta capa:

* No se bloquea un video automaticamente por "contener musica comercial". No hay
  deteccion automatica y no se finge que la haya.
* Para publicar un video, el autor **declara** que tiene autorizacion para usar
  el contenido y su musica. La declaracion se guarda con fecha y version del
  texto.
* Cualquiera puede presentar una reclamacion. Entra como ``recibida`` y la
  resuelve una persona: desestimar, silenciar, restringir o retirar.
* Cada decision queda en ``moderation_actions`` (libro de solo anadir).
* GRIID no afirma tener licencia sobre la musica que el usuario incorporo.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import (
    CopyrightClaim,
    ModerationAction,
    SocialPost,
    Story,
    VideoRightsDeclaration,
)

STATEMENT_VERSION = "2026-12-01"


def _env_int(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, ""))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


MAX_CLIP_SECONDS = _env_int("LIKES999_MAX_CLIP_SECONDS", 120)

STATEMENT_TEXT = (
    "Declaro que tengo autorizacion para usar este video y el audio o la musica "
    "que incorpora, y que GRIID puede alojarlo y mostrarlo en la plataforma. "
    "Entiendo que puedo recibir una reclamacion y que el contenido puede ser "
    "silenciado, restringido o retirado si la reclamacion se estima."
)

CLAIM_ACTIONS = ("desestimar", "silenciar", "restringir", "retirar")
CLAIM_STATUSES = ("recibida", "en_revision", "desestimada", "silenciada", "restringida", "retirada")


class RightsError(RuntimeError):
    """Error de la capa de derechos. ``code`` viaja a la respuesta HTTP."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def policy() -> dict[str, Any]:
    """Texto publico de la politica. Lo que no se verifica no se promete."""
    return {
        "statement": STATEMENT_TEXT,
        "statement_version": STATEMENT_VERSION,
        "max_clip_seconds": MAX_CLIP_SECONDS,
        "library_optional": True,
        "original_audio_preserved": True,
        "automatic_blocking": False,
        "claims_actions": list(CLAIM_ACTIONS),
        "claims_statuses": list(CLAIM_STATUSES),
        "notes": [
            "GRIID no recodifica ni sustituye el audio original del video.",
            "GRIID no afirma tener licencia sobre la musica que el usuario incorporo.",
            "Una reclamacion no borra el contenido por si sola: la revisa una persona.",
        ],
    }


def requires_declaration(*, clip_url: str = "", media_kind: str = "") -> bool:
    return bool(clip_url) or (media_kind or "").strip().lower() == "video"


def ensure_declared(*, declared: bool, clip_url: str = "", media_kind: str = "") -> None:
    """Falla en cerrado: un video sin declaracion no se publica."""
    if requires_declaration(clip_url=clip_url, media_kind=media_kind) and not declared:
        raise RightsError(
            "derechos_no_declarados",
            "Debes declarar que tienes autorizacion para usar el video y su musica.",
        )


def ensure_length(*, clip_url: str = "", clip_seconds: int = 0) -> None:
    """Rechaza un video declarado por encima del tope.

    La duracion la aporta el cliente porque el endpoint de publicacion no
    recibe el archivo. El cargador mide ademas con ``ffprobe`` cuando esta
    disponible. Un valor ausente (0) no se convierte en rechazo.
    """
    if not clip_url or not clip_seconds:
        return
    if int(clip_seconds) > MAX_CLIP_SECONDS:
        raise RightsError(
            "clip_demasiado_largo",
            f"El video supera el maximo de {MAX_CLIP_SECONDS} segundos.",
        )


def record_declaration(
    session: Session,
    *,
    user_id: int,
    target_type: str,
    target_id: int,
) -> VideoRightsDeclaration:
    row = VideoRightsDeclaration(
        user_id=user_id,
        target_type=target_type,
        target_id=target_id,
        statement_version=STATEMENT_VERSION,
        accepted=True,
    )
    session.add(row)
    return row


def target_of(session: Session, target_type: str, target_id: int) -> SocialPost | Story | None:
    if target_type == "story":
        return session.get(Story, int(target_id))
    return session.get(SocialPost, int(target_id))


def file_claim(
    session: Session,
    *,
    target_type: str,
    target_id: int,
    claimant_name: str,
    claimant_contact: str,
    reason: str,
    good_faith: bool,
) -> CopyrightClaim:
    if target_type not in ("post", "story"):
        raise RightsError("destino_invalido", "El contenido denunciado no es valido.")
    name = (claimant_name or "").strip()[:120]
    contact = (claimant_contact or "").strip()[:200]
    text = (reason or "").strip()[:1000]
    if not name or not contact:
        raise RightsError("datos_incompletos", "Indica tu nombre y un medio de contacto.")
    if len(text) < 20:
        raise RightsError("motivo_corto", "Explica el motivo de la reclamacion (20 caracteres o mas).")
    if not good_faith:
        raise RightsError("sin_buena_fe", "Debes declarar que la reclamacion es de buena fe.")
    target = target_of(session, target_type, target_id)
    if target is None:
        raise RightsError("no_encontrada", "El contenido denunciado no existe.", 404)
    claim = CopyrightClaim(
        target_type=target_type,
        target_id=int(target_id),
        claimant_name=name,
        claimant_contact=contact,
        reason=text,
        good_faith=True,
        status="recibida",
    )
    session.add(claim)
    session.flush()
    return claim


def claim_dict(claim: CopyrightClaim) -> dict[str, Any]:
    return {
        "id": claim.id,
        "target_type": claim.target_type,
        "target_id": claim.target_id,
        "status": claim.status,
        "reason": claim.reason,
        "created_at": claim.created_at.isoformat() if claim.created_at else None,
        "resolved_at": claim.resolved_at.isoformat() if claim.resolved_at else None,
        "resolution_note": claim.resolution_note or "",
    }


def resolve_claim(
    session: Session,
    *,
    claim_id: int,
    action: str,
    actor_id: int | None,
    note: str = "",
) -> dict[str, Any]:
    """Aplica la decision de moderacion y la registra.

    ``silenciar``/``restringir``/``retirar`` modifican el contenido;
    ``desestimar`` solo cierra la reclamacion. Ninguna accion borra datos: el
    retiro marca ``deleted_at``, que es reversible y auditable.
    """
    if action not in CLAIM_ACTIONS:
        raise RightsError("accion_invalida", "La accion de moderacion no es valida.")
    claim = session.get(CopyrightClaim, int(claim_id))
    if claim is None:
        raise RightsError("no_encontrada", "La reclamacion no existe.", 404)

    target = target_of(session, claim.target_type, claim.target_id)
    if target is None:
        raise RightsError("no_encontrada", "El contenido denunciado ya no existe.", 404)

    now = dt.datetime.now(dt.timezone.utc)
    if action == "desestimar":
        claim.status = "desestimada"
    elif action == "silenciar":
        target.audio_muted = True
        claim.status = "silenciada"
    elif action == "restringir":
        target.restricted = True
        claim.status = "restringida"
    else:
        target.deleted_at = now
        claim.status = "retirada"
    claim.resolution_note = (note or "").strip()[:500]
    claim.resolved_at = now

    session.add(
        ModerationAction(
            kind=f"copyright_{action}",
            actor_id=actor_id,
            target_user_id=getattr(target, "user_id", None),
            post_id=target.id if claim.target_type == "post" else None,
            reason=f"reclamacion #{claim.id}: {claim.resolution_note}"[:200],
        )
    )
    session.flush()
    return claim_dict(claim)


def claims_for(session: Session, *, status: str = "", limit: int = 50) -> list[dict[str, Any]]:
    query = select(CopyrightClaim).order_by(CopyrightClaim.created_at.desc())
    if status:
        query = query.where(CopyrightClaim.status == status)
    return [claim_dict(row) for row in session.execute(query.limit(max(1, min(limit, 100)))).scalars()]
