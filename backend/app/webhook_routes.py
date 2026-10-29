"""M63 — Router de webhooks B2B.

Expone la gestion de suscripciones y el historial de entregas. Toda ruta de datos
exige autenticacion por clave de API; crear y revocar suscripciones exige rol de
operador. El secreto de firma se devuelve **una sola vez**, en la creacion, y
nunca mas: el listado lo redacta.

Con ``LIKES999_WEBHOOKS_ENABLED=false`` (por defecto) las entregas se registran
como ``omitida_deshabilitado`` y no se abre ninguna conexion de salida.
"""

from __future__ import annotations

import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from .config import settings
from .domain import Role
from .security import require_client, require_role
from .webhooks import (
    EVENTS,
    WebhookDispatcher,
    WebhookError,
    WebhookStore,
)

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


# --------------------------------------------------------------------------- #
# Esquemas
# --------------------------------------------------------------------------- #


class SubscriptionIn(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    #: Eventos a los que se suscribe. Vacio = todos.
    events: list[str] = Field(default_factory=list)


class SubscriptionOut(BaseModel):
    id: str
    url: str
    events: list[str]
    active: bool
    created_at: str


class SubscriptionCreated(SubscriptionOut):
    #: Se muestra solo en la respuesta de creacion. Guardelo el cliente.
    secret: str


class DeliveryOut(BaseModel):
    id: str
    subscription_id: str
    event: str
    event_id: str
    status: str
    attempts: int
    response_code: int | None
    error: str
    created_at: str
    delivered_at: str | None


class TestEventIn(BaseModel):
    #: Evento a enviar de prueba. Debe ser uno de los declarados.
    event: str = "order.completed"


# --------------------------------------------------------------------------- #
# Dependencia: un almacen por proceso, perezoso
# --------------------------------------------------------------------------- #

_STORE: WebhookStore | None = None


def _default_db_path() -> str:
    if settings.webhooks_db_path:
        return settings.webhooks_db_path
    # Junto a la base principal, con sufijo propio.
    base = settings.database_url
    if base.startswith("sqlite:///"):
        raw = base[len("sqlite:///"):]
        folder = os.path.dirname(raw) or "."
        return os.path.join(folder, "webhooks.db")
    return "./webhooks.db"


def get_store() -> WebhookStore:
    global _STORE
    if _STORE is None:
        _STORE = WebhookStore(_default_db_path())
    return _STORE


def get_dispatcher(store: WebhookStore = Depends(get_store)) -> WebhookDispatcher:
    return WebhookDispatcher(
        store,
        enabled=settings.webhooks_enabled,
        timeout=settings.webhook_timeout_seconds,
        max_attempts=settings.webhook_max_attempts,
    )


# --------------------------------------------------------------------------- #
# Rutas
# --------------------------------------------------------------------------- #


@router.get("/events", response_model=list[str])
def list_events(_client=Depends(require_client)) -> list[str]:
    """Eventos que un cliente puede suscribir."""
    return list(EVENTS)


@router.post("/subscriptions", response_model=SubscriptionCreated, status_code=status.HTTP_201_CREATED)
def create_subscription(
    body: SubscriptionIn,
    client=Depends(require_role(Role.OPERATOR)),
    store: WebhookStore = Depends(get_store),
) -> SubscriptionCreated:
    secret = secrets.token_urlsafe(32)
    try:
        sub = store.create_subscription(
            client_id=client.id, url=body.url, secret=secret, events=body.events
        )
    except WebhookError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return SubscriptionCreated(
        id=sub.id, url=sub.url, events=list(sub.events), active=sub.active,
        created_at=sub.created_at, secret=secret,
    )


@router.get("/subscriptions", response_model=list[SubscriptionOut])
def list_subscriptions(
    client=Depends(require_client), store: WebhookStore = Depends(get_store)
) -> list[SubscriptionOut]:
    return [
        SubscriptionOut(
            id=s.id, url=s.url, events=list(s.events), active=s.active, created_at=s.created_at
        )
        for s in store.list_subscriptions(client.id)
    ]


@router.delete("/subscriptions/{subscription_id}")
def deactivate_subscription(
    subscription_id: str,
    client=Depends(require_role(Role.OPERATOR)),
    store: WebhookStore = Depends(get_store),
) -> dict:
    owned = {s.id for s in store.list_subscriptions(client.id)}
    if subscription_id not in owned:
        # No se filtra si existe o no: 404 uniforme.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suscripcion no encontrada.")
    store.deactivate(subscription_id)
    return {"id": subscription_id, "active": False}


@router.get("/deliveries", response_model=list[DeliveryOut])
def list_deliveries(
    client=Depends(require_client), store: WebhookStore = Depends(get_store)
) -> list[DeliveryOut]:
    owned = {s.id for s in store.list_subscriptions(client.id)}
    return [
        DeliveryOut(
            id=d.id, subscription_id=d.subscription_id, event=d.event, event_id=d.event_id,
            status=d.status, attempts=d.attempts, response_code=d.response_code,
            error=d.error, created_at=d.created_at, delivered_at=d.delivered_at,
        )
        for d in store.list_deliveries()
        if d.subscription_id in owned
    ]


@router.post("/test")
def send_test_event(
    body: TestEventIn,
    client=Depends(require_role(Role.OPERATOR)),
    dispatcher: WebhookDispatcher = Depends(get_dispatcher),
) -> dict:
    """Envia un evento de prueba a las suscripciones del cliente.

    Nunca confirma likes: el payload declara ``confirmed=false`` y el estado es
    de simulacion. Con los webhooks deshabilitados, no se abre red.
    """
    if body.event not in EVENTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Evento desconocido. Use uno de: {', '.join(EVENTS)}.",
        )
    from .webhooks import build_payload

    payload = build_payload(
        body.event, order_id="test_2026_001", status="simulated_success", confirmed=False
    )
    outcome = dispatcher.deliver(body.event, payload, client_id=client.id)
    return {"enabled": settings.webhooks_enabled, **outcome.to_dict()}
