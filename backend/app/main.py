"""FastAPI application for LIKES 999.

Exposes:
* health and provider metadata
* like request submission (single)
* request lookup and audit trail
* aggregate metrics and a small HTML admin panel

No secret is ever returned to clients; provider payloads are redacted before
storage.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import AuditEvent, LikeRequest, get_session, init_db
from .domain import RequestSource
from .providers import list_providers
from .schemas import (
    AuditEventOut,
    HealthOut,
    LikeRequestIn,
    LikeRequestOut,
    MetricsOut,
    ProviderOut,
    SubmitResponse,
)
from .service import submit_request

app = FastAPI(title=f"{settings.app_name} API", version=settings.version)


@app.on_event("startup")
def _startup() -> None:
    init_db()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(
        status="ok",
        app=settings.app_name,
        version=settings.version,
        provider=settings.active_provider,
        dry_run=settings.dry_run,
        database=settings.database_url,
    )


@app.get("/api/providers", response_model=list[ProviderOut])
def providers() -> list[ProviderOut]:
    return [ProviderOut(**p.describe()) for p in list_providers()]


@app.post("/api/requests", response_model=SubmitResponse)
def create_request(
    payload: LikeRequestIn,
    request: Request,
    session: Session = Depends(get_session),
) -> SubmitResponse:
    result = submit_request(
        session,
        uid=payload.uid,
        region=payload.region,
        amount=payload.amount,
        client_ip=_client_ip(request),
        source=RequestSource.API_CLIENT,
    )
    return SubmitResponse(
        accepted=result.accepted,
        rejection_code=result.rejection_code,
        rejection_message=result.rejection_message,
        request=LikeRequestOut(**result.request.to_dict()),
    )


@app.get("/api/requests", response_model=list[LikeRequestOut])
def list_requests(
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
def get_request(request_id: int, session: Session = Depends(get_session)) -> LikeRequestOut:
    row = session.get(LikeRequest, request_id)
    if row is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    return LikeRequestOut(**row.to_dict())


@app.get("/api/requests/{request_id}/events", response_model=list[AuditEventOut])
def get_events(request_id: int, session: Session = Depends(get_session)) -> list[AuditEventOut]:
    rows = (
        session.execute(
            select(AuditEvent).where(AuditEvent.request_id == request_id).order_by(AuditEvent.id)
        )
        .scalars()
        .all()
    )
    return [AuditEventOut(**e.to_dict()) for e in rows]


@app.get("/api/metrics", response_model=MetricsOut)
def metrics(session: Session = Depends(get_session)) -> MetricsOut:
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
</style></head><body>
<header><h1>KEVIN<span>999</span> - Likes Engine - Panel de administracion</h1></header>
<div class="wrap">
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
def admin_panel(session: Session = Depends(get_session)) -> HTMLResponse:
    m = metrics(session)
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
        mode="SIMULACION (dry-run)" if settings.dry_run else "ENVIO REAL HABILITADO",
        provider=settings.active_provider,
        cards=cards,
        rows="".join(row_html(r) for r in rows) or "<tr><td colspan='11'>Sin datos</td></tr>",
    )
    return HTMLResponse(html)
