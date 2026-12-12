"""Pydantic request/response schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from .domain import MAX_LIKES_PER_REQUEST


class LikeRequestIn(BaseModel):
    uid: str | int = Field(..., description="UID numerico de Free Fire.")
    region: str = Field(..., description="Codigo de region, p.ej. BR, SAC, US, NA.")
    amount: int = Field(
        0,
        ge=0,
        le=MAX_LIKES_PER_REQUEST,
        description="Cantidad solicitada.",
    )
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
    provider_request_id: str = ""
    reported_likes: int | None = None
    evidence_kind: str = "none"
    provenance: str = ""
    http_status: int | None
    latency_ms: int | None
    error_code: str
    error_message: str
    response_excerpt: str
    actor: str = ""
    is_confirmed: bool
    reported_matches_measurement: bool | None = None
    created_at: str | None
    updated_at: str | None

    @model_validator(mode="after")
    def _derive_claim_comparison(self) -> "LikeRequestOut":
        """Compare the provider's claim with our own measurement.

        ``reported_matches_measurement`` stays ``None`` unless both a claim and
        a measured delta exist, so "no data" is never silently rendered as
        "the provider told the truth".
        """
        if self.reported_likes is None or self.likes_added is None:
            self.reported_matches_measurement = None
        else:
            self.reported_matches_measurement = (
                self.reported_likes == self.likes_added
            )
        return self


class SubmitResponse(BaseModel):
    accepted: bool
    rejection_code: str = ""
    rejection_message: str = ""
    request: LikeRequestOut
    #: Ordered, secret-free trace of this operation (see ``app.event_trace``).
    trace: list[dict] = Field(default_factory=list)
    #: Where the data came from: ``sample`` / ``cache`` / ``sandbox`` / ``real``.
    #: Lets a client tell a simulated run from a real one without guessing.
    provenance: str = ""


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


class TierProviderOut(BaseModel):
    """Vista de un proveedor Tier A/B/C leida de ``config/providers.yaml``."""

    name: str
    tier: str
    enabled: bool
    authorized: bool
    authorization_reference: str
    ready: bool
    missing: list[str]
    transport: str
    regions: list[str]
    limite_dia: int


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
    credit: dict[str, FieldOut] = {}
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
    #: Machine-readable reason when ``status`` is not a success. ``None`` on a
    #: usable profile. Distinguishes a refused credential from a rate limit from
    #: a timeout, which ``status`` alone cannot.
    error_code: str | None = None
    #: One-field answer to "is this a real player, a sample, or nothing?":
    #: ``real_verificado`` | ``simulado`` | ``no_disponible``. A client should not
    #: have to combine ``is_real_data`` and ``source`` to work this out.
    data_status: str = "no_disponible"
    #: True when the region could not be pinned to a single code. The client
    #: must ask the operator to choose instead of guessing.
    region_ambiguous: bool = False
    candidate_regions: list[str] = []
    #: The region code the caller asked for, when one was supplied. Kept apart
    #: from ``region`` (what the service reported) so a mismatch is visible.
    requested_region: str | None = None
    #: True only when both regions are known and disagree. The client must show
    #: a notice; it must never silently prefer one over the other.
    region_mismatch: bool = False
    profile: ProfileFullOut | None = None


class PublicProfileResponse(ProfileResponseOut):
    """Response of the unauthenticated profile lookup.

    Extends :class:`ProfileResponseOut` with an explicit ``region_status`` so the
    public page can label the region as evidence-backed rather than guessed.
    Subclassing keeps the private ``/api/profile`` contract untouched.

    ``region_status`` is one of:

    * ``confirmada``  — a resolver returned a single code for this UID;
    * ``declarada``   — the caller supplied the region; it was not verified;
    * ``ambigua``     — a cluster matched but holds several codes;
    * ``desconocida`` — no evidence either way. Never rendered as a region.
    """

    region_status: str = "desconocida"
    #: Human-readable explanation of where the region answer came from.
    region_note: str = ""
    #: ISO-8601 UTC instant the profile was consulted. Lets the page show when
    #: the data was read instead of implying it is live.
    consulted_at: str | None = None
    #: Short label of the data origin (e.g. ``offline-sample``, ``remote-http``)
    #: so a client can state the provenance without decoding ``source``.
    data_origin: str = ""


# --------------------------------------------------------------------------- #
# UID scanner (M69)
# --------------------------------------------------------------------------- #
class ScanEquippedItemOut(BaseModel):
    """One equipped item in a scan result."""

    slot: str
    item_id: str
    name: str | None = None
    category: str | None = None
    rarity: str | None = None
    catalog_known: bool = False
    image_url: str | None = None


class ProfileScanOut(BaseModel):
    """Flat, read-only view of one Free Fire UID.

    Designed for the premium client: the fields it needs in one place, and every
    "unknown" explicit. A client must render ``region=null`` as "unknown" and
    must not present a payload whose ``data_status`` is ``simulado`` as a real
    player.
    """

    uid: str
    region: str | None = None
    region_status: str = "desconocida"
    region_note: str = ""
    candidate_regions: list[str] = []
    found: bool = False
    #: ``real_verificado`` | ``simulado`` | ``no_disponible``.
    data_status: str = "no_disponible"
    nickname: str | None = None
    level: int | None = None
    likes: int | None = None
    #: BR/CS rank codes for the premium card. Absent key = the source did not
    #: answer; the value ``oculto`` = the player hides that rank. Never ``0``.
    ranks: dict[str, str] = {}
    equipped: list[ScanEquippedItemOut] = []
    sections: dict[str, str] = {}
    source: str = ""
    is_real_data: bool = False
    detail: str = ""
    error_code: str | None = None
    cache: dict = {}
    consulted_at: str | None = None


class SandboxDispatchIn(BaseModel):
    """Input for a controlled sandbox dispatch (M69).

    Strict: unknown fields are rejected. The target URL is supplied by the
    operator because the sandbox host is not a documented provider endpoint —
    it is an operator-designated lab destination, and it must appear in
    ``LIKES999_SANDBOX_ALLOWED_HOSTS``.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    uid: str = Field(..., min_length=1, max_length=32, description="UID numerico de Free Fire.")
    region: str = Field(..., min_length=2, max_length=8, description="BR | SAC | US | NA")
    amount: int = Field(
        1,
        ge=0,
        le=MAX_LIKES_PER_REQUEST,
        description="Likes a solicitar al sandbox.",
    )
    url: str = Field(
        "", max_length=2048, description="URL del sandbox autorizado (debe estar en la lista blanca)."
    )
    idempotency_key: str = Field(
        "", max_length=64, description="Clave de idempotencia opcional."
    )


