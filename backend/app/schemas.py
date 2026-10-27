"""Pydantic request/response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field, StrictBool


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


# --------------------------------------------------------------------------- #
# Profile (Phase GALAXY)
# --------------------------------------------------------------------------- #
class ProfileRequestIn(BaseModel):
    """Input for a full profile lookup.

    ``region`` is optional but most documented services *require* it, so when it
    is absent the result is an explicit "region required" outcome rather than a
    guess.
    """

    uid: str | int = Field(..., description="UID numerico de Free Fire.")
    region: str | None = Field(
        None, description="Codigo de region. Obligatorio en fuentes que no la detectan."
    )


class FieldOut(BaseModel):
    """A profile value plus whether we actually know it."""

    value: object | None = None
    status: str
    note: str = ""


class EquippedItemOut(BaseModel):
    slot: str
    item_id: str
    name: str | None = None
    category: str | None = None
    rarity: str | None = None
    icon: str | None = None
    image_status: str = "desconocida"
    catalog_known: bool = False
    #: Catalog reference image URL, when the id is known. ``None`` means the
    #: client must render the fallback icon.
    image_url: str | None = None


class ProfileFullOut(BaseModel):
    """Normalized profile. Every section reports its own status."""

    uid: str
    source: str
    fetched_at: str | None = None
    basic: dict[str, FieldOut]
    social: dict[str, FieldOut]
    ranks: dict[str, FieldOut]
    cosmetics: dict[str, FieldOut]
    clan: dict[str, FieldOut]
    pet: dict[str, FieldOut]
    equipped: list[EquippedItemOut]
    sections: dict[str, str]


class ProfileResponseOut(BaseModel):
    """Result of a profile lookup.

    ``status`` is one of: completa, parcial, no_encontrado, no_consultado,
    error. ``is_real_data`` is ``False`` when the active source returns sample
    data — a client must not present sample data as a real player's profile.
    """

    uid: str
    status: str
    region: str | None = None
    detail: str
    http_status: int | None = None
    latency_ms: int | None = None
    is_real_data: bool
    source: str
    cache: dict = {}
    #: True when the region could not be pinned to a single code. The client
    #: must ask the operator to choose instead of guessing.
    region_ambiguous: bool = False
    candidate_regions: list[str] = []
    profile: ProfileFullOut | None = None


class CatalogItemOut(BaseModel):
    """A catalog item. ``name``/``category``/``rarity`` are ``None`` when the
    catalog does not know the id — distinct from an empty string, which would
    imply the field exists but is blank.
    """

    item_id: str
    name: str | None = None
    category: str | None = None
    collection_type: str = ""
    rarity: str | None = None
    slot: str = ""
    icon: str = ""
    image_url: str | None = None
    image_status: str = ""
    fallback_icon: str = "fallback"
    source: str = ""
    known: bool = True


class CatalogSearchOut(BaseModel):
    items: list[CatalogItemOut]
    total: int
    limit: int
    offset: int
    query: str = ""
    available: bool


class CatalogStatsOut(BaseModel):
    available: bool
    version: str = ""
    item_count: int = 0
    sources: dict[str, int] = {}
    categories: dict[str, int] = {}
    slots: dict[str, int] = {}
    content_sha256: str = ""
    loaded_from: str = ""
    problems: list[str] = []
    icon_cdn_template: str = ""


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


# --------------------------------------------------------------------------- #
# Discord bot interface
# --------------------------------------------------------------------------- #
class DiscordMessageIn(BaseModel):
    """One incoming Discord message to dry-run as a bot command."""

    message: str = Field(..., max_length=200, description="Texto, p.ej. '<@123> /like 123456789'.")


class DiscordSimulateOut(BaseModel):
    """The reply the Discord bot would post, plus the parsed decision.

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


class ResultCardIn(BaseModel):
    """Input for rendering a before/after result card.

    Every counter is optional on purpose: a value that was not measured must
    arrive as ``None`` so the card prints "no medido" instead of a zero.
    """

    uid: str = Field(..., max_length=32)
    region: str | None = None
    status: str = ""
    provider: str = ""
    nickname: str | None = None
    likes_before: int | None = None
    likes_after: int | None = None
    likes_added: int | None = None
    verification_outcome: str = ""
    quota_used: int | None = None
    quota_limit: int | None = None
    attempted_at: str = ""
    error_code: str = ""
    error_message: str = ""


