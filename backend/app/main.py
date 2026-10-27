"""FastAPI application for LIKES 999.

Exposes:
* health (public, minimal) and provider metadata (authenticated)
* like request submission (single) — requires the ``operator`` role
* request lookup and audit trail — requires the ``viewer`` role
* aggregate metrics — requires the ``viewer`` role
* client administration — requires the ``admin`` role
* an HTML admin panel protected with HTTP Basic

Authentication is mandatory on every data endpoint. Two independent schemes
exist on purpose:

* **API keys** (``X-API-Key`` or ``Authorization: Bearer``) for programmatic
  clients; only an HMAC digest is stored (see ``app/security.py``).
* **HTTP Basic** for the browser admin panel, using a PBKDF2 password hash.

No secret is ever returned to clients; provider payloads are redacted before
storage, and API keys are only echoed back once, at creation time.
"""

from __future__ import annotations

import datetime as dt
import logging

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import db as db_module
from .config import settings
from .db import ApiClient, AuditEvent, LikeRequest, get_session, init_db
from .domain import RequestSource, Role
from .galaxy import get_galaxy_service
from .providers import active_resolver, get_provider, list_providers
from .schemas import (
    ApiClientCreated,
    ApiClientIn,
    ApiClientOut,
    AuditEventOut,
    CatalogItemOut,
    CatalogSearchOut,
    CatalogStatsOut,
    DiscordMessageIn,
    DiscordSimulateOut,
    EquippedItemOut,
    FieldOut,
    FollowerEventOut,
    FollowerIn,
    FollowerOut,
    FollowerPageOut,
    FollowerPurgeOut,
    FollowerStateIn,
    FollowerStatsOut,
    GatewayEstimateIn,
    GatewayEstimateOut,
    HealthOut,
    LikeRequestIn,
    LikeRequestOut,
    MetricsOut,
    ObservationIn,
    ObservationOut,
    ProfileFullOut,
    ProfileOut,
    ProfileRequestIn,
    ProfileResponseOut,
    ProviderOut,
    ResolveRequestIn,
    VerificationPolicyOut,
    VerificationRequestIn,
    VerificationResultOut,
    ResolveResponse,
    ResultCardIn,
    ResultCardOut,
    SubmitResponse,
    WhatsappMessageIn,
    WhatsappSimulateOut,
)
from .security import (
    ensure_bootstrap_admin,
    generate_api_key,
    require_admin_credentials,
    require_client,
    require_role,
)
from .service import submit_request
from .ratelimit import check_admin_read
from .validation import ValidationError, normalize_region, normalize_uid

logger = logging.getLogger("likes999")

app = FastAPI(
    title=f"{settings.app_name} API",
    version=settings.version,
    description=(
        "Plataforma de gestion y auditoria de solicitudes de likes por UID. "
        "Todas las rutas de datos requieren autenticacion."
    ),
)


@app.on_event("startup")
def _startup() -> None:
    # Refuse to run an insecure production deployment.
    problems = settings.validate_for_environment()
    if problems:
        detail = " | ".join(problems)
        logger.error("Configuracion insegura: %s", detail)
        raise RuntimeError(f"Configuracion insegura para el entorno: {detail}")

    init_db()

    # Resolve the session factory at call time: tests rebind the engine, so a
    # module-level import would keep pointing at a stale engine.
    session = db_module.SessionLocal()
    try:
        created = ensure_bootstrap_admin(session)
        if created:
            logger.warning(
                "Cliente admin de arranque creado. Guarda la clave en un gestor de "
                "secretos; no se volvera a mostrar. Rota con POST /api/clients."
            )
    finally:
        session.close()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def admin_read_guard(
    client: ApiClient = Depends(require_role(Role.VIEWER)),
) -> ApiClient:
    """Dependency for administrative *reads*: role check plus a per-client cap.

    The role check is the primary control; the cap is a backstop against a
    low-privilege key walking the participant table a page at a time. Both are
    enforced server-side.
    """
    allowed, retry_after = check_admin_read(client.name)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "limite_lecturas",
                "message": (
                    "Demasiadas consultas administrativas. "
                    f"Reintenta en {retry_after} segundos."
                ),
            },
            headers={"Retry-After": str(retry_after)},
        )
    return client


# --------------------------------------------------------------------------- #
# Public
# --------------------------------------------------------------------------- #
@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    """Liveness probe. Reveals no secrets and no internal topology by default."""
    return HealthOut(
        status="ok",
        app=settings.app_name,
        version=settings.version,
        provider=settings.active_provider,
        dry_run=settings.dry_run,
        database=settings.database_url if settings.expose_database_dsn else "<oculto>",
    )


# --------------------------------------------------------------------------- #
# Authenticated: metadata
# --------------------------------------------------------------------------- #
@app.get("/api/providers", response_model=list[ProviderOut])
def providers(_: ApiClient = Depends(require_role(Role.VIEWER))) -> list[ProviderOut]:
    return [ProviderOut(**p.describe()) for p in list_providers()]