class SandboxDispatchOut(BaseModel):
    """Result of a controlled sandbox dispatch.

    ``accepted`` is the sandbox's acknowledgement, never proof that likes were
    added. ``confirmed`` is always ``false`` on this path: a single request
    cannot confirm a delivery, and this endpoint never claims one.
    """

    outcome: str
    accepted: bool = False
    confirmed: bool = False
    uid: str
    region: str
    requested_amount: int = 0
    http_status: int | None = None
    latency_ms: int | None = None
    error_code: str = ""
    error_message: str = ""
    request_id: str = ""
    reported_likes: int | None = None
    uncertain: bool = False
    dry_run: bool = True
    target_host: str = ""
    consulted_at: str | None = None
    raw: dict = {}


class SandboxStatusOut(BaseModel):
    """Read-only view of the sandbox policy. Never reveals the transport."""

    enabled: bool
    dry_run: bool
    allowed_hosts: list[str]
    allow_private_hosts: bool
    transport_configured: bool
    ready_for_controlled_dispatch: bool
    blocking_reason: str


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
    #: Requests whose outcome is unknown (transport failure / post-dispatch 5xx).
    #: Kept apart from ``failed_requests`` because an uncertain operation may
    #: have been delivered; counting it as a failure would misstate reality.
    uncertain_requests: int = 0
    confirmed_likes_total: int
    avg_latency_ms: float | None


class HealthOut(BaseModel):
    status: str
    app: str
    version: str
    revision: str
    provider: str
    dry_run: bool
    database: str


class ApiClientIn(BaseModel):
    name: str = Field(..., min_length=3, max_length=64)
    role: str = Field("operator", description="viewer | operator | admin")
    #: M65: optional license on creation. Empty values fall back to the
    #: configured policy (plan ``VIP_ANUAL_2026``, 100 credits/day, no expiry).
    plan_tier: str = Field("", max_length=32)
    daily_limit: int = Field(0, ge=0, le=1_000_000)
    #: Days of license counted from now. 0 means "no expiry set".
    license_days: int = Field(0, ge=0, le=3650)


