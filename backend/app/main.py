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
from .providers import active_resolver, list_providers
from .schemas import (
    ApiClientCreated,
    ApiClientIn,
    ApiClientOut,
    AuditEventOut,
    HealthOut,
    LikeRequestIn,
    LikeRequestOut,
    MetricsOut,
    ProfileOut,
    ProviderOut,
    ResolveRequestIn,
    ResolveResponse,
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
from .validation import ValidationError, normalize_uid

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
