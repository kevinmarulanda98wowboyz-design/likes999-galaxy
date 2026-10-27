"""Pydantic request/response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class LikeRequestIn(BaseModel):
    uid: str | int = Field(..., description="UID numerico de Free Fire.")
    region: str = Field(..., description="Codigo de region, p.ej. BR, SAC, US, NA.")
    amount: int = Field(0, ge=0, le=1000, description="Cantidad solicitada.")
    #: Optional client-supplied key to make retries idempotent.
    idempotency_key: str = Field("", max_length=64)


class LikeRequestOut(BaseModel):
    id: int
    uid: str
    region: str
    status: str
    provider: str
    provider_version: str
    source: str
    requested_amount: int
    likes_before: int | None
    likes_after: int | None
    likes_added: int | None
    provider_outcome: str
    verification_outcome: str
    http_status: int | None
    latency_ms: int | None
    error_code: str
    error_message: str
    response_excerpt: str
    actor: str = ""
    is_confirmed: bool
    created_at: str | None
    updated_at: str | None


class SubmitResponse(BaseModel):
    accepted: bool
    rejection_code: str = ""
    rejection_message: str = ""
    request: LikeRequestOut


class AuditEventOut(BaseModel):
    id: int
    request_id: int
    from_status: str
    to_status: str
    detail: str
    created_at: str | None


class ProviderOut(BaseModel):
    key: str
    display_name: str
    version: str
    supports_reading: bool
    supports_dispatch: bool
    regions: list[str]
    performs_real_side_effects: bool = False
    authorized: bool = False
    authorization_reference: str = ""
    requires_player_password: bool = False


class ResolveRequestIn(BaseModel):
    """The only input the end user is meant to provide: a UID."""

    uid: str | int = Field(..., description="UID numerico de Free Fire.")


class ProfileOut(BaseModel):
    """Result of resolving a UID to a profile and region.

    ``status`` is one of: resuelta, ambigua, indeterminada, no_encontrado,
    uid_invalido, error. ``region`` is only set when the answer is a single
    confirmed code; otherwise it is null and ``candidate_regions`` lists the
    possibilities. Clients must render ``region=null`` as "unknown", never as a
    default region.
    """

    uid: str
    status: str
    nickname: str | None = None
    region: str | None = None
    likes: int | None = None
    source: str
    candidate_regions: list[str]
    detail: str
    likes_verified: bool
    resolver: str


class ResolveResponse(BaseModel):
    resolved: bool
    profile: ProfileOut


class WhatsappMessageIn(BaseModel):
    """One incoming chat message to dry-run as a bot command."""

    message: str = Field(..., max_length=200, description="Texto del mensaje, p.ej. '/like 123456789'.")


class WhatsappSimulateOut(BaseModel):
    """The reply the bot would post, plus the parsed decision, for inspection.

    ``would_dispatch`` is always ``False`` today: no authorized provider exists.
    """

    reply: str
    action: str
    uid: str = ""
    region: str | None = None
    region_status: str = ""
    candidate_regions: list[str] = []
    would_dispatch: bool = False
    rejection_code: str = ""


class MetricsOut(BaseModel):
    total_requests: int
    by_status: dict[str, int]
    confirmed_requests: int
    unconfirmed_requests: int
    rejected_requests: int
    failed_requests: int
    confirmed_likes_total: int
    avg_latency_ms: float | None


class HealthOut(BaseModel):
    status: str
    app: str
    version: str
    provider: str
    dry_run: bool
    database: str


class ApiClientIn(BaseModel):
    name: str = Field(..., min_length=3, max_length=64)
    role: str = Field("operator", description="viewer | operator | admin")


class ApiClientOut(BaseModel):
    """Public view of a client. Never includes the key or its hash."""

    id: int
    name: str
    role: str
    key_prefix: str
    active: bool
    created_at: str | None
    last_used_at: str | None
    revoked_at: str | None


class ApiClientCreated(BaseModel):
    """Returned exactly once, at creation time, with the plaintext key."""

    client: ApiClientOut
    api_key: str = Field(..., description="Se muestra una sola vez. No se almacena.")
