"""Catalogo de actividades del Motor GRIID de Promocion (M2).

Cada actividad declara **como se comprueba** en el estado real de GRIID. La
verificacion no pregunta al participante: consulta la fila que la accion dejo
en la base (un follow, un comentario, una reaccion, un compartido). Si la fila
no existe, la participacion no se verifica y no se paga.

``ff_likes`` esta en el catalogo para poder explicar **por que** no esta
disponible. No hay operacion legitima y verificable de likes de Free Fire:
no existe API oficial documentada, automatizar el juego exige credenciales de
terceros y una aceptacion del proveedor no prueba una entrega. Por eso la
actividad se declara bloqueada, no se simula y no se paga.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Follow, PostComment, PostLike, PostShare, PromoCampaign, PromoParticipation

#: Estados de una participacion. Solo ``verified`` paga.
PARTICIPATION_STATUSES = frozenset({"assigned", "completed", "verified", "rejected"})


class ActivityError(Exception):
    """Actividad no admitida, con codigo estable y estado HTTP sugerido."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class Activity:
    key: str
    label: str
    description: str
    #: Una actividad verificable exige una accion medible en la base.
    available: bool = True
    needs_target_post: bool = False
    #: Motivos por los que la actividad no se puede ofrecer.
    blocked_reasons: tuple[str, ...] = field(default_factory=tuple)
    verifier: Callable[..., tuple[bool, str]] | None = None


def _follows(session: Session, campaign: PromoCampaign, participation: PromoParticipation) -> tuple[bool, str]:
    row = session.execute(
        select(Follow.id).where(
            Follow.follower_id == int(participation.user_id),
            Follow.followee_id == int(campaign.owner_user_id),
        )
    ).first()
    if row is None:
        return False, "No consta que la cuenta siga al creador de la campaña."
    return True, "Seguimiento comprobado en la base de GRIID."


def _comments(session: Session, campaign: PromoCampaign, participation: PromoParticipation) -> tuple[bool, str]:
    if not campaign.target_post_id:
        return False, "La campaña no declara publicación objetivo."
    since = participation.created_at or dt.datetime.now(dt.timezone.utc)
    if since.tzinfo is None:
        since = since.replace(tzinfo=dt.timezone.utc)
    row = session.execute(
        select(PostComment.id).where(
            PostComment.post_id == int(campaign.target_post_id),
            PostComment.user_id == int(participation.user_id),
            PostComment.deleted_at.is_(None),
            PostComment.created_at >= since,
        )
    ).first()
    if row is None:
        return False, "No hay comentario del participante en la publicación desde que se asignó la actividad."
    return True, "Comentario comprobado en la base de GRIID."


def _reactions(session: Session, campaign: PromoCampaign, participation: PromoParticipation) -> tuple[bool, str]:
    if not campaign.target_post_id:
        return False, "La campaña no declara publicación objetivo."
    row = session.execute(
        select(PostLike.id).where(
            PostLike.post_id == int(campaign.target_post_id),
            PostLike.user_id == int(participation.user_id),
        )
    ).first()
    if row is None:
        return False, "No consta una reacción del participante en la publicación."
    return True, "Reaccion comprobada en la base de GRIID."


def _shares(session: Session, campaign: PromoCampaign, participation: PromoParticipation) -> tuple[bool, str]:
    if not campaign.target_post_id:
        return False, "La campaña no declara publicación objetivo."
    since = participation.created_at or dt.datetime.now(dt.timezone.utc)
    if since.tzinfo is None:
        since = since.replace(tzinfo=dt.timezone.utc)
    row = session.execute(
        select(PostShare.id).where(
            PostShare.post_id == int(campaign.target_post_id),
            PostShare.user_id == int(participation.user_id),
            PostShare.created_at >= since,
        )
    ).first()
    if row is None:
        return False, "No consta un compartido del participante desde que se asignó la actividad."
    return True, "Compartido comprobado en la base de GRIID."


ACTIVITIES: dict[str, Activity] = {
    "seguir_cuenta": Activity(
        key="seguir_cuenta",
        label="Seguir al creador",
        description="Sigue la cuenta que publica la campaña. Se verifica contra el grafo social real.",
        verifier=_follows,
    ),
    "comentar_post": Activity(
        key="comentar_post",
        label="Comentar una publicación",
        description="Comenta la publicación indicada. Se verifica que el comentario exista y sea tuyo.",
        needs_target_post=True,
        verifier=_comments,
    ),
    "reaccionar_post": Activity(
        key="reaccionar_post",
        label="Reaccionar a una publicación",
        description="Deja una reacción en la publicación indicada. Se verifica contra la tabla de reacciones.",
        needs_target_post=True,
        verifier=_reactions,
    ),
    "compartir_post": Activity(
        key="compartir_post",
        label="Compartir una publicación",
        description="Comparte la publicación indicada. Se verifica contra la tabla de compartidos.",
        needs_target_post=True,
        verifier=_shares,
    ),
    "ff_likes": Activity(
        key="ff_likes",
        label="Likes de Free Fire (no disponible)",
        description=(
            "Entrega de likes dentro de Free Fire. No está disponible: no existe una "
            "operación legítima y verificable contratada."
        ),
        available=False,
        blocked_reasons=(
            "No hay API oficial de Free Fire documentada para likes.",
            "Automatizar el juego exigiría credenciales de terceros o cuentas bot: prohibido.",
            "Una aceptación del proveedor no prueba una entrega; falta lectura independiente del contador.",
            "Sin esas piezas, cualquier «like enviado» sería una simulación y no se puede cobrar.",
        ),
    ),
}


def catalog() -> list[dict]:
    """Catalogo publico. Nunca marca como disponible lo que no se verifica."""
    return [
        {
            "key": activity.key,
            "label": activity.label,
            "description": activity.description,
            "available": activity.available,
            "needs_target_post": activity.needs_target_post,
            "blocked_reasons": list(activity.blocked_reasons),
        }
        for activity in ACTIVITIES.values()
    ]


def get_activity(key: str) -> Activity:
    activity = ACTIVITIES.get(str(key or "").strip().lower())
    if activity is None:
        raise ActivityError("actividad_desconocida", "Esa actividad no existe.")
    return activity


def ensure_available(activity: Activity) -> None:
    """Una actividad bloqueada no se puede ofrecer ni cobrar."""
    if not activity.available:
        raise ActivityError(
            "actividad_no_disponible",
            "Esa actividad no está disponible: no hay operación legítima y verificable.",
            409,
        )


def validate(activity: Activity, campaign: PromoCampaign) -> None:
    """Rechaza actividades bloqueadas o sin el objetivo que necesitan."""
    ensure_available(activity)
    if activity.needs_target_post and not campaign.target_post_id:
        raise ActivityError(
            "objetivo_requerido",
            "Esta actividad necesita una publicación objetivo.",
        )


def verify(
    session: Session, campaign: PromoCampaign, participation: PromoParticipation
) -> tuple[bool, str]:
    """Comprueba la actividad contra el estado real. Fail-closed."""
    activity = ACTIVITIES.get(participation.activity or "")
    if activity is None or activity.verifier is None:
        return False, "Actividad sin verificador: no se puede confirmar."
    return activity.verifier(session, campaign, participation)


__all__ = [
    "ACTIVITIES",
    "PARTICIPATION_STATUSES",
    "Activity",
    "ActivityError",
    "catalog",
    "ensure_available",
    "get_activity",
    "validate",
    "verify",
]