@app.post("/api/resolve", response_model=ResolveResponse)
def resolve_profile(
    payload: ResolveRequestIn,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> ResolveResponse:
    """Resolve a UID to a profile and region, using the active read-only resolver.

    This endpoint never sends likes and never mutates anything. It exists so a
    client can implement "type only a UID": it returns the nickname and like
    counter when known, and an explicit uncertainty status when the region
    cannot be pinned to a single code.

    Requires only the ``viewer`` role: reading a public profile is not a
    privileged operation, unlike dispatching a like request.
    """
    from .providers.profile import ProfileResult, ResolutionStatus

    try:
        uid = normalize_uid(payload.uid)
    except ValidationError as exc:
        # A malformed UID is a normal outcome for this endpoint, not a server
        # error: report it with the same status vocabulary the resolver uses.
        invalid = ProfileResult(
            uid=str(payload.uid)[:32],
            status=ResolutionStatus.UID_INVALIDO,
            source="validation",
            detail=exc.message,
        )
        return ResolveResponse(
            resolved=False,
            profile=ProfileOut(**invalid.to_dict(), resolver="validation"),
        )

    resolver = active_resolver()
    result = resolver.resolve(uid)
    return ResolveResponse(
        resolved=result.is_conclusive,
        profile=ProfileOut(**result.to_dict(), resolver=resolver.key),
    )


@app.get("/api/whoami", response_model=ApiClientOut)
def whoami(client: ApiClient = Depends(require_client)) -> ApiClientOut:
    """Return the caller's own identity (never its key)."""
    return ApiClientOut(**client.to_dict())


# --------------------------------------------------------------------------- #
# Authenticated: profile + catalog (Phase GALAXY)
# --------------------------------------------------------------------------- #
def _profile_response(
    uid: str,
    region: str,
    fetch,
    cache_info: dict,
    source,
    *,
    region_ambiguous: bool = False,
    candidate_regions: tuple[str, ...] | list[str] = (),
) -> ProfileResponseOut:
    """Shape a :class:`ProfileFetch` into the API response.

    Equipment entries are enriched with a catalog reference image URL, so the
    client can render the outfit without a second round trip. An id the catalog
    does not know keeps ``image_url = None`` and the client shows the fallback.
    """
    galaxy = get_galaxy_service()
    equipped: list[EquippedItemOut] = []
    if fetch.profile is not None:
        for item in fetch.profile.equipped:
            data = galaxy.catalog.enrich(item.item_id, slot=item.slot)
            equipped.append(
                EquippedItemOut(
                    slot=item.slot,
                    item_id=item.item_id,
                    name=item.name,
                    category=item.category,
                    rarity=item.rarity,
                    icon=item.icon,
                    image_status=item.image_status,
                    catalog_known=item.catalog_known,
                    image_url=data.get("image_url") if item.catalog_known else None,
                )
            )

    profile_out = None
    if fetch.profile is not None:
        raw = fetch.profile.to_dict()
        profile_out = ProfileFullOut(
            uid=raw["uid"],
            source=raw["source"],
            fetched_at=raw["fetched_at"],
            basic={k: FieldOut(**v) for k, v in raw["basic"].items()},
            social={k: FieldOut(**v) for k, v in raw["social"].items()},
            ranks={k: FieldOut(**v) for k, v in raw["ranks"].items()},
            cosmetics={k: FieldOut(**v) for k, v in raw["cosmetics"].items()},
            clan={k: FieldOut(**v) for k, v in raw["clan"].items()},
            pet={k: FieldOut(**v) for k, v in raw["pet"].items()},
            equipped=equipped,
            sections=raw["sections"],
        )

    return ProfileResponseOut(
        uid=fetch.uid,
        status=fetch.status.value,
        region=fetch.region or (region or None),
        detail=fetch.detail,
        http_status=fetch.http_status,
        latency_ms=fetch.latency_ms,
        # Sample data is never presented as a real player's profile.
        is_real_data=bool(source.returns_real_data),
        source=source.key,
        cache=cache_info,
        region_ambiguous=region_ambiguous,
        candidate_regions=list(candidate_regions),
        profile=profile_out,
    )


@app.post("/api/profile", response_model=ProfileResponseOut)
def get_profile(
    payload: ProfileRequestIn,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> ProfileResponseOut:
    """Fetch a normalized player profile for a UID.

    Read-only: it issues ``GET`` requests at most, never dispatches anything, and
    never sends player credentials. Every section of the response states whether
    the value is available, absent, private, or simply not queried — the client
    must not render an unknown field as a value.

    Requires the ``viewer`` role: a public profile is not privileged data.
    """
    from .providers.profile import ResolutionStatus
    from .player_profile import ProfileFetch, ProfileFetchStatus

    try:
        uid = normalize_uid(payload.uid)
    except ValidationError as exc:
        invalid = ProfileFetch(
            uid=str(payload.uid)[:32],
            status=ProfileFetchStatus.ERROR,
            detail=exc.message,
        )
        return _profile_response(
            invalid.uid, "", invalid, {"hit": False, "ttl_seconds": 0}, get_galaxy_service().source
        )

    region = ""
    if payload.region:
        try:
            region = normalize_region(payload.region)
        except ValidationError as exc:
            invalid = ProfileFetch(
                uid=uid, status=ProfileFetchStatus.ERROR, detail=exc.message
            )
            return _profile_response(
                uid, "", invalid, {"hit": False, "ttl_seconds": 0}, get_galaxy_service().source
            )

    galaxy = get_galaxy_service()

    # When the caller did not pick a region, try to resolve one. A conclusive
    # answer fills it in; an ambiguous one is left to the caller, as everywhere
    # else in this project.
    if not region:
        result = active_resolver().resolve(uid)
        if result.status is ResolutionStatus.RESUELTA and result.region:
            region = result.region
        elif result.status is ResolutionStatus.AMBIGUA:
            fetch = ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.NO_CONSULTADO,
                detail=(
                    "Region ambigua: el cluster agrupa varias regiones "
                    f"({', '.join(result.candidate_regions)}). Elige una antes de consultar."
                ),
            )
            return _profile_response(
                uid,
                "",
                fetch,
                {"hit": False, "ttl_seconds": 0},
                galaxy.source,
                region_ambiguous=True,
                candidate_regions=result.candidate_regions,
            )
        elif result.status is ResolutionStatus.NO_ENCONTRADO:
            fetch = ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.NO_ENCONTRADO,
                detail="El UID no existe en ninguna region que podamos consultar.",
            )
            return _profile_response(
                uid, "", fetch, {"hit": False, "ttl_seconds": 0}, galaxy.source
            )

    fetch, cache_info = galaxy.fetch_profile(uid, region)
    return _profile_response(uid, region, fetch, cache_info, galaxy.source)


