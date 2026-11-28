"""Contenido inicial de las cuentas nuevas de GRIID 2.0.

El alta crea una conversacion real con la cuenta oficial y dos notificaciones
reales en el centro de avisos. Todo son filas normales de la base: la bandeja de
chat y el panel de notificaciones las leen con el mismo codigo que cualquier
otro mensaje o aviso.

Solo se ejecuta desde el alta. Iniciar sesion otra vez no vuelve a sembrar nada:
la conversacion se busca por su ``direct_key`` y las notificaciones por su
``dedupe_key``. Las cuentas que ya existian no se tocan.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import (
    AppNotification,
    ChatMessage,
    Conversation,
    ConversationParticipant,
    User,
)
from .seed import ensure_official_account

#: Dos mensajes de la casa. El nombre publico se interpola en el primero.
WELCOME_MESSAGES: tuple[str, ...] = (
    "¡Bienvenido a GRIID, {name}! Soy GRIID Oficial. Esta es la comunidad de "
    "Free Fire donde puedes compartir tus partidas, descubrir clanes y competir "
    "en torneos.",
    "Tu cuenta ya está lista. Completa tu perfil, explora el feed y la "
    "comunidad, únete a grupos o clanes, y revisa torneos y misiones. Si "
    "necesitas ayuda, escríbenos por aquí.",
)

#: Dos avisos iniciales. Las claves son estables para que un reintento no
#: duplique la fila.
WELCOME_NOTIFICATIONS: tuple[dict[str, str], ...] = (
    {
        "key": "community",
        "title": "Bienvenido a GRIID",
        "body": "Tu cuenta en GRIID 2.0 ya está activa. Explora la comunidad y publica tu primera jugada.",
        "link": "/v2/comunidad",
    },
    {
        "key": "profile",
        "title": "Completa tu perfil",
        "body": "Añade tu avatar, tu UID y tu estilo de juego para que la comunidad te conozca.",
        "link": "/v2/cuenta",
    },
)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _direct_key(first_id: int, second_id: int) -> str:
    return ":".join(str(value) for value in sorted((int(first_id), int(second_id))))


def _welcome_name(user: User) -> str:
    return (user.display_name or user.first_name or "jugador").strip() or "jugador"


def ensure_new_account_welcome(session: Session, user: User) -> dict[str, int]:
    """Crea la conversacion y los avisos iniciales. Idempotente.

    No toca una conversacion existente con la cuenta oficial: si ya hay una,
    se deja tal cual. Las notificaciones usan ``dedupe_key`` para que un
    reintento no las duplique.
    """
    if user.id is None:
        session.flush()

    official = ensure_official_account(session, commit=False)
    if int(official.id) == int(user.id):
        return {"messages": 0, "notifications": 0, "conversation_id": 0}

    now = _utcnow()
    key = _direct_key(official.id, user.id)
    conversation = session.execute(
        select(Conversation).where(Conversation.direct_key == key)
    ).scalar_one_or_none()

    created_messages = 0
    if conversation is None:
        conversation = Conversation(direct_key=key, created_at=now, updated_at=now)
        session.add(conversation)
        session.flush()
        session.add_all(
            [
                ConversationParticipant(
                    conversation_id=conversation.id, user_id=official.id
                ),
                ConversationParticipant(
                    conversation_id=conversation.id, user_id=user.id
                ),
            ]
        )
        name = _welcome_name(user)
        for index, template in enumerate(WELCOME_MESSAGES):
            session.add(
                ChatMessage(
                    conversation_id=conversation.id,
                    sender_id=official.id,
                    body=template.format(name=name),
                    created_at=now + dt.timedelta(seconds=index),
                )
            )
            created_messages += 1
        conversation.updated_at = now + dt.timedelta(seconds=len(WELCOME_MESSAGES) - 1)
        session.flush()

    created_notifications = 0
    name = _welcome_name(user)
    for item in WELCOME_NOTIFICATIONS:
        dedupe_key = f"welcome:{user.id}:{item['key']}"
        exists = session.execute(
            select(AppNotification.id).where(
                AppNotification.user_id == int(user.id),
                AppNotification.dedupe_key == dedupe_key,
            )
        ).scalar_one_or_none()
        if exists is not None:
            continue
        session.add(
            AppNotification(
                user_id=int(user.id),
                kind="bienvenida",
                title=item["title"],
                body=item["body"].format(name=name),
                link=item["link"],
                actor_id=official.id,
                dedupe_key=dedupe_key,
            )
        )
        created_notifications += 1
    session.flush()

    return {
        "messages": created_messages,
        "notifications": created_notifications,
        "conversation_id": int(conversation.id),
    }


__all__ = ["WELCOME_MESSAGES", "WELCOME_NOTIFICATIONS", "ensure_new_account_welcome"]