class LicenseOrderIn(BaseModel):
    """M65 order request. Strict: unknown fields are rejected.

    ``model_config`` forbids extra keys so a caller cannot smuggle a
    ``client_id``, ``plan_tier`` or ``daily_limit`` into the body and expect the
    server to honour it: those always come from the authenticated context.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    uid: str = Field(..., min_length=1, max_length=32, description="UID numerico de Free Fire.")
    region: str = Field(..., min_length=2, max_length=8, description="BR | SAC | US | NA")
    amount: int = Field(..., gt=0, le=1000, description="Creditos solicitados (positivo).")
    idempotency_key: str = Field(
        "", max_length=64, description="Clave de idempotencia opcional; misma clave = misma orden."
    )


class LicenseOrderOut(BaseModel):
    """Response contract for an admitted (simulated) order.

    ``simulated`` and ``confirmed`` are mandatory and always ``true``/``false``
    for this engine: an accepted order is not a delivered like.
    """

    accepted: bool
    order_id: int | None = None
    task_id: str = ""
    event_id: str = ""
    code: str = ""
    message: str = ""
    reserved_today: int = 0
    replayed: bool = False
    simulated: bool = True
    confirmed: bool = False
    created_at: str | None = None


class SendLikesOut(BaseModel):
    """Contrato de ``POST /api/v1/send-likes`` para clientes externos.

    ``simulated`` y ``confirmed`` son obligatorios y viajan **siempre**: el
    consumidor de la API no puede confundir una orden aceptada con una entrega.
    ``remaining_today`` es la cuota que queda tras la reserva, para que el
    vendedor pueda gobernar su propio trafico sin sondear otro endpoint.
    """

    accepted: bool
    order_id: int | None = None
    task_id: str = ""
    event_id: str = ""
    code: str = ""
    message: str = ""
    reserved_today: int = 0
    remaining_today: int = 0
    daily_limit: int = 0
    replayed: bool = False
    simulated: bool = True
    confirmed: bool = False
    created_at: str | None = None


class LicenseOut(BaseModel):
    """Read-only license view for a client. No secrets."""

    client_id: int
    client_name: str
    plan_tier: str
    status: str
    expires_at: str
    daily_limit: int
    reserved_today: int
    remaining_today: int
    quota_day: str


class LicenseRenewIn(BaseModel):
    """Explicit, authorized renewal. Never triggered by authentication."""

    model_config = ConfigDict(extra="forbid")

    days: int = Field(365, gt=0, le=3650)
    #: Whether to start from the current expiry (extend) or from now (reset).
    extend: bool = True


class ApiClientOut(BaseModel):
    """Public view of a client. Never includes the key or its hash.

    M65 adds the license fields. ``likes_reserved_today`` is quota consumed by
    accepted orders today; it is **not** a count of delivered likes.
    """

    id: int
    name: str
    role: str
    key_prefix: str
    active: bool
    created_at: str | None
    last_used_at: str | None
    revoked_at: str | None
    plan_tier: str = ""
    license_status: str = "active"
    daily_limit: int = 0
    likes_reserved_today: int = 0
    quota_day: str = ""
    expires_at: str | None = None
    updated_at: str | None = None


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
    amount: int = Field(..., ge=1, le=MAX_LIKES_PER_REQUEST)
    region: str = Field("", description="Opcional; si se indica, se comprueba.")
    package_code: str = Field("", max_length=64)


class AccountVerificationIn(BaseModel):
    """Otorga o retira la insignia de cuenta oficial a una cuenta de la web.

    No es autoservicio: solo un operador con rol admin llega a este esquema. La
    insignia no se hereda ni se activa por ninguna otra accion.
    """

    user_id: int = Field(..., ge=1, description="Id de la cuenta en ``users``.")
    verified: StrictBool = Field(True, description="True otorga, False retira.")


class GatewayEstimateOut(BaseModel):
    provider: str
    cost: dict
    region_check: dict
    dispatch_check: dict
    can_confirm: dict
    note: str
