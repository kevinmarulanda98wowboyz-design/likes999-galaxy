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