@app.get("/api/catalog/search", response_model=CatalogSearchOut)
def catalog_search(
    _: ApiClient = Depends(require_role(Role.VIEWER)),
    q: str = Query("", description="ID (prefijo) o parte del nombre."),
    category: str = Query("", description="itemType exacto, p.ej. CLOTHES."),
    rarity: str = Query("", description="Rare exacto, p.ej. PURPLE."),
    slot: str = Query("", description="Ranura: cabeza, torso, arma..."),
    limit: int = Query(30, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> CatalogSearchOut:
    """Search the local item catalog. Returns a page plus the total match count."""
    galaxy = get_galaxy_service()
    items, total = galaxy.catalog.search(
        q, category=category, rarity=rarity, slot=slot, limit=limit, offset=offset
    )
    return CatalogSearchOut(
        items=[
            CatalogItemOut(**galaxy.catalog.enrich(i.item_id, slot=i.slot))
            for i in items
        ],
        total=total,
        limit=limit,
        offset=offset,
        query=q,
        available=galaxy.catalog.available,
    )


@app.get("/api/catalog/items/{item_id}", response_model=CatalogItemOut)
def catalog_item(
    item_id: str,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
    slot: str = Query("", description="Ranura esperada, si el llamador la conoce."),
) -> CatalogItemOut:
    """Look up one catalog item. An unknown id returns ``known=false``, not a 404.

    A 404 would force every caller to special-case it; a ``known=false`` body
    carries the fallback information the UI needs anyway.
    """
    galaxy = get_galaxy_service()
    return CatalogItemOut(**galaxy.catalog.enrich(item_id, slot=slot))


@app.get("/api/catalog/stats", response_model=CatalogStatsOut)
def catalog_stats(
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> CatalogStatsOut:
    """Catalog provenance: version, counts per slot/category and content hash."""
    from .catalog import ICON_CDN_TEMPLATE

    galaxy = get_galaxy_service()
    stats = galaxy.catalog_stats()
    return CatalogStatsOut(**stats, icon_cdn_template=ICON_CDN_TEMPLATE)


@app.post("/api/galaxy/cache/reset", response_model=dict)
def galaxy_cache_reset(
    _: ApiClient = Depends(require_role(Role.OPERATOR)),
) -> dict:
    """Drop the profile cache. Requires ``operator``: it changes service state."""
    galaxy = get_galaxy_service()
    before = galaxy.cache.describe()
    galaxy.reset_cache()
    return {"cleared": True, "before": before, "after": galaxy.cache.describe()}


@app.post("/api/whatsapp/simulate", response_model=WhatsappSimulateOut)
def whatsapp_simulate(
    payload: WhatsappMessageIn,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> WhatsappSimulateOut:
    """Dry-run a WhatsApp ``/like UID`` command and return the reply text.

    This endpoint exists so the future bot adapter can be developed and tested
    without a phone and without ever risking a real send. It performs **no**
    dispatch: it parses the message, resolves the region (read-only), plans, and
    renders the reply the bot would post. The ``would_dispatch`` flag is always
    ``False`` while no authorized provider exists.

    Requires only the ``viewer`` role: it reads and renders, it never mutates.
    """
    from .whatsapp import parse_command, plan_command, render_reply

    parsed = parse_command(payload.message)
    plan = plan_command(parsed, resolver=active_resolver(), send_enabled=False)
    return WhatsappSimulateOut(
        reply=render_reply(plan),
        action=plan.action,
        uid=plan.uid,
        region=plan.region,
        region_status=plan.region_status,
        candidate_regions=plan.candidate_regions,
        would_dispatch=plan.would_dispatch,
        rejection_code=plan.rejection_code,
    )


# --------------------------------------------------------------------------- #
# Discord bot interface (dry-run only)
# --------------------------------------------------------------------------- #
@app.post("/api/discord/simulate", response_model=DiscordSimulateOut)
def discord_simulate(
    payload: DiscordMessageIn,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> DiscordSimulateOut:
    """Dry-run a Discord ``/like UID`` message and return the reply text.

    Mirrors ``/api/whatsapp/simulate``. It performs **no** dispatch: it parses
    the message (mention and prefix aware), resolves the region read-only,
    plans, and renders the reply the bot would post. ``would_dispatch`` is
    always ``False`` while no authorized provider exists.

    Requires only the ``viewer`` role: it reads and renders, it never mutates.
    """
    from .discord_bot import (
        parse_discord_command,
        plan_discord_command,
        render_discord_reply,
    )

    parsed = parse_discord_command(payload.message)
    plan = plan_discord_command(parsed, resolver=active_resolver(), send_enabled=False)
    return DiscordSimulateOut(
        reply=render_discord_reply(plan),
        action=plan.action,
        uid=plan.uid,
        region=plan.region,
        region_status=plan.region_status,
        candidate_regions=plan.candidate_regions,
        would_dispatch=plan.would_dispatch,
        rejection_code=plan.rejection_code,
    )


@app.post("/api/discord/result-card", response_model=ResultCardOut)
def discord_result_card(
    payload: ResultCardIn,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> ResultCardOut:
    """Render a before/after result card from supplied, measured values.

    The card is a pure function of its input: it never reads a counter itself
    and never contacts a provider. ``confirmed`` is computed from the data, so
    a caller cannot make the card claim a delivery by passing a status alone:
    a confirmed status *and* a measured increase are both required.
    """
    from .discord_bot import ResultCardData, is_confirmed, render_result_card

    data = ResultCardData(
        uid=payload.uid,
        region=payload.region,
        status=payload.status,
        provider=payload.provider,
        nickname=payload.nickname,
        likes_before=payload.likes_before,
        likes_after=payload.likes_after,
        likes_added=payload.likes_added,
        verification_outcome=payload.verification_outcome,
        quota_used=payload.quota_used,
        quota_limit=payload.quota_limit,
        attempted_at=payload.attempted_at,
        error_code=payload.error_code,
        error_message=payload.error_message,
    )
    return ResultCardOut(
        card=render_result_card(data),
        confirmed=is_confirmed(data),
        uid=data.uid,
        status=data.status,
        likes_before=data.likes_before,
        likes_after=data.likes_after,
        likes_added=data.likes_added,
    )


# --------------------------------------------------------------------------- #
# Authenticated: like requests
# --------------------------------------------------------------------------- #
@app.post("/api/requests", response_model=SubmitResponse)
def create_request(
    payload: LikeRequestIn,
    request: Request,
    client: ApiClient = Depends(require_role(Role.OPERATOR)),
    session: Session = Depends(get_session),
) -> SubmitResponse:
    result = submit_request(
        session,
        uid=payload.uid,
        region=payload.region,
        amount=payload.amount,
        client_ip=_client_ip(request),
        source=RequestSource.API_CLIENT,
        actor=client.name,
        idempotency_key=payload.idempotency_key,
    )
    return SubmitResponse(
        accepted=result.accepted,
        rejection_code=result.rejection_code,
        rejection_message=result.rejection_message,
        request=LikeRequestOut(**result.request.to_dict()),
    )


@app.get("/api/requests", response_model=list[LikeRequestOut])
def list_requests(
    _: ApiClient = Depends(require_role(Role.VIEWER)),
    session: Session = Depends(get_session),
    uid: str | None = Query(None),
    region: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=500),
) -> list[LikeRequestOut]:
    stmt = select(LikeRequest).order_by(LikeRequest.id.desc()).limit(limit)
    if uid:
        stmt = stmt.where(LikeRequest.uid == uid)
    if region:
        stmt = stmt.where(LikeRequest.region == region.upper())
    if status:
        stmt = stmt.where(LikeRequest.status == status)
    rows = session.execute(stmt).scalars().all()
    return [LikeRequestOut(**r.to_dict()) for r in rows]


@app.get("/api/requests/{request_id}", response_model=LikeRequestOut)
def get_request(
    request_id: int,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
    session: Session = Depends(get_session),
) -> LikeRequestOut:
    row = session.get(LikeRequest, request_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    return LikeRequestOut(**row.to_dict())


@app.get("/api/requests/{request_id}/events", response_model=list[AuditEventOut])
def get_events(
    request_id: int,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
    session: Session = Depends(get_session),
) -> list[AuditEventOut]:
    rows = (
        session.execute(
            select(AuditEvent).where(AuditEvent.request_id == request_id).order_by(AuditEvent.id)
        )
        .scalars()
        .all()
    )
    return [AuditEventOut(**e.to_dict()) for e in rows]


@app.get("/api/metrics", response_model=MetricsOut)
def metrics(
    _: ApiClient = Depends(require_role(Role.VIEWER)),
    session: Session = Depends(get_session),
) -> MetricsOut:
    return _compute_metrics(session)


# --------------------------------------------------------------------------- #
# Authenticated: client administration (admin only)
# --------------------------------------------------------------------------- #
def _client_out(client: ApiClient) -> ApiClientOut:
    return ApiClientOut(**client.to_dict())


@app.get("/api/clients", response_model=list[ApiClientOut])
def list_clients(
    _: ApiClient = Depends(require_role(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> list[ApiClientOut]:
    rows = session.execute(select(ApiClient).order_by(ApiClient.id)).scalars().all()
    return [_client_out(c) for c in rows]


@app.post("/api/clients", response_model=ApiClientCreated, status_code=201)
def create_client(
    payload: ApiClientIn,
    _: ApiClient = Depends(require_role(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> ApiClientCreated:
    valid_roles = {r.value for r in Role}
    if payload.role not in valid_roles:
        raise HTTPException(
            status_code=422,
            detail=f"Rol invalido. Permitidos: {', '.join(sorted(valid_roles))}.",
        )
    if session.execute(
        select(ApiClient).where(ApiClient.name == payload.name)
    ).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Ya existe un cliente con ese nombre.")

    full_key, prefix, key_hash = generate_api_key()
    client = ApiClient(
        name=payload.name,
        role=payload.role,
        key_prefix=prefix,
        key_hash=key_hash,
    )
    session.add(client)
    session.commit()
    session.refresh(client)
    return ApiClientCreated(client=_client_out(client), api_key=full_key)


@app.post("/api/clients/{client_id}/revoke", response_model=ApiClientOut)
def revoke_client(
    client_id: int,
    _: ApiClient = Depends(require_role(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> ApiClientOut:
    client = session.get(ApiClient, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")
    client.active = False
    client.revoked_at = dt.datetime.now(dt.timezone.utc)
    session.commit()
    session.refresh(client)
    return _client_out(client)


# --------------------------------------------------------------------------- #
# FOLLOWER LAB (voluntary registry)
# --------------------------------------------------------------------------- #
@app.post("/api/followers", response_model=FollowerOut, status_code=201)
def create_follower(
    payload: FollowerIn,
    session: Session = Depends(get_session),
    client: ApiClient = Depends(require_role(Role.OPERATOR)),
) -> FollowerOut:
    """Register a voluntary participant.

    Requires explicit consent. The only identifier stored is the public UID;
    no password, cookie or session is ever requested or kept.
    """
    from .followers import FollowerError, register_follower

    try:
        follower = register_follower(
            session,
            uid=payload.uid,
            region=payload.region,
            consent=payload.consent,
            nickname=payload.nickname,
            consent_reference=payload.consent_reference,
            actor=client.name,
        )
    except FollowerError as exc:
        status_code = 409 if exc.code == "seguidor_duplicado" else 400
        raise HTTPException(status_code=status_code, detail={"code": exc.code, "message": exc.message})
    return FollowerOut(**follower.to_dict())


@app.get("/api/followers", response_model=FollowerPageOut)
def list_followers_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    state: str = Query("", max_length=16),
    region: str = Query("", max_length=8),
    uid: str = Query("", max_length=32),
    session: Session = Depends(get_session),
    _: ApiClient = Depends(admin_read_guard),
) -> FollowerPageOut:
    """Paginated, filterable listing. Deleted records are never returned."""
    from .followers import FollowerError, list_followers

    try:
        result = list_followers(
            session, page=page, page_size=page_size, state=state, region=region, uid=uid
        )
    except FollowerError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})
    return FollowerPageOut(**result.to_dict())


@app.get("/api/followers/stats", response_model=FollowerStatsOut)
def follower_stats(
    session: Session = Depends(get_session),
    _: ApiClient = Depends(admin_read_guard),
) -> FollowerStatsOut:
    from .followers import stats

    return FollowerStatsOut(**stats(session))


@app.post("/api/followers/purge", response_model=FollowerPurgeOut)
def purge_withdrawn_followers(
    session: Session = Depends(get_session),
    client: ApiClient = Depends(require_role(Role.ADMIN)),
) -> FollowerPurgeOut:
    """Apply the retention policy: delete withdrawn records past the window.

    Requires the ``admin`` role: this permanently removes audit rows, so it is
    the most privileged operation on the registry. Records still inside the
    retention window are left alone, as are active and paused participants.
    """
    from .followers import purge_expired_deleted

    purged = purge_expired_deleted(session)
    logger.info(
        "Purga de retencion ejecutada por %s: %d registros eliminados.",
        client.name,
        purged,
    )
    return FollowerPurgeOut(
        purged=purged, retention_days=settings.follower_retention_days
    )


@app.get("/api/followers/{follower_id}", response_model=FollowerOut)
def get_follower_endpoint(
    follower_id: int,
    session: Session = Depends(get_session),
    _: ApiClient = Depends(admin_read_guard),
) -> FollowerOut:
    from .followers import get_follower

    follower = get_follower(session, follower_id)
    if follower is None or follower.state == "deleted":
        raise HTTPException(status_code=404, detail="Seguidor no encontrado.")
    return FollowerOut(**follower.to_dict())


@app.post("/api/followers/{follower_id}/state", response_model=FollowerOut)
def set_follower_state(
    follower_id: int,
    payload: FollowerStateIn,
    session: Session = Depends(get_session),
    client: ApiClient = Depends(require_role(Role.OPERATOR)),
) -> FollowerOut:
    """Pause or resume a follower. Deletion goes through consent withdrawal."""
    from .followers import FollowerError, get_follower, set_state

    follower = get_follower(session, follower_id)
    if follower is None or follower.state == "deleted":
        raise HTTPException(status_code=404, detail="Seguidor no encontrado.")
    try:
        follower = set_state(session, follower, payload.state, actor=client.name)
    except FollowerError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})
    return FollowerOut(**follower.to_dict())


@app.delete("/api/followers/{follower_id}", response_model=FollowerOut)
def withdraw_follower_consent(
    follower_id: int,
    session: Session = Depends(get_session),
    client: ApiClient = Depends(require_role(Role.OPERATOR)),
) -> FollowerOut:
    """Withdraw consent and erase the record's data.

    Kept as a row in ``deleted`` state so the withdrawal is auditable and the
    UID can be registered again later, but every data field is cleared and the
    record disappears from all listings.
    """
    from .followers import FollowerError, get_follower, withdraw_consent

    follower = get_follower(session, follower_id)
    if follower is None or follower.state == "deleted":
        raise HTTPException(status_code=404, detail="Seguidor no encontrado.")
    try:
        follower = withdraw_consent(session, follower, actor=client.name)
    except FollowerError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})
    return FollowerOut(**follower.to_dict())


@app.post("/api/followers/{follower_id}/validate", response_model=FollowerOut)
def validate_follower_uid(
    follower_id: int,
    session: Session = Depends(get_session),
    client: ApiClient = Depends(require_role(Role.OPERATOR)),
) -> FollowerOut:
    """Attempt to validate a participant's UID against the active resolver.

    Read-only: it consults a profile resolver and records the outcome. It
    never sends likes. If the active resolver is not authoritative, the state
    stays ``pendiente`` rather than claiming the UID is valid or missing.
    """
    from .followers import get_follower, validate_uid

    follower = get_follower(session, follower_id)
    if follower is None or follower.state == "deleted":
        raise HTTPException(status_code=404, detail="Seguidor no encontrado.")
    follower = validate_uid(session, follower)
    return FollowerOut(**follower.to_dict())


@app.get("/api/followers/{follower_id}/events", response_model=list[FollowerEventOut])
def follower_events_endpoint(
    follower_id: int,
    limit: int = Query(100, ge=1, le=500),
    session: Session = Depends(get_session),
    _: ApiClient = Depends(admin_read_guard),
) -> list[FollowerEventOut]:
    from .followers import follower_events, get_follower

    follower = get_follower(session, follower_id)
    if follower is None:
        raise HTTPException(status_code=404, detail="Seguidor no encontrado.")
    # Events stay readable for a withdrawn record on purpose: they carry no
    # identifying data (no UID, no nickname), so they are the audit trail that
    # proves the withdrawal happened.
    return [FollowerEventOut(**e.to_dict()) for e in follower_events(session, follower_id, limit=limit)]


# --------------------------------------------------------------------------- #
# LIKE VERIFICATION ENGINE
# --------------------------------------------------------------------------- #
@app.post("/api/verification/observations", response_model=ObservationOut, status_code=201)
def record_observation_endpoint(
    payload: ObservationIn,
    session: Session = Depends(get_session),
    client: ApiClient = Depends(require_role(Role.OPERATOR)),
) -> ObservationOut:
    """Store a counter reading, with its provenance.

    A reading whose ``source`` is ``provider_dispatch`` is accepted and stored
    (for audit) but the comparison engine will never let it confirm a
    delivery. Unknown sources are rejected outright.
    """
    from .verification_service import VerificationError, record_observation

    try:
        uid = normalize_uid(payload.uid)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})

    try:
        row = record_observation(
            session,
            uid=uid,
            region=(payload.region or "").strip().upper()[:8],
            likes=payload.likes,
            source=payload.source,
            source_detail=payload.source_detail,
            request_id=payload.request_id,
            partial=payload.partial,
        )
    except VerificationError as exc:
        status_code = 409 if exc.code == "observacion_duplicada" else 400
        raise HTTPException(status_code=status_code, detail={"code": exc.code, "message": exc.message})
    return ObservationOut(**row.to_dict())


@app.get("/api/verification/observations", response_model=list[ObservationOut])
def observation_history_endpoint(
    uid: str = Query(..., max_length=32),
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> list[ObservationOut]:
    from .verification_service import history

    return [ObservationOut(**r.to_dict()) for r in history(session, uid=uid, limit=limit)]


@app.post("/api/verification/evaluate", response_model=VerificationResultOut)
def evaluate_verification(
    payload: VerificationRequestIn,
    session: Session = Depends(get_session),
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> VerificationResultOut:
    """Compare two stored observations and return an honest verdict.

    ``confirmed`` is true only for a measured increase between two independent
    readings. A provider's own reading yields ``inconcluso``, never
    ``confirmado``.
    """
    from .verification_service import VerificationError, evaluate_request

    try:
        uid = normalize_uid(payload.uid)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})

    try:
        result = evaluate_request(
            session, uid=uid, before_id=payload.before_id, after_id=payload.after_id
        )
    except VerificationError as exc:
        raise HTTPException(status_code=404, detail={"code": exc.code, "message": exc.message})
    data = result.to_dict()
    return VerificationResultOut(
        verdict=data["verdict"],
        confirmed=data["confirmed"],
        delta=data["delta"],
        before=data["before"],
        after=data["after"],
        reasons=data["reasons"],
    )


@app.get("/api/verification/policy", response_model=VerificationPolicyOut)
def verification_policy(
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> VerificationPolicyOut:
    from .verification_service import describe_engine

    return VerificationPolicyOut(**describe_engine())


# --------------------------------------------------------------------------- #
# PROVIDER GATEWAY (capabilities + cost, read-only)
# --------------------------------------------------------------------------- #
@app.post("/api/gateway/estimate", response_model=GatewayEstimateOut)
def gateway_estimate(
    payload: GatewayEstimateIn,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> GatewayEstimateOut:
    """Report capabilities and cost for a hypothetical request.

    Read-only: it performs no dispatch and spends nothing. It exists so a
    client can see, before anything happens, whether a region is supported, a
    price is known and a delivery could ever be confirmed.
    """
    from .providers.capabilities import Capability
    from .providers.gateway import (
        can_confirm,
        check_capability,
        check_region,
        estimate_cost,
    )

    provider = get_provider(settings.active_provider)
    caps = provider.declared_capabilities()
    cost = estimate_cost(caps, payload.amount, package_code=payload.package_code)
    region_check = (
        check_region(caps, payload.region) if payload.region else None
    )
    return GatewayEstimateOut(
        provider=provider.key,
        cost=cost.to_dict(),
        region_check=region_check.to_dict() if region_check else {"checked": False},
        dispatch_check=check_capability(
            caps, Capability.DISPATCH, what="envio de likes"
        ).to_dict(),
        can_confirm=can_confirm(caps).to_dict(),
        note=(
            "Solo lectura: no se envia nada ni se consume cuota. Un proveedor que "
            "no declara una capacidad o una region se considera no compatible."
        ),
    )


# --------------------------------------------------------------------------- #
# Metrics helper (shared by API and panel)
# --------------------------------------------------------------------------- #
def _compute_metrics(session: Session) -> MetricsOut:
    total = int(session.execute(select(func.count(LikeRequest.id))).scalar() or 0)
    status_rows = session.execute(
        select(LikeRequest.status, func.count(LikeRequest.id)).group_by(LikeRequest.status)
    ).all()
    by_status = {status: int(count) for status, count in status_rows}

    confirmed = by_status.get("confirmado", 0)
    confirmed_likes = int(
        session.execute(
            select(func.coalesce(func.sum(LikeRequest.likes_added), 0)).where(
                LikeRequest.status == "confirmado"
            )
        ).scalar()
        or 0
    )
    avg_latency = session.execute(
        select(func.avg(LikeRequest.latency_ms)).where(LikeRequest.latency_ms.isnot(None))
    ).scalar()

    return MetricsOut(
        total_requests=total,
        by_status=by_status,
        confirmed_requests=confirmed,
        unconfirmed_requests=by_status.get("no_confirmado", 0),
        rejected_requests=by_status.get("rechazado", 0),
        failed_requests=by_status.get("fallido", 0),
        confirmed_likes_total=confirmed_likes,
        avg_latency_ms=float(avg_latency) if avg_latency is not None else None,
    )


# --------------------------------------------------------------------------- #
# Admin panel (HTTP Basic)
# --------------------------------------------------------------------------- #
_ADMIN_HTML = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LIKES 999 - Panel de administracion</title>
<style>
 body{{font-family:system-ui,sans-serif;margin:0;background:#0f1115;color:#e6e6e6}}
 header{{background:#151922;padding:16px 24px;border-bottom:2px solid #f5a623}}
 h1{{margin:0;font-size:20px}} h1 span{{color:#f5a623}}
 .wrap{{padding:24px;max-width:1200px;margin:0 auto}}
 .cards{{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:24px}}
 .card{{background:#1a1f2b;padding:14px 18px;border-radius:8px;min-width:150px}}
 .card b{{display:block;font-size:24px;color:#f5a623}}
 table{{width:100%;border-collapse:collapse;font-size:13px}}
 th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid #2a3140}}
 th{{color:#8b93a7;font-weight:600}}
 .badge{{padding:2px 8px;border-radius:10px;font-size:11px}}
 .confirmado{{background:#14432b;color:#4ade80}}
 .no_confirmado{{background:#4a3a10;color:#fbbf24}}
 .simulado{{background:#1e3a5f;color:#60a5fa}}
 .enviado,.solicitado{{background:#3a2a4a;color:#c084fc}}
 .fallido,.rechazado{{background:#4a1a1a;color:#f87171}}
 .note{{background:#2a1f10;border-left:3px solid #f5a623;padding:10px 14px;border-radius:4px;margin-bottom:20px;font-size:13px}}
 .sec{{background:#102a1a;border-left:3px solid #4ade80;padding:10px 14px;border-radius:4px;margin-bottom:20px;font-size:13px}}
</style></head><body>
<header><h1>KEVIN<span>999</span> - Likes Engine - Panel de administracion</h1></header>
<div class="wrap">
 <div class="sec">Sesion autenticada como <b>{user}</b>. Acceso protegido por HTTP Basic.</div>
 <div class="note">Modo: <b>{mode}</b>. Proveedor activo: <b>{provider}</b>.
 Ninguna fila se muestra como entrega confirmada salvo que exista evidencia
 verificada de contador antes/despues.</div>
 <div class="cards">{cards}</div>
 <table><thead><tr>
  <th>ID</th><th>UID</th><th>Region</th><th>Estado</th><th>Proveedor</th>
  <th>Antes</th><th>Despues</th><th>Confirmado</th><th>HTTP</th><th>ms</th><th>Fecha</th>
 </tr></thead><tbody>{rows}</tbody></table>
</div></body></html>"""


@app.get("/admin", response_class=HTMLResponse)
def admin_panel(
    user: str = Depends(require_admin_credentials),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    m = _compute_metrics(session)
    rows = (
        session.execute(select(LikeRequest).order_by(LikeRequest.id.desc()).limit(100))
        .scalars()
        .all()
    )

    cards = "".join(
        f'<div class="card">{label}<b>{value}</b></div>'
        for label, value in [
            ("Total solicitudes", m.total_requests),
            ("Confirmadas", m.confirmed_requests),
            ("No confirmadas", m.unconfirmed_requests),
            ("Rechazadas", m.rejected_requests),
            ("Fallidas", m.failed_requests),
            ("Likes confirmados", m.confirmed_likes_total),
        ]
    )

    def row_html(r: LikeRequest) -> str:
        confirmed = "si" if r.is_confirmed else "no"
        return (
            "<tr>"
            f"<td>{r.id}</td><td>{r.uid}</td><td>{r.region}</td>"
            f'<td><span class="badge {r.status}">{r.status}</span></td>'
            f"<td>{r.provider}</td>"
            f"<td>{r.likes_before if r.likes_before is not None else '-'}</td>"
            f"<td>{r.likes_after if r.likes_after is not None else '-'}</td>"
            f"<td>{confirmed}</td>"
            f"<td>{r.http_status if r.http_status is not None else '-'}</td>"
            f"<td>{r.latency_ms if r.latency_ms is not None else '-'}</td>"
            f"<td>{(r.created_at.isoformat() if r.created_at else '')[:19]}</td>"
            "</tr>"
        )

    html = _ADMIN_HTML.format(
        user=user,
        mode="SIMULACION (dry-run)" if settings.dry_run else "ENVIO REAL HABILITADO",
        provider=settings.active_provider,
        cards=cards,
        rows="".join(row_html(r) for r in rows) or "<tr><td colspan='11'>Sin datos</td></tr>",
    )
    return HTMLResponse(html)