class ResultCardOut(BaseModel):
    """The rendered card plus the decision that drove it."""

    card: str
    confirmed: bool
    uid: str
    status: str = ""
    likes_before: int | None = None
    likes_after: int | None = None
    likes_added: int | None = None


# --------------------------------------------------------------------------- #
# FOLLOWER LAB
# --------------------------------------------------------------------------- #
class FollowerIn(BaseModel):
    """Registration of a voluntary participant.

    ``consent`` must be an explicit ``true``. There is no default: a client
    that forgets it gets a 4xx rather than an accidental registration.
    """

    uid: str | int = Field(..., description="UID publico de Free Fire.")
    region: str = Field(..., description="Region declarada por el participante.")
    #: ``StrictBool`` on purpose: ``"yes"``, ``1`` and ``"true"`` must not be
    #: coerced to True. Consent has to be the boolean literal, or it is absent.
    consent: StrictBool = Field(False, description="Debe ser true; no hay valor por defecto.")
    nickname: str = Field("", max_length=64, description="Opcional. No es dato personal obligatorio.")
    consent_reference: str = Field("", max_length=64)


class FollowerOut(BaseModel):
    id: int
    uid: str
    declared_region: str
    verified_region: str
    nickname: str
    validation_state: str
    validation_detail: str
    state: str
    consent_given: bool
    consent_at: str | None
    last_likes: int | None
    last_likes_source: str
    last_observed_at: str | None
    created_at: str | None
    updated_at: str | None


class FollowerPageOut(BaseModel):
    items: list[FollowerOut]
    total: int
    page: int
    page_size: int
    pages: int


class FollowerStateIn(BaseModel):
    state: str = Field(..., description="active | paused")


class FollowerEventOut(BaseModel):
    id: int
    follower_id: int
    kind: str
    detail: str
    created_at: str | None


class FollowerStatsOut(BaseModel):
    active: int
    paused: int
    deleted: int
    allowed_regions: list[str]


class FollowerPurgeOut(BaseModel):
    """Result of a retention purge over withdrawn records."""

    purged: int
    retention_days: int


# --------------------------------------------------------------------------- #
# LIKE VERIFICATION ENGINE
# --------------------------------------------------------------------------- #
class ObservationIn(BaseModel):
    """One counter reading submitted for storage.

    ``source`` must be one of the known sources. A reading attributed to the
    dispatching provider is stored but can never confirm a delivery.
    """

    uid: str | int
    region: str = ""
    likes: int = Field(..., ge=0, le=100_000_000)
    source: str = Field(..., description="profile_read | provider_dispatch | manual | simulated")
    source_detail: str = Field("", max_length=128)
    request_id: int | None = None
    partial: bool = False


class ObservationOut(BaseModel):
    id: int
    uid: str
    region: str
    likes: int
    source: str
    source_detail: str
    request_id: int | None
    validity: str
    notes: str
    observed_at: str | None
    created_at: str | None


class VerificationRequestIn(BaseModel):
    uid: str | int
    before_id: int | None = None
    after_id: int | None = None


class VerificationResultOut(BaseModel):
    verdict: str
    confirmed: bool
    delta: int | None
    before: dict | None = None
    after: dict | None = None
    reasons: list[str]


class VerificationPolicyOut(BaseModel):
    policy: dict
    independent_sources: list[str]
    duplicate_window_seconds: int
    note: str


# --------------------------------------------------------------------------- #
# PROVIDER GATEWAY
# --------------------------------------------------------------------------- #
class GatewayEstimateIn(BaseModel):
    amount: int = Field(..., ge=1, le=1000)
    region: str = Field("", description="Opcional; si se indica, se comprueba.")
    package_code: str = Field("", max_length=64)


class GatewayEstimateOut(BaseModel):
    provider: str
    cost: dict
    region_check: dict
    dispatch_check: dict
    can_confirm: dict
    note: str
