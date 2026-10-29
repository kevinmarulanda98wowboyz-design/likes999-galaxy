"""M66 — Modelos Pydantic de los eventos entrantes del webhook de WhatsApp.

Se modela **solo** lo que el bot necesita (mensajes de texto). Todo lo demas se
ignora de forma explicita. ``extra="ignore"`` es deliberado: Meta anade campos
con el tiempo y rechazar por un campo nuevo romperia la integracion; lo que si
se valida con rigor es la forma de los campos que usamos.

Ningun modelo guarda el texto del mensaje ni el numero completo mas alla de lo
necesario para responder; el numero se normaliza aparte (ver ``identity.py``).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class WhatsappText(BaseModel):
    """Cuerpo de un mensaje de texto."""

    model_config = ConfigDict(extra="ignore")

    body: str = Field("", max_length=4096)


class WhatsappMessage(BaseModel):
    """Un mensaje entrante. Solo se procesan los de ``type == "text"``."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    #: Id del mensaje asignado por el proveedor. Es el identificador fiable del
    #: evento y la base de la idempotencia.
    id: str = Field(..., max_length=160)
    from_: str = Field("", alias="from", max_length=32)
    type: str = Field("", max_length=32)
    text: WhatsappText | None = None


class WhatsappMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    phone_number_id: str = Field("", max_length=64)
    display_phone_number: str = Field("", max_length=32)


class WhatsappValue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    messaging_product: str = Field("", max_length=32)
    metadata: WhatsappMetadata | None = None
    messages: list[WhatsappMessage] = Field(default_factory=list)


class WhatsappChange(BaseModel):
    model_config = ConfigDict(extra="ignore")

    field: str = Field("", max_length=64)
    value: WhatsappValue | None = None


class WhatsappEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field("", max_length=64)
    changes: list[WhatsappChange] = Field(default_factory=list)


class WhatsappWebhookIn(BaseModel):
    """Evento completo de Meta Cloud API. La estructura se valida, no se asume."""

    model_config = ConfigDict(extra="ignore")

    object: str = Field("", max_length=32)
    entry: list[WhatsappEntry] = Field(default_factory=list)


class WhatsappWebhookOut(BaseModel):
    """Respuesta del POST. Nunca incluye secretos ni el texto del mensaje."""

    received: int = 0
    processed: int = 0
    duplicated: int = 0
    rejected: int = 0
    simulated: bool = True
    confirmed: bool = False


class WhatsappIdentityIn(BaseModel):
    """Vinculacion de un numero a un cliente (solo administradores)."""

    model_config = ConfigDict(extra="forbid")

    wa_number: str = Field(..., min_length=6, max_length=32)
    client_id: int = Field(..., ge=1)


class WhatsappIdentityOut(BaseModel):
    """Vista de una vinculacion. No expone el numero completo en logs."""

    id: int
    wa_number: str
    client_id: int
    active: bool
    created_at: str | None = None
    revoked_at: str | None = None
