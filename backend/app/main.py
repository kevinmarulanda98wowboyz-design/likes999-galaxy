"""FastAPI application for GRIID.online.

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
import hmac
import ipaddress
import logging
import os
import secrets
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote, urlencode

from fastapi import Body, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import accounts
from . import api_farm
from . import api_public_like
from . import api_v2
from . import v2_surface
from .banners import DEVELOPER
from .brand import BRAND
from . import account_page
from . import ads
from . import adsense
from . import antifraud
from . import api_versioning
from . import boost
from . import credits
from . import chrome
from . import clips
from . import community_pages
from . import search_page
from . import db as db_module
from . import feed_page
from . import galaxy_app
from . import galaxy_web
from . import griid2_pages
from . import google_auth
from . import hall_of_fame
from . import missions
from . import referrals
from . import reseller
from . import seed
from . import social_feed
from . import social_graph
from . import uploads
from . import ranks
from . import notifications as notifications_mod
from . import history
from . import operators
from . import ticker
from . import admin_api_keys
from . import plans_page
from . import profile_page
from . import sessions_page
from . import settings_page
from . import tools_page
from .plans import get_plan
from . import public_portal
from . import views
from .supply import api as supply_api
from .providers import api as providers_api
from .config import settings
from .db import ApiClient, AuditEvent, CreditLedger, LikeRequest, User, get_session, init_db
from .dependencies import authenticated_client, licensed_client_context
from .domain import PublicStatus, RequestSource, Role
from .galaxy import get_galaxy_service
from .licenses import (
    ANNUAL_LICENSE_DAYS,
    LicenseError,
    annual_expiry,
    license_view,
)
from .providers import active_resolver, get_provider, list_providers
from .rate_limiter import check_orders, check_sensitive, check_whatsapp_webhook
from .repository import make_repository
from .schemas import (
    AccountVerificationIn,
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
    LicenseOrderIn,
    LicenseOrderOut,
    LicenseOut,
    LicenseRenewIn,
    LikeRequestIn,
    LikeRequestOut,
    MetricsOut,
    ObservationIn,
    ObservationOut,
    ProfileFullOut,
    ProfileOut,
    ProfileRequestIn,
    ProfileResponseOut,
    ProfileScanOut,
    PublicProfileResponse,
    ProviderOut,
    ResolveRequestIn,
    SandboxDispatchIn,
    SandboxDispatchOut,
    SendLikesOut,
    SandboxStatusOut,
    ScanEquippedItemOut,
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
    basic_auth,
    ensure_bootstrap_admin,
    generate_api_key,
    require_admin_credentials,
    require_client,
    require_role,
    verify_api_key,
    verify_password,
)
from .whatsapp.schemas import (
    WhatsappIdentityIn,
    WhatsappIdentityOut,
    WhatsappWebhookOut,
)
from .sessions import (
    SESSION_COOKIE,
    create_session,
    csrf_token,
    revoke_session,
    session_expiry,
    verify_csrf,
    verify_session,
)
from .service import submit_request
from .ratelimit import (
    check_admin_read,
    check_bucket,
    check_login_attempt,
    check_public_read,
    check_public_write,
)
from .validation import (
    ValidationError,
    normalize_profile_region_optional,
    normalize_region,
    normalize_uid,
)
from .webhook_routes import router as webhook_router

logger = logging.getLogger("likes999")

app = FastAPI(
    title=f"{settings.app_name} API",
    version=settings.version,
    description=(
        "Plataforma de gestion y auditoria de solicitudes de likes por UID. "
        "Todas las rutas de datos requieren autenticacion."
    ),
    docs_url="/docs" if settings.enable_api_docs else None,
    redoc_url="/redoc" if settings.enable_api_docs else None,
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
)

# Compresion de respuestas. El HTML del feed y la consola es texto muy
# repetitivo y viaja en cada navegacion; comprimirlo recorta el peso de forma
# notable sin tocar el contenido. El umbral deja intactas las respuestas
# diminutas (cabeceras, redirecciones) donde el coste supera al ahorro.
#
# El HTML de /v2 se queda sin comprimir a proposito: Capacitor lo descarga con
# HttpURLConnection para inyectar el bridge y no descomprime gzip, asi que el
# WebView recibe bytes comprimidos y se queda en negro. Los assets grandes
# siguen comprimidos.
app.add_middleware(GZipMiddleware, minimum_size=100_000)

# M63: webhooks B2B. Montado aparte; las rutas exigen clave de API.
app.include_router(webhook_router)

# GRIID 2.0: API JSON aditiva. Las rutas HTML existentes no se modifican.
app.include_router(api_v2.router)
app.include_router(api_public_like.router)
app.include_router(api_farm.router)
app.include_router(supply_api.router)
app.include_router(providers_api.router)
v2_surface.install(app)

# M75: recursos graficos del tema de la consola (emblema, portadas e
# inventario). Son ficheros del propio despliegue servidos desde
# ``app/static/design``; se cachean aparte del HTML y no abren ningun host
# remoto, asi que la CSP sigue cerrada para todo lo externo.
_DESIGN_DIR = Path(__file__).resolve().parent / "static" / "design"
if _DESIGN_DIR.is_dir():
    app.mount("/static/design", StaticFiles(directory=str(_DESIGN_DIR)), name="design")

# Media subida por el usuario. La ruta fisica se resuelve una sola vez en
# ``uploads.UPLOADS_DIR``: por defecto el arbol del proyecto, y en produccion
# ``LIKES999_UPLOADS_DIR=/data/uploads`` dentro del volumen persistente. El
# import no crea el directorio; ``_startup`` lo valida y lo crea.
_UPLOADS_DIR = uploads.UPLOADS_DIR
app.mount(
    "/static/uploads",
    StaticFiles(directory=str(_UPLOADS_DIR), check_dir=False),
    name="uploads",
)

# M67: /api/v1 es el prefijo canonico. /api sigue respondiendo, pero con la
# cabecera Warning de deprecacion y una traza de auditoria en el log.
api_versioning.install(app)


@app.on_event("startup")
def _startup() -> None:
    # Refuse to run an insecure production deployment.
    problems = settings.validate_for_environment()
    if problems:
        detail = " | ".join(problems)
        logger.error("Configuracion insegura: %s", detail)
        raise RuntimeError(f"Configuracion insegura para el entorno: {detail}")
    for warning in settings.limit_warnings():
        logger.warning("Politica de envios: %s", warning)

    try:
        uploads.ensure_uploads_dir()
        uploads.ensure_story_uploads_dir()
        uploads.ensure_tool_uploads_dir()
    except uploads.UploadConfigError as exc:
        logger.error("Configuracion de uploads invalida: %s", exc)
        raise RuntimeError("Configuracion de uploads invalida.") from exc

    from .startup_lock import startup_lock

    # Con varios workers ASGI el arranque corre una vez por worker: el candado
    # serializa el bootstrap para que dos no creen el esquema a la vez.
    with startup_lock():
        # Alembic antes de ``init_db``: ``create_all`` ya crea las tablas que
        # falten, asi que si la migracion pendiente tambien las crea el arranque
        # muere con "table already exists". Migrar primero deja que el DDL lo
        # haga una sola vez y ``create_all`` queda como no-op. Nunca recrea una
        # tabla con datos (ver app.auto_migrations).
        if settings.auto_migrate:
            from .auto_migrations import apply_migrations

            action = apply_migrations(db_module._engine, settings.database_url)
            logger.info("Alembic en el arranque: %s", action)

        init_db()
        # Additive: creates admin_operators and adds platform_audit.operator_id
        # on databases that predate the operator subsystem. Never recreates.
        operators.ensure_schema(db_module._engine)

        # El vault de cuentas Garena no usa SQLAlchemy. Se migra aquí para que
        # un despliegue no deje la tabla vieja hasta la primera petición.
        if os.environ.get("LIKES999_USER_CREDS_DB") and (
            os.environ.get("LIKES999_USER_CREDS_KEY")
            or os.environ.get("LIKES999_WIRE_VAULT_KEY")
        ):
            from .wire.user_vault import UserCreds

            try:
                UserCreds.from_env()
                logger.info("Vault de cuentas Garena migrado.")
            except Exception as exc:  # noqa: BLE001 — sin vault el pool no sirve
                logger.exception("No se pudo migrar el vault de cuentas Garena.")
                raise RuntimeError("Vault de cuentas Garena invalido.") from exc

        try:
            from .wire import like_pool

            settled = api_public_like.reconcile_pool_refunds()
            if settled:
                logger.info(
                    "Liquidados %s pedidos del pool con reembolso pendiente.",
                    settled,
                )
            if like_pool.start_renewer(
                notifier=notifications_mod.notify_account_alerts_from_vault
            ):
                logger.info("Renovador del pool Garena iniciado.")
        except Exception:  # noqa: BLE001 — no debe impedir el arranque
            logger.exception("No se pudo iniciar el renovador del pool Garena.")

        # Resolve the session factory at call time: tests rebind the engine, so a
        # module-level import would keep pointing at a stale engine.
        session = db_module.SessionLocal()
        try:
            created = ensure_bootstrap_admin(session)
            if created:
                logger.warning(
                    "Cliente admin de arranque creado. Guarda la clave en un gestor de "
                    "secretos; no se volvera a mostrar. Rotar con POST /api/clients."
                )
            # M94: cierra las semanas de clips ya terminadas. Es idempotente
            # (una semana se sella una vez), asi que correr en cada arranque no
            # concede el premio dos veces.
            try:
                closed = clips.close_due_weeks(session)
                if closed:
                    logger.info("Semanas de clips cerradas: %s", ", ".join(closed))
            except Exception:  # noqa: BLE001 — el cierre no debe impedir el arranque
                session.rollback()
                logger.exception("No se pudo cerrar la semana de clips.")
        finally:
            session.close()


@app.on_event("startup")
async def _start_ingest_scheduler() -> None:
    # Tarea asyncio interna: no hay crontab ni key en un archivo de shell.
    if api_farm.start_scheduler():
        logger.info("Renovador de fuentes Garena iniciado.")


def _client_ip(request: Request) -> str:
    """Best-effort source IP for rate limiting.

    ``X-Forwarded-For`` is only honoured when ``trust_forwarded_for`` is on,
    which must be set only when a reverse proxy we control rewrites the header.
    Exposed directly to the internet, an attacker can send any value in that
    header, and trusting it would hand them a fresh rate-limit bucket per
    request.

    Cuando se confia en la cabecera, la IP se toma contando desde la **derecha**
    (``forwarded_for_hops`` posiciones). Nuestro borde anade la ultima entrada y
    el cliente solo puede anteponer las suyas por la izquierda, asi que la
    entrada de la derecha es la que no se puede falsificar. Con el valor por
    defecto (un salto) se lee la ultima; leer la primera dejaria que un visitante
    eligiera su propia cubeta de limite escribiendo la cabecera, que es
    exactamente el agujero que ``trust_forwarded_for`` cerrado evita.
    """
    if settings.trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            hops = int(settings.forwarded_for_hops or 0)
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            if parts and hops > 0:
                # ``hops`` posiciones desde el final; si la cabecera trae menos
                # entradas de las esperadas, se usa la mas antigua disponible.
                idx = len(parts) - min(hops, len(parts))
                return parts[idx]
    return request.client.host if request.client else ""


def _enforce_rate_limit(result: tuple[bool, int]) -> None:
    """Raise HTTP 429 with a structured error and ``Retry-After`` when refused.

    M66. Shared by every rate-limited endpoint so the refusal contract is
    identical everywhere: a structured ``code``/``message`` detail plus a
    ``Retry-After`` header when the wait is known.
    """
    allowed, retry_after = result
    if allowed:
        return
    headers = {}
    if retry_after and retry_after > 0:
        headers["Retry-After"] = str(int(retry_after))
    raise HTTPException(
        status_code=429,
        detail={
            "code": "rate_limit_excedido",
            "message": "Demasiadas peticiones. Intenta de nuevo mas tarde.",
            "retry_after": int(retry_after or 0),
        },
        headers=headers,
    )


def _is_loopback(host: str) -> bool:
    """True only for addresses that cannot come from another device.

    A host that is not a parseable IP (for example the ``testclient`` sentinel
    used by ``TestClient``) is treated as *not* loopback, so the test-mode
    restriction fails closed.
    """
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


#: Paths that must never be reachable from another device in test mode. The
#: admin panel and the data API carry other people's data or credentials; the
#: docs enumerate every route. The public portal (``/``, ``/portal``,
#: ``/privacidad``, ``/health``) is intentionally left reachable from the LAN so
#: a phone can exercise it.
_TEST_MODE_LOCAL_PREFIXES = ("/admin", "/api", "/docs", "/redoc", "/openapi.json")

#: Public API paths that stay reachable from the LAN in test mode, because the
#: public page (served to a phone on the same Wi-Fi) calls them. They are
#: unauthenticated, read-only and rate-limited by IP, so exposing them on a
#: trusted local network adds no privileged surface. Everything else under
#: ``/api`` remains loopback-only.
_TEST_MODE_PUBLIC_API_PREFIXES = ("/api/public/",)


@app.middleware("http")
async def _test_mode_local_only(request: Request, call_next):
    """In test mode, refuse non-loopback access to admin, API and docs.

    ``scripts/run_test_server.sh`` binds to the LAN so a phone can open the
    public portal. That same bind would otherwise expose the admin panel to
    every device on the Wi-Fi. This middleware closes that gap: the public
    pages stay reachable, everything privileged is loopback-only. It is off
    unless ``LIKES999_TEST_MODE`` is set, and production rejects that flag.
    """
    path = request.url.path
    privileged = path.startswith(_TEST_MODE_LOCAL_PREFIXES) and not path.startswith(
        _TEST_MODE_PUBLIC_API_PREFIXES
    )
    if settings.test_mode and privileged:
        if not _is_loopback(_client_ip(request)):
            return Response(
                content=(
                    "Acceso restringido: en modo de prueba, el panel y la API "
                    "solo se pueden abrir desde el propio equipo (loopback)."
                ),
                status_code=403,
                media_type="text/plain; charset=utf-8",
            )
    return await call_next(request)


#: Security headers applied to every backend response. ``frame-ancestors
#: 'none'`` plus ``X-Frame-Options`` blocks clickjacking of the login form;
#: ``form-action 'self'`` stops an injected form from posting credentials
#: elsewhere. API/JSON responses are unaffected by CSP but still benefit from the
#: nosniff/referrer headers.
#:
#: The CSP itself is built per request (see ``_csp_header``) because the public
#: profile page ships a single inline script, authorised by a per-response nonce
#: rather than ``'unsafe-inline'``. Everything else stays deny-by-default.
_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


TURNSTILE_ORIGIN = "https://challenges.cloudflare.com"


def _csp_header(
    nonce: str, *, include_adsense: bool = False, turnstile: bool = False
) -> str:
    """Content-Security-Policy for one response.

    ``script-src 'nonce-...'`` lets the one inline script of the public page run
    without opening the door to injected scripts: only a tag carrying this
    response's nonce executes. ``connect-src 'self'`` allows the page's ``fetch``
    to reach our own API and nothing else. ``img-src`` allows our origin, inline
    data URIs and the documented public icon CDN — no other remote host.

    ``turnstile`` opens exactly one extra host (Cloudflare's challenge widget)
    and only for the page that embeds it. Every other response keeps the closed
    policy.

    When the operator has opted into third-party ads (``LIKES999_ADS_ENABLED``),
    ``app.ads`` contributes the single ad host to ``script-src``, ``connect-src``,
    ``img-src`` and ``frame-src``. With ads off — the default — those sets are
    unchanged, so the policy stays ``default-src 'none'`` for every remote host.

    AdSense is separate from Adsterra. Its loader is only emitted on public
    content paths, and only those responses get the three Google ad hosts. The
    nonce still authorises our inline script, so the policy never needs
    ``unsafe-inline``.
    """
    ad = ads.ad_origins()
    ad_sources = adsense.ADSENSE_CSP_SOURCES if include_adsense else ()
    img_base = "'self' data: https://cdn.jsdelivr.net"
    connect_base = "'self'"

    def src(directive: str, base: str) -> str:
        parts = [base]
        if ad.get(directive):
            parts.append(ad[directive])
        if ad_sources and directive in {"script-src", "img-src", "connect-src"}:
            parts.extend(ad_sources)
        return " ".join(dict.fromkeys(part for part in parts if part))

    script_extra = (" " + ad["script-src"]) if ad.get("script-src") else ""
    if ad_sources:
        script_extra += " " + " ".join(ad_sources)
    if turnstile:
        script_extra += " " + TURNSTILE_ORIGIN
    frame_parts = [ad["frame-src"]] if ad.get("frame-src") else []
    if ad_sources:
        frame_parts.extend(ad_sources)
    if turnstile:
        frame_parts.append(TURNSTILE_ORIGIN)
    frame_part = f"; frame-src {' '.join(dict.fromkeys(frame_parts))}" if frame_parts else ""
    connect = src("connect-src", connect_base)
    if turnstile:
        connect = " ".join(dict.fromkeys((connect, TURNSTILE_ORIGIN)))

    return (
        "default-src 'none'; "
        f"script-src 'nonce-{nonce}'{script_extra}; "
        "style-src 'unsafe-inline'; "
        "font-src 'self'; "
        f"img-src {src('img-src', img_base)}; "
        "media-src 'self'; "
        f"connect-src {connect}; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        + frame_part
    )


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    """Attach hardening headers to every response.

    Registered after the test-mode guard so it wraps the whole app: a 403 from
    that guard, a redirect from the panel, a JSON API reply and an HTML page all
    leave with the same headers.
    """
    # A fresh nonce per response. The public page reads it from the request state
    # and stamps it on its single <script> tag, so no inline script can run
    # without the matching header. ``getattr`` keeps this middleware callable
    # with a bare request double in tests, which has no ``state``.
    nonce = secrets.token_urlsafe(16)
    state = getattr(request, "state", None)
    if state is not None:
        state.csp_nonce = nonce
    # La barra inferior global necesita saber en que ruta esta para marcar el
    # destino activo. Se fija aqui, en el unico punto por el que pasa toda
    # peticion, para que ninguna vista tenga que acordarse de declararlo.
    # ``getattr`` mantiene el middleware llamable con un doble sin ``url``.
    url = getattr(request, "url", None)
    if url is not None:
        chrome.set_active_path(url.path)
    chrome.set_csp_nonce(nonce)
    include_adsense = bool(
        url is not None and adsense.allowed_path(getattr(url, "path", ""))
    )
    # Los ids de los SVG (avatares, insignias) llevan un contador por proceso
    # para no repetirse dentro de una pagina. Se reinicia aqui, en el unico
    # punto por el que pasa toda peticion, para que dos respuestas de la misma
    # vista salgan identicas byte a byte: sin esto, comparar dos renders del
    # mismo documento fallaba solo por el sufijo del contador.
    chrome.reset_svg_uids()

    response = await call_next(request)
    for name, value in _SECURITY_HEADERS.items():
        # setdefault semantics: never clobber a header a handler set on purpose.
        if name not in response.headers:
            response.headers[name] = value
    if "Content-Security-Policy" not in response.headers:
        include_adsense = adsense.allowed_path(getattr(url, "path", "") if url else "")
        response.headers["Content-Security-Policy"] = _csp_header(
            nonce,
            include_adsense=include_adsense,
        )

    # HTML is never cached. Every page carries a per-response CSP nonce, so a
    # cached copy would ship a nonce that no longer matches the header and its
    # inline script would silently stop running. Some pages also render
    # per-request figures (daily counters), which must not be replayed to the
    # next visitor. Render/Cloudflare send no Cache-Control on this app, so
    # without this line a browser caches heuristically and keeps showing a stale
    # page after a deploy.
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers.setdefault("Cache-Control", "no-store")


    # HSTS is emitted only when the app itself sees the request arrive over
    # HTTPS and the operator opted in (``hsts_max_age_seconds > 0``). It is
    # never sent on plain HTTP: browsers ignore it there, and a wrong max-age
    # could pin a broken HTTPS for its whole duration. The scheme is read from
    # the ASGI scope, not from a client-supplied header, so a spoofed
    # ``X-Forwarded-Proto`` cannot turn it on.
    if settings.hsts_max_age_seconds > 0 and request.url.scheme == "https":
        value = f"max-age={settings.hsts_max_age_seconds}"
        if settings.hsts_include_subdomains:
            value += "; includeSubDomains"
        response.headers.setdefault("Strict-Transport-Security", value)
    return response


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
@app.get("/robots.txt", response_class=Response, include_in_schema=False)
def robots_txt() -> Response:
    """Crawler policy for the public site.

    Only the two public, read-only surfaces are indexable. The admin panel, the
    reseller panel and every API path are disallowed: they are either
    credential-gated or they accept a UID, and neither belongs in a search
    index. This is a publishing convention, not an access control — the real
    control is authentication and the local-only test-mode gate.
    """
    body = (
        "User-agent: *\n"
        "Allow: /$\n"
        "Allow: /galaxy\n"
        "Allow: /consulta\n"
        "Allow: /privacidad\n"
        "Disallow: /admin\n"
        "Disallow: /vendedores\n"
        "Disallow: /api/\n"
        "Disallow: /docs\n"
        "Disallow: /redoc\n"
        "Disallow: /openapi.json\n"
    )
    return Response(content=body, media_type="text/plain; charset=utf-8")


@app.get("/ads.txt", response_class=Response, include_in_schema=False)
def ads_txt() -> Response:
    """Authorized digital sellers file for the AdSense publisher account."""
    return Response(
        content=(
            "google.com, pub-4628365603985976, DIRECT, f08c47fec0942fa0\n"
        ),
        media_type="text/plain; charset=utf-8",
    )


@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    """Liveness probe. Reveals no secrets and no internal topology by default.

    ``revision`` is the deployed commit (short form). It exists so an operator
    can tell whether the running container is in sync with ``main``; without it
    a stale deploy is indistinguishable from a caching problem.
    """
    return HealthOut(
        status="ok",
        app=settings.app_name,
        version=settings.version,
        revision=settings.revision,
        provider=settings.active_provider,
        dry_run=settings.dry_run,
        database=settings.database_url if settings.expose_database_dsn else "<oculto>",
    )


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Sonda minima para servicios de uptime (UptimeRobot y similares).

    A diferencia de ``/health``, no toca la base de datos ni lee ningun ajuste:
    responde una constante. Eso la hace barata de martillear cada minuto y, sobre
    todo, *independiente del estado de la base de datos*: si la BD esta lenta o
    caida, esta ruta sigue devolviendo 200 y el ping sigue manteniendo despierta
    la instancia de Render. Si compartiera el camino de ``/health``, una BD
    enferma haria fallar la sonda y el servicio se apagaria por "no estar vivo",
    justo cuando mas falta hace que siga en pie.

    No revela nada: es un literal publico y sin estado.
    """
    return {"status": "ok", "service": BRAND.domain}


@app.get("/ping")
def ping() -> dict[str, str]:
    """Alias de ``/healthz`` para los monitores que solo saben pedir ``/ping``.

    Delega en ``healthz`` a proposito: una sola sonda, un solo cuerpo. Si se
    copiara el diccionario, el dia que cambie el de ``/healthz`` este se
    quedaria atras sin que nadie lo note.

    Mantener despierta la instancia es trabajo de un monitor externo que pida
    esta ruta desde fuera cada pocos minutos: una peticion interna no cuenta como
    trafico entrante y, con la instancia dormida, el proceso que la haria tampoco
    esta corriendo. Ver la nota de keep-alive en ``render.yaml``.
    """
    return healthz()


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
#: Map a validation error code to the profile error code that names the same
#: outcome, so a malformed UID and an unsupported region are distinguishable in
#: the response instead of both collapsing to a bare "error".
_VALIDATION_ERROR_CODE = {
    "uid_requerido": "uid_invalido",
    "uid_invalido": "uid_invalido",
    "uid_longitud_invalida": "uid_invalido",
    "region_requerida": "region_requerida",
    "region_invalida": "region_invalida",
    "region_no_soportada": "region_invalida",
}


def _validation_error_code(exc) -> str:
    from .player_profile import ProfileErrorCode

    return _VALIDATION_ERROR_CODE.get(
        getattr(exc, "code", ""), ProfileErrorCode.SOLICITUD_INVALIDA.value
    )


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
            credit={k: FieldOut(**v) for k, v in raw.get("credit", {}).items()},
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
        # "Real" requires two things: an adapter that can return real data AND a
        # usable profile actually returned. A 403, timeout or 404 from a real
        # adapter yields no profile, so the answer is not labelled real.
        is_real_data=bool(source.returns_real_data and fetch.has_real_profile),
        # The single-field classification, derived from the same two facts so it
        # can never disagree with ``is_real_data``.
        data_status=fetch.data_status(returns_real_data=source.returns_real_data),
        error_code=fetch.error_code,
        source=source.key,
        cache=cache_info,
        region_ambiguous=region_ambiguous,
        candidate_regions=list(candidate_regions),
        # Requested vs returned region travel separately so a mismatch is shown,
        # never silently resolved in favour of either value.
        requested_region=fetch.requested_region or (region or None),
        region_mismatch=fetch.region_mismatch,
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
    from .player_profile import ProfileErrorCode, ProfileFetch, ProfileFetchStatus

    try:
        uid = normalize_uid(payload.uid)
    except ValidationError as exc:
        invalid = ProfileFetch(
            uid=str(payload.uid)[:32],
            status=ProfileFetchStatus.ERROR,
            error_code=_validation_error_code(exc),
            detail=exc.message,
        )
        return _profile_response(
            invalid.uid, "", invalid, {"hit": False, "ttl_seconds": 0}, get_galaxy_service().source
        )

    region = ""
    if payload.region:
        try:
            region = normalize_profile_region_optional(payload.region)
        except ValidationError as exc:
            invalid = ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=_validation_error_code(exc),
                detail=exc.message,
            )
            return _profile_response(
                uid, "", invalid, {"hit": False, "ttl_seconds": 0}, get_galaxy_service().source
            )

    galaxy = get_galaxy_service()

    # When the caller did not pick a region, try to resolve one. A conclusive
    # answer fills it in; an ambiguous one is left to the caller, as everywhere
    # else in this project.
    if not region:
        resolver = active_resolver()
        result = resolver.resolve(uid)
        if result.status is ResolutionStatus.RESUELTA and result.region:
            region = result.region
        elif result.status is ResolutionStatus.AMBIGUA:
            fetch = ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.NO_CONSULTADO,
                error_code=ProfileErrorCode.REGION_REQUERIDA.value,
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
        elif result.status is ResolutionStatus.NO_ENCONTRADO and resolver.is_authoritative:
            fetch = ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.NO_ENCONTRADO,
                error_code=ProfileErrorCode.NO_ENCONTRADO.value,
                detail="El UID no existe en ninguna region que podamos consultar.",
            )
            return _profile_response(
                uid, "", fetch, {"hit": False, "ttl_seconds": 0}, galaxy.source
            )

    fetch, cache_info = galaxy.fetch_profile(uid, region)
    return _profile_response(uid, region, fetch, cache_info, galaxy.source)


@app.post("/api/public/profile", response_model=PublicProfileResponse)
def public_profile(
    request: Request,
    payload: ProfileRequestIn,
) -> PublicProfileResponse:
    """Unauthenticated, read-only profile lookup by UID.

    This is the public door to the same pipeline as ``/api/profile``, without an
    API key: the product promise is "type only a UID". It stays safe because it

    * is read-only and never dispatches anything (``dry_run``/``simulated`` are
      irrelevant here — no provider is involved at all);
    * is capped per source IP with the public read bucket, on top of the global
      gate middleware;
    * validates the UID strictly and echoes nothing but the validated value;
    * never returns credentials, keys or DSNs;
    * states the region honestly: ``confirmada`` only when a resolver returned a
      single code, otherwise ``ambigua``/``desconocida``. It never guesses.

    The region is resolved automatically. ``region`` in the request body is an
    optional *fallback* for a human who already knows it; when supplied it is
    labelled ``declarada`` (not verified), never ``confirmada``.
    """
    from .providers.profile import ResolutionStatus

    allowed, retry_after = check_public_read(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Demasiadas consultas. Reintenta en {retry_after} segundos.",
            headers={"Retry-After": str(retry_after)},
        )

    from .player_profile import ProfileErrorCode, ProfileFetch, ProfileFetchStatus

    # --- UID validation: a malformed UID is a normal 200 with an honest status,
    #     so the page can explain it without treating it as a server error.
    try:
        uid = normalize_uid(payload.uid)
    except ValidationError as exc:
        invalid = ProfileFetch(
            uid=str(payload.uid)[:32],
            status=ProfileFetchStatus.ERROR,
            error_code=_validation_error_code(exc),
            detail=exc.message,
        )
        return _public_profile_response(
            uid=invalid.uid,
            region="",
            fetch=invalid,
            cache_info={"hit": False, "ttl_seconds": 0},
            source=get_galaxy_service().source,
            region_status="desconocida",
            region_note="UID invalido: no se consulto ninguna fuente.",
        )

    galaxy = get_galaxy_service()
    region = ""
    region_status = "desconocida"
    region_note = ""
    candidate_regions: tuple[str, ...] = ()

    # --- Optional caller-supplied region (fallback only; never "confirmada").
    if payload.region:
        try:
            region = normalize_profile_region_optional(payload.region)
        except ValidationError as exc:
            invalid = ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=_validation_error_code(exc),
                detail=exc.message,
            )
            return _public_profile_response(
                uid=uid,
                region="",
                fetch=invalid,
                cache_info={"hit": False, "ttl_seconds": 0},
                source=galaxy.source,
                region_status="desconocida",
                region_note=exc.message,
            )
        if region:
            region_status = "declarada"
            region_note = (
                "Region indicada manualmente; no ha sido verificada por ninguna fuente."
            )

    # --- Automatic region detection.
    if not region:
        resolver = active_resolver()
        result = resolver.resolve(uid)
        if result.status is ResolutionStatus.RESUELTA and result.region:
            region = result.region
            region_status = "confirmada"
            region_note = (
                "Region resuelta por una fuente de deteccion "
                f"({result.source})."
            )
        elif result.status is ResolutionStatus.AMBIGUA:
            # The region is genuinely ambiguous. If the active source can work
            # without a region, we still fetch and show what it has, labelled
            # "ambigua" — better than blocking the user on a code we cannot know.
            if not galaxy.source.requires_region:
                region_status = "ambigua"
                region_note = result.detail
                candidate_regions = result.candidate_regions
            else:
                return _public_profile_response(
                    uid=uid,
                    region="",
                    fetch=ProfileFetch(
                        uid=uid,
                        status=ProfileFetchStatus.NO_CONSULTADO,
                        error_code=ProfileErrorCode.REGION_REQUERIDA.value,
                        detail=(
                            "Region ambigua: el cluster agrupa varias regiones "
                            f"({', '.join(result.candidate_regions)}). No se puede "
                            "fijar una sola sin que la aporte el usuario."
                        ),
                    ),
                    cache_info={"hit": False, "ttl_seconds": 0},
                    source=galaxy.source,
                    region_status="ambigua",
                    region_note=result.detail,
                    candidate_regions=result.candidate_regions,
                )
        elif result.status is ResolutionStatus.NO_ENCONTRADO and resolver.is_authoritative:
            return _public_profile_response(
                uid=uid,
                region="",
                fetch=ProfileFetch(
                    uid=uid,
                    status=ProfileFetchStatus.NO_ENCONTRADO,
                    error_code=ProfileErrorCode.NO_ENCONTRADO.value,
                    detail="El UID no existe en ninguna fuente que podamos consultar.",
                ),
                cache_info={"hit": False, "ttl_seconds": 0},
                source=galaxy.source,
                region_status="desconocida",
                region_note="No se pudo determinar la region a partir del UID.",
            )
        else:
            # Sin evidencia autoritativa (INDETERMINADA, ERROR, UID_INVALIDO o
            # un NO_ENCONTRADO de un catalogo offline): se sigue con region
            # vacia y decide la fuente real.
            region_note = result.detail or (
                "No se pudo determinar la region a partir del UID."
            )

    fetch, cache_info = galaxy.fetch_profile(uid, region)
    return _public_profile_response(
        uid=uid,
        region=region,
        fetch=fetch,
        cache_info=cache_info,
        source=galaxy.source,
        region_status=region_status,
        region_note=region_note,
        candidate_regions=candidate_regions,
    )


def _public_profile_response(
    *,
    uid: str,
    region: str,
    fetch,
    cache_info: dict,
    source,
    region_status: str,
    region_note: str = "",
    candidate_regions: tuple[str, ...] | list[str] = (),
) -> PublicProfileResponse:
    """Shape a public response, reusing the private shaper and adding the region
    evidence fields. Delegating keeps both endpoints rendering identically."""
    base = _profile_response(
        uid,
        region,
        fetch,
        cache_info,
        source,
        region_ambiguous=region_status == "ambigua",
        candidate_regions=candidate_regions,
    )
    # A region we could not confirm must not surface as a code. The sample source
    # carries a demo region inside its payload; without real evidence we drop it
    # so no client can mistake it for a detected answer.
    if region_status in ("ambigua", "desconocida") and not base.is_real_data:
        base.region = None
    # A mismatch between the region asked for and the region returned is data,
    # not a bug: the service may answer a query sent to one endpoint with a
    # profile that lives elsewhere. State it plainly instead of hiding it.
    if base.region_mismatch:
        region_note = (
            (region_note + " " if region_note else "")
            + f"El servicio devolvio la region '{base.region}' distinta de la "
            f"solicitada '{base.requested_region}'. No se sustituye una por otra."
        )
    # When the data was read: the source's own timestamp if it gave one, else
    # the moment we answered. Never left blank, so the page can always say when.
    consulted_at = None
    if base.profile is not None and base.profile.fetched_at:
        consulted_at = base.profile.fetched_at
    if not consulted_at:
        consulted_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    return PublicProfileResponse(
        **base.model_dump(),
        region_status=region_status,
        region_note=region_note,
        consulted_at=consulted_at,
        data_origin=source.key,
    )


# --------------------------------------------------------------------------- #
# M69: UID scanner (read-only) and controlled sandbox dispatch
# --------------------------------------------------------------------------- #
def _sandbox_status() -> SandboxStatusOut:
    """Read-only view of the sandbox policy, derived from settings only."""
    from .services.sandbox_dispatch import build_sandbox_dispatcher

    dispatcher = build_sandbox_dispatcher()
    # The HTTP surface never injects a transport: a dispatch through this API is
    # refused by design, so it is never "ready". A transport only exists in the
    # offline runbook (scripts/m69_controlled_dispatch.py).
    transport_configured = False
    ready = bool(
        dispatcher.enabled
        and dispatcher.allowed_hosts
        and not settings.dry_run
        and transport_configured
    )
    if not dispatcher.enabled:
        reason = (
            "El envio controlado esta deshabilitado "
            "(LIKES999_SANDBOX_DISPATCH_ENABLED=false)."
        )
    elif not dispatcher.allowed_hosts:
        reason = "No hay hosts permitidos (LIKES999_SANDBOX_ALLOWED_HOSTS vacio)."
    elif settings.dry_run:
        reason = (
            "Todo lo verificable esta presente, pero LIKES999_DRY_RUN sigue "
            "activo: el pipeline simula y no envia."
        )
    else:
        reason = (
            "Sandbox habilitado con lista de hosts; falta inyectar un transporte "
            "real para que el envio controlado sea posible."
        )
    return SandboxStatusOut(
        enabled=dispatcher.enabled,
        dry_run=bool(settings.dry_run),
        allowed_hosts=list(dispatcher.allowed_hosts),
        allow_private_hosts=dispatcher.allow_private_hosts,
        transport_configured=transport_configured,
        ready_for_controlled_dispatch=ready,
        blocking_reason=reason,
    )


@app.post("/api/scan", response_model=ProfileScanOut)
def scan_profile(
    payload: ProfileRequestIn,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> ProfileScanOut:
    """Read-only scan of a Free Fire UID.

    Returns the flat view a premium client renders: nickname, level, region and
    equipped cosmetics. It never dispatches a like, never sends a player
    credential, and never guesses a region: an unconfirmed region is labelled
    ``ambigua``/``desconocida`` with ``region=null``.
    """
    from .services.profile_scanner import ProfileScanner

    result = ProfileScanner().scan(payload.uid, payload.region or "")
    return ProfileScanOut(
        uid=result.uid,
        region=result.region,
        region_status=result.region_status,
        region_note=result.region_note,
        candidate_regions=list(result.candidate_regions),
        found=result.found,
        data_status=result.data_status,
        nickname=result.nickname,
        level=result.level,
        likes=result.likes,
        equipped=[
            ScanEquippedItemOut(**item.to_dict()) for item in result.equipped
        ],
        sections=result.sections,
        source=result.source,
        is_real_data=result.is_real_data,
        detail=result.detail,
        error_code=result.error_code,
        cache=result.cache,
        consulted_at=result.consulted_at,
    )


@app.get("/api/sandbox/status", response_model=SandboxStatusOut)
def sandbox_status(
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> SandboxStatusOut:
    """Report whether a controlled dispatch is possible, and what blocks it.

    Read-only and derived from configuration only. It never enables anything and
    never reveals a credential or the transport.
    """
    return _sandbox_status()


@app.post("/api/sandbox/dispatch", response_model=SandboxDispatchOut)
def sandbox_dispatch(
    payload: SandboxDispatchIn,
    request: Request,
    client: ApiClient = Depends(require_role(Role.ADMIN)),
) -> SandboxDispatchOut:
    """Attempt ONE controlled dispatch to an operator-designated sandbox.

    This is the only endpoint that can make a real network write, and it is
    fenced on every side:

    * requires the ``admin`` role;
    * ``LIKES999_DRY_RUN`` (default true) short-circuits to a no-op;
    * the sandbox must be enabled *and* the target host allowlisted;
    * the target must pass the SSRF guard;
    * no transport is injected in the default deployment, so it refuses;
    * ``confirmed`` is always ``false``: an acknowledgement is not a delivery.

    It is rate-limited and audit-logged. It never claims a like was added.
    """
    from .services.sandbox_dispatch import build_sandbox_dispatcher

    _enforce_rate_limit(check_sensitive(_client_ip(request)))

    try:
        uid = normalize_uid(payload.uid)
        region = normalize_region(payload.region)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": exc.code, "message": exc.message},
        )

    dispatcher = build_sandbox_dispatcher()
    result = dispatcher.dispatch(
        payload.url,
        uid=uid,
        region=region,
        amount=int(payload.amount or 0),
        operation_id=payload.idempotency_key,
        dry_run=bool(settings.dry_run),
    )

    # Audit trail: name the actor, the target host and the outcome, never the
    # body or any credential.
    logger.warning(
        "Sandbox dispatch: actor=%s uid=%s region=%s outcome=%s host=%s http=%s",
        client.name,
        uid,
        region,
        result.outcome.value,
        dispatcher.evaluate_target(payload.url).host if payload.url else "",
        result.http_status,
    )

    target_host = ""
    if payload.url:
        from urllib.parse import urlparse

        target_host = (urlparse(payload.url).hostname or "").lower()

    return SandboxDispatchOut(
        outcome=result.outcome.value,
        accepted=result.accepted,
        confirmed=False,
        uid=result.uid,
        region=result.region,
        requested_amount=result.requested_amount,
        http_status=result.http_status,
        latency_ms=result.latency_ms,
        error_code=result.error_code,
        error_message=result.error_message,
        request_id=result.request_id,
        reported_likes=result.reported_likes,
        uncertain=result.uncertain,
        dry_run=bool(settings.dry_run),
        target_host=target_host,
        consulted_at=result.consulted_at,
        raw=result.raw,
    )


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
# M66: WhatsApp webhook facade (reception only; sending stays disabled)
# --------------------------------------------------------------------------- #
@app.get("/api/whatsapp/webhook")
def whatsapp_webhook_verify(request: Request) -> Response:
    """Meta's subscription handshake (``hub.mode``/``hub.verify_token``).

    Confirms the caller knows the configured ``LIKES999_WHATSAPP_VERIFY_TOKEN``.
    Without a configured token this **fails closed** (403): there is no open
    mode. It does not authenticate POSTs; those carry a signature.

    Rate-limited per source IP so the token cannot be brute-forced at network
    speed.
    """
    from .whatsapp.handler import verify_subscription

    _enforce_rate_limit(check_whatsapp_webhook(_client_ip(request)))
    params = request.query_params
    result = verify_subscription(
        params.get("hub.mode"),
        params.get("hub.verify_token"),
        params.get("hub.challenge"),
    )
    if not result.ok:
        raise HTTPException(status_code=403, detail="Verificacion rechazada.")
    return Response(content=result.challenge, media_type="text/plain")


@app.post("/api/whatsapp/webhook", response_model=WhatsappWebhookOut)
async def whatsapp_webhook_receive(request: Request) -> WhatsappWebhookOut:
    """Receive a Meta Cloud API event.

    Security, in order:

    1. Rate-limited per source IP.
    2. Body read as **raw bytes** and bounded by ``whatsapp_max_body_bytes``.
    3. ``Content-Type`` must be ``application/json``.
    4. ``X-Hub-Signature-256`` must be a valid HMAC-SHA256 of the raw body.
    5. The JSON is validated with Pydantic before anything runs.

    A number with no active link executes nothing. Repeated events are ignored
    (idempotency by provider message id). This endpoint **never** sends an
    outbound message and never enables real dispatch: replies go to a recording
    adapter, so ``simulated=true`` and ``confirmed=false`` always hold.
    """
    from pydantic import ValidationError as PydanticValidationError

    from .whatsapp.client import RecordingReplySender
    from .whatsapp.handler import body_too_large, content_type_ok, verify_post_signature
    from .whatsapp.schemas import WhatsappWebhookIn
    from .whatsapp.service import process_webhook

    _enforce_rate_limit(check_whatsapp_webhook(_client_ip(request)))

    body = await request.body()
    if body_too_large(body):
        raise HTTPException(status_code=413, detail="Cuerpo demasiado grande.")
    if not content_type_ok(request.headers.get("content-type")):
        raise HTTPException(status_code=415, detail="Content-Type no soportado.")
    signature = request.headers.get("x-hub-signature-256")
    if not verify_post_signature(body, signature):
        raise HTTPException(status_code=401, detail="Firma invalida.")

    try:
        payload = WhatsappWebhookIn.model_validate_json(body)
    except PydanticValidationError:
        raise HTTPException(status_code=422, detail="Evento con formato invalido.") from None

    session = db_module.SessionLocal()
    try:
        repo = make_repository(settings.database_type, session=session, home=_state_home())
        sender = RecordingReplySender()
        stats = process_webhook(session, repo, payload, sender)
    finally:
        session.close()

    return WhatsappWebhookOut(
        received=stats.received,
        processed=stats.processed,
        duplicated=stats.duplicated,
        rejected=stats.rejected,
        simulated=True,
        confirmed=False,
    )


# --------------------------------------------------------------------------- #
# M66: WhatsApp number -> client linkage (admin only)
# --------------------------------------------------------------------------- #
def _identity_out(row) -> WhatsappIdentityOut:
    return WhatsappIdentityOut(
        id=row.id,
        wa_number=row.wa_number,
        client_id=row.client_id,
        active=bool(row.active),
        created_at=row.created_at.isoformat() if row.created_at else None,
        revoked_at=row.revoked_at.isoformat() if row.revoked_at else None,
    )


@app.post("/api/whatsapp/identities", response_model=WhatsappIdentityOut, status_code=201)
def link_whatsapp_identity(
    payload: WhatsappIdentityIn,
    _: ApiClient = Depends(require_role(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> WhatsappIdentityOut:
    """Link a WhatsApp number to an authorized client (admin only).

    A number does not inherit a license by writing to the bot: this explicit
    linkage is the only way it becomes authorized, and it always operates as the
    linked client. The bot itself cannot create or change a linkage.
    """
    from .whatsapp.identity import link_number, normalize_wa_number

    if not normalize_wa_number(payload.wa_number):
        raise HTTPException(status_code=422, detail="Numero de WhatsApp invalido.")
    target = session.get(ApiClient, payload.client_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")
    row = link_number(session, payload.wa_number, payload.client_id)
    return _identity_out(row)


@app.delete("/api/whatsapp/identities/{wa_number}", response_model=WhatsappIdentityOut)
def unlink_whatsapp_identity(
    wa_number: str,
    _: ApiClient = Depends(require_role(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> WhatsappIdentityOut:
    """Revoke a number's linkage. The number stops executing commands at once."""
    from .whatsapp.identity import find_identity, unlink_number

    row = find_identity(session, wa_number)
    if row is None:
        raise HTTPException(status_code=404, detail="Vinculacion no encontrada.")
    unlink_number(session, wa_number)
    session.refresh(row)
    return _identity_out(row)


@app.get("/api/whatsapp/identities", response_model=list[WhatsappIdentityOut])
def list_whatsapp_identities(
    _: ApiClient = Depends(require_role(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> list[WhatsappIdentityOut]:
    """List linkages (admin only). Never returns anything but the stored number."""
    from .db import WhatsappIdentity

    rows = session.execute(select(WhatsappIdentity).order_by(WhatsappIdentity.id)).scalars().all()
    return [_identity_out(r) for r in rows]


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
        trace=list(result.trace),
        provenance=result.provenance,
    )


@app.get("/api/requests", response_model=list[LikeRequestOut])
def list_requests(
    _: ApiClient = Depends(admin_read_guard),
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
    _: ApiClient = Depends(admin_read_guard),
    session: Session = Depends(get_session),
) -> LikeRequestOut:
    row = session.get(LikeRequest, request_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    return LikeRequestOut(**row.to_dict())


@app.get("/api/requests/{request_id}/events", response_model=list[AuditEventOut])
def get_events(
    request_id: int,
    _: ApiClient = Depends(admin_read_guard),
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
    _: ApiClient = Depends(admin_read_guard),
    session: Session = Depends(get_session),
) -> MetricsOut:
    return _compute_metrics(session)


# --------------------------------------------------------------------------- #
# Authenticated: client administration (admin only)
# --------------------------------------------------------------------------- #
def _client_out(client: ApiClient) -> ApiClientOut:
    return ApiClientOut(**client.to_dict())


def _state_home() -> str:
    """Folder holding the queue/cooldown stores.

    Defaults to the process working directory, matching the M64 lab path, and is
    overridable with ``LIKES999_STATE_HOME``. Kept in one place so the order
    endpoint and any future worker agree on where state lives.
    """
    return settings.state_home or "."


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
    expires = None
    if payload.license_days:
        expires = annual_expiry(dt.datetime.now(dt.timezone.utc), days=payload.license_days)
    client = ApiClient(
        name=payload.name,
        role=payload.role,
        key_prefix=prefix,
        key_hash=key_hash,
        plan_tier=payload.plan_tier,
        daily_limit=payload.daily_limit,
        expires_at=expires,
        license_status="active",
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
# M65: licensed orders, license management and key rotation
# --------------------------------------------------------------------------- #
@app.post("/api/orders", response_model=LicenseOrderOut)
def create_order(
    payload: LicenseOrderIn,
    request: Request,
    context: dict = Depends(licensed_client_context),
) -> LicenseOrderOut:
    """Admit a simulated order through the real lifecycle.

    The whole admission — quota reservation, order row and the ``order.queued``
    outbox event — happens in one SQLite transaction inside
    :meth:`app.repository.SQLiteRepository.admit_order`, and then enqueues a real
    ``TaskQueue`` task. The client's plan and quota come from the authenticated
    context, never from the body.

    The response always carries ``simulated=true`` and ``confirmed=false``: an
    accepted order is not a delivered like.

    M66: rate-limited per source IP. A refused request never reserves quota,
    creates an order or touches a cooldown.
    """
    _enforce_rate_limit(check_orders(_client_ip(request)))
    client: ApiClient = context["client"]
    session: Session = context["session"]
    repo = make_repository(settings.database_type, session=session, home=_state_home())

    admission = repo.admit_order(
        client=client,
        uid=payload.uid,
        region=payload.region,
        amount=payload.amount,
        idempotency_key=payload.idempotency_key,
    )

    if admission.code in ("IDEMPOTENCY_CONFLICT",):
        raise HTTPException(
            status_code=409,
            detail={"code": admission.code, "message": admission.message},
        )
    if not admission.accepted and admission.http_status >= 400 and not admission.replayed:
        raise HTTPException(
            status_code=admission.http_status,
            detail={"code": admission.code, "message": admission.message},
        )

    created_at = None
    if admission.request is not None and admission.request.created_at:
        created_at = admission.request.created_at.isoformat()

    return LicenseOrderOut(
        accepted=admission.accepted,
        order_id=admission.request.id if admission.request else None,
        task_id=admission.task.id if admission.task else "",
        event_id=admission.event_id,
        code=admission.code,
        message=admission.message,
        reserved_today=admission.reserved_today,
        replayed=admission.replayed,
        simulated=True,
        confirmed=False,
        created_at=created_at,
    )


@app.post("/api/send-likes", response_model=SendLikesOut)
def send_likes_endpoint(
    payload: LikeRequestIn,
    request: Request,
    context: dict = Depends(licensed_client_context),
) -> SendLikesOut:
    """``POST /api/v1/send-likes`` — despacho para vendedores y clientes externos.

    Autenticado con ``X-API-Key`` o ``Authorization: Bearer``. El plan y la cuota
    salen de la identidad autenticada, **nunca** del cuerpo: un cliente no puede
    subirse el limite enviando un campo.

    Admite la orden por el ciclo de vida real
    (:meth:`app.repository.SQLiteRepository.admit_order`), que en **una sola**
    transaccion valida, aplica el cooldown por UID, comprueba la licencia y
    reserva cuota de forma atomica. La respuesta viaja siempre con
    ``simulated=true`` y ``confirmed=false``: una orden aceptada no es una
    entrega, y el motor no confirma ninguna.

    Una API Key inactiva o revocada no llega hasta aqui: la rechaza
    :func:`app.security.verify_api_key` con 401. Una cuota agotada responde 429
    sin crear orden ni consumir credito.
    """
    _enforce_rate_limit(check_orders(_client_ip(request)))
    client: ApiClient = context["client"]
    session: Session = context["session"]
    repo = make_repository(settings.database_type, session=session, home=_state_home())

    admission = repo.admit_order(
        client=client,
        uid=payload.uid,
        region=payload.region,
        amount=payload.amount,
        idempotency_key=payload.idempotency_key,
    )

    if admission.code in ("IDEMPOTENCY_CONFLICT",):
        raise HTTPException(
            status_code=409,
            detail={"code": admission.code, "message": admission.message},
        )
    if not admission.accepted and admission.http_status >= 400 and not admission.replayed:
        raise HTTPException(
            status_code=admission.http_status,
            detail={"code": admission.code, "message": admission.message},
        )

    created_at = None
    if admission.request is not None and admission.request.created_at:
        created_at = admission.request.created_at.isoformat()

    limit = int(context.get("daily_limit", 0) or 0)
    reserved = int(admission.reserved_today or 0)
    return SendLikesOut(
        accepted=admission.accepted,
        order_id=admission.request.id if admission.request else None,
        task_id=admission.task.id if admission.task else "",
        event_id=admission.event_id,
        code=admission.code,
        message=admission.message,
        reserved_today=reserved,
        remaining_today=max(0, limit - reserved),
        daily_limit=limit,
        replayed=admission.replayed,
        simulated=True,
        confirmed=False,
        created_at=created_at,
    )


@app.get("/api/license", response_model=LicenseOut)
def get_own_license(
    client: ApiClient = Depends(authenticated_client),
) -> LicenseOut:
    """The caller's own license view. Never another client's."""
    return LicenseOut(**license_view(client).to_dict())


@app.post("/api/clients/{client_id}/license/renew", response_model=ApiClientOut)
def renew_license(
    client_id: int,
    payload: LicenseRenewIn,
    request: Request,
    _: ApiClient = Depends(require_role(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> ApiClientOut:
    """Explicit, admin-authorized renewal.

    Never triggered by authentication: a request cannot extend a license.
    ``extend=True`` continues from the current expiry (or from now if already
    expired); ``extend=False`` restarts from now. Both are audited by storing the
    resulting ``expires_at``.

    M66: rate-limited per source IP.
    """
    _enforce_rate_limit(check_sensitive(_client_ip(request)))
    client = session.get(ApiClient, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")
    now = dt.datetime.now(dt.timezone.utc)
    base = now
    if payload.extend and client.expires_at is not None:
        current = client.expires_at
        if current.tzinfo is None:
            current = current.replace(tzinfo=dt.timezone.utc)
        base = max(now, current)
    client.expires_at = annual_expiry(base, days=payload.days)
    if (client.license_status or "").lower() != "suspended":
        client.license_status = "active"
    session.commit()
    session.refresh(client)
    return _client_out(client)


@app.post("/api/clients/{client_id}/rotate", response_model=ApiClientCreated)
def rotate_client_key(
    client_id: int,
    request: Request,
    _: ApiClient = Depends(require_role(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> ApiClientCreated:
    """Rotate a client's API key. The new key is shown once; the old one dies.

    The old key is never logged or returned: rotating replaces ``key_prefix``
    and ``key_hash`` in place, so the previous secret stops authenticating.

    M66: rate-limited per source IP.
    """
    _enforce_rate_limit(check_sensitive(_client_ip(request)))
    client = session.get(ApiClient, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")
    full_key, prefix, key_hash = generate_api_key()
    client.key_prefix = prefix
    client.key_hash = key_hash
    session.commit()
    session.refresh(client)
    return ApiClientCreated(client=_client_out(client), api_key=full_key)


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


@app.post(
    "/api/verification/observations/from-profile",
    response_model=ObservationOut,
    status_code=201,
)
def record_observation_from_profile(
    payload: ProfileRequestIn,
    session: Session = Depends(get_session),
    client: ApiClient = Depends(require_role(Role.OPERATOR)),
) -> ObservationOut:
    """Read a profile counter and store it as an independent observation.

    This is the read-only half of the like mechanism made automatic: it fetches
    the profile (GET only, no credentials), and stores the counter as a
    ``profile_read`` observation for the verification engine. It refuses to store
    anything from a sample/offline source, so a demo reading can never be
    mistaken for evidence of a real delivery.
    """
    from .verification_service import VerificationError, record_from_profile

    try:
        uid = normalize_uid(payload.uid)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})

    galaxy = get_galaxy_service()
    region = ""
    if payload.region:
        try:
            region = normalize_profile_region_optional(payload.region)
        except ValidationError as exc:
            raise HTTPException(
                status_code=400, detail={"code": exc.code, "message": exc.message}
            )

    fetch, _cache = galaxy.fetch_profile(uid, region)
    try:
        row = record_from_profile(
            session,
            fetch=fetch,
            uid=uid,
            region=region,
            returns_real_data=galaxy.source.returns_real_data,
        )
    except VerificationError as exc:
        status_code = 409 if exc.code == "observacion_duplicada" else 422
        raise HTTPException(
            status_code=status_code, detail={"code": exc.code, "message": exc.message}
        )
    return ObservationOut(**row.to_dict())


@app.get("/api/verification/observations", response_model=list[ObservationOut])
def observation_history_endpoint(
    uid: str = Query(..., max_length=32),
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
    _: ApiClient = Depends(admin_read_guard),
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
        uncertain_requests=by_status.get("incierto", 0),
        confirmed_likes_total=confirmed_likes,
        avg_latency_ms=float(avg_latency) if avg_latency is not None else None,
    )


@app.post("/api/admin/accounts/verify", response_model=dict)
def verify_account(
    payload: AccountVerificationIn,
    session: Session = Depends(get_session),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    """Otorga o retira la insignia de cuenta oficial verificada (M89).

    Requiere el rol ``admin``. Es el **unico** camino que cambia ``is_verified``:
    el registro, la edicion de perfil y la publicacion en el feed no lo tocan, de
    modo que la insignia siempre significa que un operador la concedio a mano.

    Devuelve ``{"user_id", "is_verified"}``. Un ``user_id`` inexistente responde
    404 en vez de crear nada.
    """
    if not social_feed.set_verified(
        session, user_id=payload.user_id, verified=bool(payload.verified)
    ):
        raise HTTPException(status_code=404, detail="Cuenta no encontrada.")
    return {"user_id": payload.user_id, "is_verified": bool(payload.verified)}


@app.post("/api/public/purge", response_model=dict)
def purge_public_submissions(
    dry_run: bool = False,
    session: Session = Depends(get_session),
    client: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    """Apply the full retention policy across every table that holds a UID.

    Requires the ``admin`` role. Covers portal submissions (withdrawn *and*
    never-withdrawn, past their window), internal request rows and their audit
    events, and stored counter readings. Idempotent: running it twice removes
    nothing the second time.

    With ``?dry_run=true`` nothing is deleted: the response counts what a real
    run *would* remove and sets ``dry_run: true``. Use it to preview before a
    real purge. The read-only preview holds the database write lock only for the
    count, so it is safe to run against a live database.
    """
    from .privacy import purge_expired_data

    report = purge_expired_data(session, dry_run=dry_run)
    logger.info(
        "Purga de retencion %s solicitada por %s: %s",
        "(simulacion)" if dry_run else "ejecutada",
        client.name,
        report.to_dict(),
    )
    return report.to_dict()


# --------------------------------------------------------------------------- #
# Public portal (unauthenticated, per-IP rate limited)
# --------------------------------------------------------------------------- #
def _form_true(value: object) -> bool:
    """Interpret an HTML checkbox value.

    A checkbox only sends its value when checked. We accept exactly the literal
    string ``"true"`` (the value the form sets) and nothing else, so a crafted
    ``"on"``/``"1"``/``"yes"`` cannot silently become consent.
    """
    return value == "true"


def _public_limit(request: Request, *, write: bool) -> HTMLResponse | None:
    """Apply the public per-IP limit. Returns an error page when exceeded."""
    ip = _client_ip(request)
    allowed, retry = (
        check_public_write(ip) if write else check_public_read(ip)
    )
    if allowed:
        return None
    return HTMLResponse(
        views.error_page(
            title="Demasiadas solicitudes",
            message=f"Has superado el limite temporal. Reintenta en {retry} segundos.",
            status=429,
        ),
        status_code=429,
        headers={"Retry-After": str(retry)},
    )


@app.get("/", response_class=HTMLResponse, name="home")
def home_endpoint(request: Request) -> Response:
    """Raiz ``/``: la experiencia principal del dominio es la app de ``/v2``.

    La app React vive montada en ``/v2`` (``BrowserRouter basename="/v2"``,
    assets en ``/v2/assets``), asi que servir el shell tambien en ``/`` dejaria
    la URL fuera del *basename* y romperia la navegacion. La redireccion
    conserva ruta base, enlaces y API sin duplicar la aplicacion.

    Es 307 (temporal) a proposito: un 301 queda cacheado en el navegador y
    haria irreversible la decision. La consola HTML historica sigue viva en
    ``/galaxy``.
    """
    query = request.url.query
    return RedirectResponse(url="/v2" + (f"?{query}" if query else ""), status_code=307)


@app.get("/index", response_class=HTMLResponse, include_in_schema=False)
def index_endpoint(request: Request) -> Response:
    """Alias de la raiz: misma entrada que ``/``."""
    query = request.url.query
    return RedirectResponse(url="/v2" + (f"?{query}" if query else ""), status_code=307)


@app.get("/comunidad", response_class=HTMLResponse)
def community_feed_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    """Comunidad (``/comunidad``): el muro completo de los jugadores.

    Es el feed de siempre, sin el filtro de cuentas verificadas: aqui si aparece
    lo que publica cualquier jugador. Comparte plantilla con la portada, para que
    las dos superficies no puedan divergir en tema ni en contrato de honestidad.
    """
    return _social_feed_response(request, session, official_only=False)


def _social_feed_response(
    request: Request, session: Session, *, official_only: bool
) -> HTMLResponse:
    """Render del feed social, con o sin el filtro de solo-oficiales."""
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, token = _account_user(request, session)
    chip = _user_chip(request, session)
    ok = request.query_params.get("ok", "")
    message, message_kind = _feed_message(ok)
    bell, unread = _bell(session, user)
    tab = request.query_params.get("tab", "general")
    if tab not in {"general", "videos", "comunicados"}:
        tab = "general"
    videos_only = tab == "videos" and not official_only
    if tab == "comunicados":
        official_only = True
    active_tab = "comunicados" if official_only else tab
    # El Salon de la Fama es de la portada, no del muro: se calcula solo para la
    # raiz. Un podio vacio es una lista vacia, y la vista lo pinta como tal.
    #
    # El calculo es decorativo, no una decision de seguridad: si la lectura
    # falla (esquema sin migrar, base bloqueada), la portada se sirve igual con
    # el podio en blanco. Tumbar la Home entera por un adorno seria peor que
    # mostrarlo vacio, y el estado vacio ya es honesto ("aun sin datos").
    hall = None
    if official_only:
        try:
            hall = hall_of_fame.podium(session)
        except Exception:  # noqa: BLE001 - adorno: nunca debe romper la portada
            logger.exception("No se pudo calcular el Salon de la Fama.")
            session.rollback()
            hall = {key: [] for key, _, _ in hall_of_fame.CATEGORIES}
    posts = social_feed.feed(
        session, official_only=official_only, videos_only=videos_only
    )
    # Comunidad es la superficie canonica del feed: tambien permite reaccionar,
    # comentar y seguir. Antes esas acciones solo vivian en /cuenta/feed, que
    # era una segunda pagina del mismo muro. Ahora hay una sola y esta es.
    social = None
    follow_map = None
    if user is not None:
        social = social_graph.social_counts_for(
            session, [int(p["id"]) for p in posts], viewer_id=user.id
        )
        for post in posts:
            entry = social.setdefault(int(post["id"]), {})
            entry["comment_list"] = social_graph.comments_for(session, int(post["id"]))
        author_ids = {
            int((p.get("author") or {}).get("id") or 0) for p in posts
        }
        author_ids.discard(0)
        follow_map = social_graph.following_map(
            session, viewer_id=user.id, ids=author_ids
        )
    return HTMLResponse(
        feed_page.feed_page(
            posts=posts,
            user=chip,
            csrf=csrf_token(token),
            provider_available=public_portal.has_authorized_provider(),
            allowed_regions=list(settings.allowed_regions),
            message=message,
            message_kind=message_kind,
            toasts=ticker.recent_toasts(session),
            nonce=getattr(getattr(request, "state", None), "csp_nonce", ""),
            social=social,
            can_interact=user is not None,
            notifications=bell,
            unread=unread,
            follow_targets=follow_map,
            official_only=official_only,
            weekly=clips.week_summary(session) if official_only else None,
            hall=hall,
            active_tab=active_tab,
            focus_composer=request.query_params.get("compose") == "1",
        )
    )


#: Mensajes de la portada, indexados por el parametro ``?ok=``. Se declaran una
#: sola vez para que la vista y el manejador no puedan divergir.
_FEED_MESSAGES: dict[str, tuple[str, str]] = {
    "publicado": ("Publicado en el feed.", "ok"),
    "borrado": ("Publicacion retirada.", "ok"),
    "vacio": ("La publicacion no puede estar vacia.", "warn"),
    "largo": ("La publicacion es demasiado larga (maximo 500 caracteres).", "warn"),
    "no_encontrada": ("No se encontro esa publicacion tuya.", "warn"),
    "sin_sesion": ("Entra en tu cuenta para publicar.", "warn"),
    "reaccionado": ("Hecho.", "ok"),
    "comentado": ("Comentario publicado.", "ok"),
    "a_ti_mismo": ("No puedes seguirte a ti mismo.", "warn"),
    "no_existe": ("Esa cuenta no existe.", "warn"),
    "seguido": ("Ahora sigues a esa cuenta.", "ok"),
    "dejado_de_seguir": ("Has dejado de seguir a esa cuenta.", "ok"),
}


def _feed_message(ok: str) -> tuple[str, str]:
    return _FEED_MESSAGES.get(ok, ("", ""))


def _feed_destination(code: str) -> str:
    """El muro tiene una sola pagina: toda accion vuelve a /comunidad."""
    return f"/comunidad?ok={code}"


@app.post("/cuenta/feed/publicar", response_class=HTMLResponse)
def feed_publish(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    body: str = Form(""),
    game_uid: str = Form(""),
    region: str = Form(""),
    media_url: str = Form(""),
    clip_url: str = Form(""),
    clip_seconds: int = Form(0),
    session: Session = Depends(get_session),
) -> Response:
    """Publica en el feed. Requiere sesion y CSRF, como el resto de escrituras.

    ``media_url`` y ``clip_url`` los produce el endpoint de subida; se validan
    otra vez en ``social_feed.publish`` (lista blanca de ``/static/uploads/``).
    Publicar es una interaccion real, asi que activa el referido si esta cuenta
    llego invitada.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect(_feed_destination("sin_sesion"))
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    week = clips.current_week() if clip_url else ""
    try:
        social_feed.publish(
            session,
            user=user,
            body=body,
            game_uid=game_uid,
            region=region,
            media_url=media_url,
            clip_url=clip_url,
            clip_seconds=clip_seconds,
            clip_week=week,
        )
    except social_feed.SocialError as exc:
        return _account_redirect(_feed_destination(exc.code))
    # Primera interaccion real: si esta cuenta fue invitada, el referente cobra.
    referrals.activate(session, user=user)
    session.commit()
    return _account_redirect(_feed_destination("publicado"))


@app.post("/cuenta/feed/subir", response_class=HTMLResponse)
async def feed_upload(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> Response:
    """Sube una imagen y devuelve su URL publica.

    El tipo se decide por los bytes, no por el nombre ni el ``Content-Type``:
    un ``.png`` con HTML dentro, servido desde este mismo origen, seria XSS
    almacenado contra la sesion del siguiente visitante. Ver
    :mod:`app.uploads`.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return JSONResponse({"ok": False, "code": "sin_sesion"}, status_code=401)
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    data = await file.read()
    try:
        url = uploads.store_image(
            data, raw_name=file.filename or "", upload_dir=_UPLOADS_DIR
        )
    except uploads.StorageError:
        return JSONResponse(
            {"ok": False, "code": "almacenamiento", "message": "No se pudo guardar el archivo."},
            status_code=503,
        )
    except uploads.UploadError as exc:
        return JSONResponse(
            {"ok": False, "code": exc.code, "message": exc.message}, status_code=400
        )
    return JSONResponse({"ok": True, "url": url})


@app.post("/cuenta/feed/subir-clip", response_class=HTMLResponse)
async def feed_upload_clip(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> Response:
    """Sube un clip de video y devuelve su URL publica.

    Igual que la imagen, el tipo se decide por los bytes. El cargador mide la
    duracion con ffprobe y recodifica los clips grandes. Ver :mod:`app.uploads`.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return JSONResponse({"ok": False, "code": "sin_sesion"}, status_code=401)
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    data = await file.read()
    try:
        url = await run_in_threadpool(
            uploads.store_video,
            data,
            raw_name=file.filename or "",
            upload_dir=_UPLOADS_DIR,
        )
    except uploads.StorageError:
        return JSONResponse(
            {"ok": False, "code": "almacenamiento", "message": "No se pudo guardar el archivo."},
            status_code=503,
        )
    except uploads.UploadError as exc:
        return JSONResponse(
            {"ok": False, "code": exc.code, "message": exc.message}, status_code=400
        )
    return JSONResponse({"ok": True, "url": url})


@app.post("/cuenta/feed/{post_id}/borrar", response_class=HTMLResponse)
def feed_delete(
    post_id: int,
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Retira una publicacion propia. Solo el autor puede hacerlo."""
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/comunidad?ok=sin_sesion")
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    ok = social_feed.delete_post(session, user=user, post_id=post_id)
    return _account_redirect(
        "/comunidad?ok=borrado" if ok else "/comunidad?ok=no_encontrada"
    )


@app.post("/cuenta/feed/{post_id}/me-gusta", response_class=HTMLResponse)
def feed_toggle_like(
    post_id: int,
    request: Request,
    kind: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Aplica la reaccion propia sobre una publicacion.

    ``kind`` es el tipo de reaccion ("like", "love", "fire"...). Sin el, se
    aplica el pulgar, que es la reaccion historica: el formulario sin JavaScript
    manda solo el token y sigue funcionando igual que antes.

    Escribe bajo ``/cuenta`` porque es el unico prefijo donde el navegador manda
    la cookie de cuenta (esta acotada a ese path por seguridad). Sin sesion no
    hay reaccion posible: no se inventa una identidad de invitado.

    Si la peticion viene de la interfaz optimista (``X-Requested-With: fetch``),
    responde JSON con el estado resultante (total, desglose y reaccion propia)
    en vez de redirigir: asi el cliente pinta el resumen exacto que quedo en el
    servidor sin recargar. Sin esa cabecera, redirige como siempre.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/comunidad?ok=sin_sesion")
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    try:
        state = social_graph.toggle_like(
            session, user=user, post_id=post_id, kind=kind
        )
    except social_graph.SocialGraphError as exc:
        return _account_redirect(f"/comunidad?ok={exc.code}")

    if request.headers.get("x-requested-with", "").lower() == "fetch":
        return JSONResponse(state)
    return _account_redirect("/comunidad?ok=reaccionado")


@app.post("/cuenta/feed/{post_id}/guardar", response_class=HTMLResponse)
def feed_toggle_save(
    post_id: int,
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Guarda o deja de guardar una publicacion, y devuelve el estado real.

    Igual que la reaccion: es una escritura, vive bajo ``/cuenta`` (donde el
    navegador manda la cookie de cuenta) y sin sesion no ocurre. La interfaz
    optimista manda ``X-Requested-With: fetch`` y recibe JSON con el total de
    guardados ya escritos, no una estimacion.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/comunidad?ok=sin_sesion")
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    try:
        state = social_graph.toggle_save(session, user=user, post_id=post_id)
    except social_graph.SocialGraphError as exc:
        return _account_redirect(f"/comunidad?ok={exc.code}")

    if request.headers.get("x-requested-with", "").lower() == "fetch":
        return JSONResponse(state)
    return _account_redirect("/comunidad?ok=guardado")


@app.post("/cuenta/feed/{post_id}/compartir", response_class=HTMLResponse)
def feed_record_share(
    post_id: int,
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Registra un compartido real de una publicacion.

    Este si cuenta sin sesion: compartir es un gesto que ocurre de verdad aunque
    quien lo hace no tenga cuenta, y el total que se devuelve es el medido en el
    servidor. La cookie de cuenta, cuando la hay, solo sirve para atribuir el
    gesto a esa cuenta; nunca para inventar una.

    El endpoint es ``POST`` y exige el token CSRF de la sesion cuando la hay,
    porque un ``GET`` que escribe se dispararia con un simple prefetch del
    navegador y contaria compartidos que nadie hizo.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    # Con sesion se exige CSRF; sin ella no hay token que verificar, y el gesto
    # se acepta igual (igual que el alta publica). Se limita por IP, que es lo
    # que de verdad frena el abuso.
    if user is not None and not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    try:
        state = social_graph.record_share(session, post_id=post_id, user=user)
    except social_graph.SocialGraphError as exc:
        return _account_redirect(f"/comunidad?ok={exc.code}")

    if request.headers.get("x-requested-with", "").lower() == "fetch":
        return JSONResponse(state)
    return _account_redirect("/comunidad?ok=compartido")


@app.post("/cuenta/feed/{post_id}/comentar", response_class=HTMLResponse)
def feed_add_comment(
    post_id: int,
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    body: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Comenta una publicacion. El filtro de moderacion corre en el servidor."""
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/comunidad?ok=sin_sesion")
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    try:
        social_graph.add_comment(session, user=user, post_id=post_id, body=body)
    except social_graph.SocialGraphError as exc:
        return _account_redirect(f"/comunidad?ok={exc.code}")
    return _account_redirect("/comunidad?ok=comentado")


@app.post("/cuenta/perfil/{user_id}/seguir", response_class=HTMLResponse)
def profile_follow(
    user_id: int,
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Sigue a otra cuenta. El contador se recalcula desde las aristas reales."""
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta?ok=sin_sesion")
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    try:
        social_graph.follow(session, follower=user, followee_id=user_id)
    except social_graph.SocialGraphError as exc:
        return _account_redirect(f"/cuenta?ok={exc.code}")
    return _account_redirect("/cuenta?ok=seguido")


@app.post("/cuenta/perfil/{user_id}/dejar-de-seguir", response_class=HTMLResponse)
def profile_unfollow(
    user_id: int,
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Deja de seguir a otra cuenta."""
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta?ok=sin_sesion")
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    social_graph.unfollow(session, follower=user, followee_id=user_id)
    return _account_redirect("/cuenta?ok=dejado_de_seguir")


@app.get("/cuenta/feed", response_class=HTMLResponse)
def feed_publish_page(request: Request) -> Response:
    """Alias historico: el unico muro es ``/comunidad``.

    Las acciones (publicar, reaccionar, comentar, borrar) siguen viviendo en
    ``/cuenta/feed/*``; solo la pagina de lectura se consolido para que no
    existan dos feeds distintos. Se conserva la query para que el aviso
    ``?ok=`` llegue al muro.
    """
    query = request.url.query
    target = "/comunidad" + (f"?{query}" if query else "")
    return RedirectResponse(url=target, status_code=308)


@app.get("/consulta", response_class=HTMLResponse)
def public_profile_page(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    """Public profile lookup page: type a UID, no registration.

    The page is static HTML plus one inline script (authorised by the CSP nonce)
    that calls ``POST /api/public/profile``. Nothing secret is embedded: the
    script knows only the same-origin path. The resolver's honest vocabulary is
    reflected in the copy, so a region is never presented as confirmed when it
    was only guessed.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    return HTMLResponse(
        galaxy_app.app_shell(
            nonce=getattr(request.state, "csp_nonce", ""),
            user=_user_chip(request, session),
            page="consulta",
            **_galaxy_uid_form(request),
        )
    )


@app.get("/sso/start")
def sso_start(request: Request) -> RedirectResponse:
    """Login del cliente de juego, no del portal de recompensas.

    Por defecto usa el callback web de pagostore: no abre Free Fire y deja el
    ``code`` en la URL. ``?flow=app`` conserva el esquema registrado
    ``gop100067://auth/`` para quien necesite copiar esa URL.
    """
    from .guests import sso
    from .wire.garena_link import PAGOSTORE_REDIRECT

    flow = request.query_params.get("flow") or "pagostore"
    if flow == "app":
        candidates: list[tuple[str, str]] = [(sso.DEFAULT_REDIRECT, "app")]
        redirect_uri, _ = sso.choose_redirect(candidates)
        return RedirectResponse(
            sso.auth_url("", redirect_uri=redirect_uri, json_mode=True),
            status_code=302,
            headers={"Cache-Control": "no-store"},
        )
    if flow == "android":
        # La APK registra gop100067://auth/ y recibe el code por intent.
        # Sin ``format=json`` Garena redirige al esquema en vez de devolver JSON.
        candidates = [(sso.DEFAULT_REDIRECT, "app")]
        redirect_uri, _ = sso.choose_redirect(candidates)
        return RedirectResponse(
            sso.auth_url("", redirect_uri=redirect_uri),
            status_code=302,
            headers={"Cache-Control": "no-store"},
        )
    if flow == "pagostore":
        candidates = [(PAGOSTORE_REDIRECT, "web")]
    elif flow == "facebook":
        candidates = [(PAGOSTORE_REDIRECT, "web")]
    else:
        candidates = [(sso.DEFAULT_REDIRECT, "discount")]
    redirect_uri, _ = sso.choose_redirect(candidates)
    return RedirectResponse(
        sso.auth_url("", redirect_uri=redirect_uri),
        status_code=302,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/sso/done", response_class=HTMLResponse)
def sso_done(request: Request) -> HTMLResponse:
    """Recibe el code del redirect web y lo deja listo para Potenciar cuenta.

    No canjea el code ni navega a la app: lo guarda en ``localStorage`` para
    que la pestaña de GRIID lo recoja. Así el diálogo "Abrir Free Fire" no
    puede quedarse con el único code.
    """
    nonce = getattr(request.state, "csp_nonce", "")
    return HTMLResponse(
        f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Garena autorizado · GRIID</title>
<style>
body{{margin:0;background:#0b0b0d;color:#f5f1e8;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:32rem;margin:12vh auto;padding:1.5rem}}
h1{{font-size:1.35rem;margin:0 0 .75rem}}
code{{display:block;overflow-wrap:anywhere;background:#1a1a20;border-radius:.6rem;padding:.8rem;margin:1rem 0}}
button{{background:#f3c969;color:#17140d;border:0;border-radius:.6rem;padding:.7rem 1rem;font:inherit;font-weight:700;margin:.25rem 0 1rem;cursor:pointer}}
button:active{{transform:scale(.98)}}
a{{color:#f3c969}}
</style>
</head>
<body>
<main>
<h1>Garena autorizó la cuenta</h1>
<p id="msg">Vuelve a GRIID; el código ya está guardado en este navegador.</p>
<code id="box">Esperando el código…</code>
<button type="button" id="copy">Copiar código</button>
<p><a href="/v2/perfil/potenciador">Volver a Potenciar cuenta</a></p>
</main>
<script nonce="{nonce}">
(function () {{
  const params = new URLSearchParams(
    location.search || location.hash.replace(/^#/, "")
  );
  const code = params.get("code") || "";
  if (!code) {{
    document.getElementById("msg").textContent =
      "No llegó ningún código. Genera un enlace nuevo desde Potenciar cuenta.";
    return;
  }}
  try {{
    localStorage.setItem("sso:pending", JSON.stringify({{
      code: code,
      redirect: location.origin + "/sso/done",
      at: Date.now()
    }}));
  }} catch (e) {{}}
  try {{
    navigator.clipboard?.writeText(code).catch(function () {{}});
  }} catch (e) {{}}
  document.getElementById("box").textContent = code;
  document.getElementById("msg").textContent =
    "Código guardado. Vuelve a GRIID y pulsa Vincular cuenta.";
  document.getElementById("copy").addEventListener("click", function () {{
    const done = function () {{
      document.getElementById("msg").textContent =
        "Código copiado. Vuelve a GRIID y pégalo en el campo.";
    }};
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(code).then(done).catch(function () {{
        document.getElementById("box").select?.();
      }});
    }} else {{
      const range = document.createRange();
      range.selectNodeContents(document.getElementById("box"));
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }}
  }});
}})();
</script>
</body>
</html>""",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/recibir-like")
def public_like_endpoint() -> RedirectResponse:
    """La página pública antigua se retiró; todo se hace en Potenciar cuenta."""
    return RedirectResponse("/v2/perfil/potenciador", status_code=302)


@app.get("/planes", response_class=HTMLResponse)
def plans_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    """Public pricing page (M75). Static HTML, no inline script.

    It publishes the official tiers and limits from ``app.plans`` (one source of
    truth) and only links to the payment gateway when the delivery is real and
    authorized. Otherwise the buttons are inert and the page says so.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    bell, unread = _bell(session, _account_user(request, session)[0])
    return HTMLResponse(
        plans_page.plans_page(
            nonce=getattr(request.state, "csp_nonce", ""),
            user=_user_chip(request, session),
            notifications=bell,
            unread=unread,
            delivered_24h=public_portal.count_delivered_last_24h(session),
        )
    )


@app.get("/u/{user_id}", response_class=HTMLResponse)
def public_profile_endpoint(
    user_id: int, request: Request, session: Session = Depends(get_session)
) -> Response:
    """Perfil publico de otra cuenta, estilo red social.

    Cualquiera puede mirarlo: es la cara publica que el directorio enlaza. Solo
    se pinta lo que la persona difundio al feed y las metricas reales del grafo.
    Un id inexistente responde 404 en vez de inventar un perfil.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited

    person = session.get(User, int(user_id))
    if person is None:
        raise HTTPException(status_code=404, detail="Perfil no encontrado.")

    viewer, token = _account_user(request, session)
    csrf = csrf_token(token) if token else ""

    # Perfil restringido: terceros ven un aviso, nunca la ficha. El dueno si
    # entra a la suya (no tendria sentido esconderle sus propios datos). La
    # decision se toma aqui, antes de leer publicaciones, para no filtrar ni un
    # titulo de lo que la persona quiso reservar.
    is_owner = bool(viewer and viewer.id == person.id)
    if bool(person.is_private) and not is_owner:
        bell, unread = _bell(session, viewer)
        return HTMLResponse(
            community_pages.profile_restricted_page(
                profile={
                    "id": person.id,
                    "display_name": person.display_name,
                    "avatar": person.avatar or "",
                    "frame": accounts.visible_frame(person.frame or "", bool(person.is_verified)),
                },
                viewer=viewer.to_dict() if viewer else None,
                notifications=bell,
                unread=unread,
            ),
            status_code=200,
        )

    following = bool(
        viewer
        and viewer.id != person.id
        and social_graph.is_following(
            session, follower_id=viewer.id, followee_id=person.id
        )
    )
    posts = social_feed.posts_for_user(session, person.id)
    counts = social_graph.social_counts_for(
        session,
        [int(p["id"]) for p in posts],
        viewer_id=viewer.id if viewer else None,
    )
    stats = social_feed.counts_for_user(session, person.id)
    person_rank, _score = ranks.rank_for_user(session, person.id)
    bell, unread = _bell(session, viewer)
    return HTMLResponse(
        community_pages.profile_public_page(
            profile={
                "id": person.id,
                "display_name": person.display_name,
                "first_name": person.first_name,
                "email": person.email,
                "avatar": person.avatar or "",
                "frame": accounts.visible_frame(person.frame or "", bool(person.is_verified)),
                "cover": person.cover or "",
                "bio": person.bio or "",
                "is_verified": bool(person.is_verified),
                "handle": accounts.public_handle_for(person),
            },
            rank={
                "key": person_rank.key,
                "label": person_rank.label,
                "color": person_rank.color,
            },
            stats=stats,
            posts=posts,
            social=counts,
            viewer=viewer.to_dict() if viewer else None,
            is_following=following,
            csrf=csrf,
            notifications=bell,
            unread=unread,
        )
    )


@app.get("/perfiles", response_class=HTMLResponse)
def profiles_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    """Perfiles: una sola página canónica con portada, métricas y pestañas.

    Antes era un alias a ``/#perfiles``, una segunda vista dentro de la consola.
    Ahora es la sección real: si hay sesión muestra la ficha de la cuenta con
    Publicaciones, Media/Videos, Información y Actividad; sin sesión muestra una
    ficha de invitado que invita a crear cuenta. ``/u/<id>`` sigue siendo el
    perfil público de otra persona.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    notifications = None
    unread = 0
    csrf = ""
    referral = None
    social = None
    missions_data = None
    posts: list[dict] = []
    if user is not None:
        notifications, unread = _bell(session, user)
        csrf = csrf_token(token)
        referral = referrals.stats_for(session, user)
        social = social_feed.counts_for_user(session, user.id)
        missions.credit_instant(session, user.id, "d_explorador")
        missions_data = missions.snapshot(session, user.id)
        posts = social_feed.posts_for_user(session, user.id)

    return HTMLResponse(
        galaxy_app.profiles_page(
            nonce=getattr(request.state, "csp_nonce", ""),
            credits=int(user.credits_balance) if user else None,
            user=_user_chip(request, session),
            referral=referral,
            social=social,
            recent=_recent_activity(session),
            missions_data=missions_data,
            csrf=csrf,
            feed_posts=posts,
            notifications=notifications,
            unread=unread,
        )
    )


@app.get("/directorio", response_class=HTMLResponse)
def profiles_directory(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    """Directorio publico de cuentas oficiales. Lectura, sin sesion.

    Solo lista cuentas con la insignia ya concedida por un operador: no hay
    perfiles de relleno. Con sesion, cada tarjeta ofrece seguir a las demas.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, token = _account_user(request, session)
    bell, unread = _bell(session, user)
    return HTMLResponse(
        community_pages.directory_page(
            session=session,
            user=user.to_dict() if user else None,
            csrf=csrf_token(token) if token else "",
            notifications=bell,
            unread=unread,
            nonce=getattr(getattr(request, "state", None), "csp_nonce", ""),
        )
    )


@app.get("/historial", response_class=HTMLResponse)
def history_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    """Historial propio: solicitudes y creditos. Sin sesion, invita a entrar."""
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    news = _history_news(session)
    if user is None:
        return HTMLResponse(community_pages.history_page(news=news))
    return HTMLResponse(
        community_pages.history_page(
            user=user.to_dict(),
            history=history.for_user(session, user),
            ledger=_account_ledger(session, user),
            notifications=bell,
            unread=unread,
            stats=_history_stats(session, user),
            news=news,
        )
    )


def _history_stats(session: Session, user: User) -> dict:
    """Cifras reales de la cuenta para la cabecera cinematografica.

    Cada numero sale de una fila que existe; ninguno es un valor de adorno. Los
    seguidores se cuentan de las aristas reales, no de una columna declarada.
    """
    counts = social_feed.counts_for_user(session, int(user.id))
    return {
        "requests": len(history.for_user(session, user)),
        "movements": _account_movement_count(session, user),
        "credits": int(user.credits_balance or 0),
        "followers": counts.get("followers", 0),
    }


def _history_news(session: Session) -> list[dict]:
    """Novedades reales para la cinta en vivo.

    Se toman los ultimos comunicados oficiales (publicaciones de cuentas
    verificadas) y, si faltan, la cuenta oficial como titular. Nunca se inventa
    un titular: si no hay ningun hecho, la lista vuelve vacia y la cinta no se
    pinta.
    """
    items: list[dict] = []
    for post in social_feed.feed(session, limit=4, official_only=True):
        author = (post.get("author") or {}).get("display_name") or "GRIID"
        body = " ".join(str(post.get("body") or "").split())
        if not body:
            continue
        items.append(
            {
                "icon": "spark",
                "title": author,
                "text": body[:120] + ("…" if len(body) > 120 else ""),
            }
        )
    # Actividad reciente real, ya anonimizada por ``ticker`` (region, UID
    # enmascarado y hora): da sensacion de movimiento sin publicar quien pidio.
    for row in ticker.recent_toasts(session, limit=3):
        region = row.get("region") or ""
        items.append(
            {
                "icon": "bolt",
                "title": region or "Comunidad",
                "text": f"pedido de {int(row.get('amount', 0)):,} likes · "
                f"UID {row.get('uid', '')} · {row.get('when', '')}".replace(",", "."),
            }
        )
    if not items:
        official = session.execute(
            select(User).where(User.email == seed.OFFICIAL_EMAIL)
        ).scalar_one_or_none()
        if official is not None:
            items.append(
                {
                    "icon": "crown",
                    "title": official.display_name or "GRIID",
                    "text": "Cuenta oficial activa. Publica tus partidas y sigue "
                    "tu actividad aqui.",
                }
            )
    return items


@app.get("/buscar", response_class=HTMLResponse)
def search_endpoint(
    request: Request,
    q: str = Query("", max_length=80),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Buscador global. Publico, de solo lectura, sin JavaScript.

    Indexa solo lo que existe: las paginas del sitio, el catalogo de
    herramientas, los objetos del catalogo real y las cuentas con insignia
    oficial. Sin coincidencias lo dice; nunca rellena con resultados inventados.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    galaxy = get_galaxy_service()
    catalog_ready = bool(galaxy.catalog.available)
    items: list[dict] = []
    if q.strip() and catalog_ready:
        found, _total = galaxy.catalog.search(q, limit=6)
        items = [galaxy.catalog.enrich(item.item_id, slot=item.slot) for item in found]
    people = _search_people(session, q)
    return HTMLResponse(
        search_page.search_page(
            query=q,
            pages=search_page.search_pages(q) if q.strip() else list(search_page.SITE_INDEX),
            tools=search_page.search_tools(q),
            items=items,
            people=people,
            user=_user_chip(request, session),
            notifications=bell,
            unread=unread,
        )
    )


def _search_people(session: Session, query: str, *, limit: int = 6) -> list[dict]:
    """Cuentas oficiales cuyo apodo coincide con la consulta.

    Reutiliza el mismo criterio que el directorio (``verified_accounts``): solo
    aparecen cuentas con la insignia que concede un operador. Un perfil privado
    sale con su nombre y sin datos reservados.
    """
    if not query.strip():
        return []
    from .profile_page import nickname_for

    needle = search_page._fold(query)
    out: list[dict] = []
    for person in community_pages.verified_accounts(session, limit=60):
        name = nickname_for(
            {"display_name": person.display_name, "first_name": person.first_name}
        )
        if needle not in search_page._fold(name):
            continue
        meta = "Cuenta oficial"
        if person.country:
            meta += f" · {person.country}"
        if person.is_private:
            meta += " · Perfil restringido"
        out.append({"id": person.id, "name": name, "meta": meta})
        if len(out) >= limit:
            break
    return out


@app.get("/soporte", response_class=HTMLResponse)
def support_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    """Soporte: preguntas frecuentes y estado real del proveedor."""
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    return HTMLResponse(
        community_pages.support_page(
            provider_available=public_portal.has_authorized_provider(),
            notifications=bell,
            unread=unread,
        )
    )


@app.get("/herramientas", response_class=HTMLResponse)
def tools_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    """Pagina de herramientas y APKs propios (M85). Estatica, sin script inline.

    Publica el catalogo desde ``app.tools_page.TOOLS`` (fuente unica de verdad) y
    declara el estado real de cada herramienta. Mientras no exista un binario
    publicado, no se ofrece ninguna descarga: la pagina informa del estado
    "En desarrollo / Proximamente" en lugar de simular una entrega.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    return HTMLResponse(
        tools_page.tools_page(
            nonce=getattr(request.state, "csp_nonce", ""),
            user=_user_chip(request, session),
        )
    )


# --------------------------------------------------------------------------- #
# M86 — Cuentas de usuario, creditos y envio gratuito
# --------------------------------------------------------------------------- #
#: Cookie de sesion del usuario final. Path-scoped a ``/cuenta`` para que no se
#: envie a ninguna otra superficie. El perfil vive dentro de esa ruta
#: (``/cuenta/perfil``) justamente para no tener que ampliar el alcance.
_ACCOUNT_COOKIE = "likes999_user"

#: Limite de intentos de acceso por IP, para frenar la fuerza bruta.
_ACCOUNT_LOGIN_LIMIT = 10


def _account_user(request: Request, session: Session) -> tuple[User | None, str]:
    """Resuelve la cuenta desde la cookie firmada. Devuelve ``(user, token)``."""
    token = request.cookies.get(_ACCOUNT_COOKIE) or ""
    subject = verify_session(token)
    user_id = accounts.user_id_from_subject(subject)
    if user_id is None:
        return None, token
    return accounts.get_user(session, user_id), token


def _user_chip(request: Request, session: Session) -> dict | None:
    """Datos minimos para el chip de sesion, o ``None`` sin sesion.

    Solo se copian los campos que el chip pinta. Pasar el ORM entero a la capa
    de plantillas invitaba a leer atributos que no hacen falta, y este helper
    deja explicito que el chip no necesita ni el email ni el saldo.
    """
    user, _ = _account_user(request, session)
    if user is None:
        return None
    from . import mod_ops

    mute = mod_ops.mute_state(user)
    return {
        "id": int(user.id),
        "display_name": user.display_name or "",
        "first_name": user.first_name or "",
        "email": user.email or "",
        "avatar": user.avatar or "",
        "cover": user.cover or "",
        "frame": accounts.visible_frame(user.frame or "", bool(user.is_verified)),
        "bio": user.bio or "",
        "is_verified": bool(user.is_verified),
        "is_moderator": bool(user.is_moderator),
        "muted": bool(mute["muted"]),
        "mute_reason": mute["reason"],
        "mute_seconds_left": mute["seconds_left"],
    }


def _bell(session: Session, user: User | None) -> tuple[list[dict] | None, int]:
    """Avisos y no leidos para la campanita del armazon, o ``(None, 0)``.

    Solo se calcula con sesion: a un visitante no le corresponde ninguna
    campana. Se resuelve una sola vez por respuesta y se pasa a la vista, para
    que ``collect`` no se ejecute dos veces por pagina.
    """
    if user is None:
        return None, 0
    return notifications_mod.collect(session, user.id), notifications_mod.unread_count(
        session, user.id
    )


def _account_ledger(session: Session, user: User, limit: int = 25) -> list[dict]:
    """Ultimos movimientos de creditos, mas recientes primero."""
    rows = (
        session.execute(
            select(CreditLedger)
            .where(CreditLedger.user_id == user.id)
            .order_by(CreditLedger.id.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return [
        {
            "reason": row.reason,
            "amount": int(row.amount or 0),
            "balance_after": int(row.balance_after or 0),
            "created_at": row.created_at.strftime("%Y-%m-%d %H:%M")
            if row.created_at
            else "",
        }
        for row in rows
    ]


def _account_movement_count(session: Session, user: User) -> int:
    """Cuantos movimientos de credito tiene la cuenta, en total.

    Se cuenta en la base y no con ``len(ledger)``: el historial que se pinta va
    limitado, y usarlo como total mostraria "25 movimientos" a quien tenga 300.
    """
    return int(
        session.execute(
            select(func.count())
            .select_from(CreditLedger)
            .where(CreditLedger.user_id == user.id)
        ).scalar_one()
        or 0
    )


def _account_redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=303)


def _set_account_cookie(response: Response, user: User) -> None:
    token = create_session(
        accounts.subject_for(user),
        ttl_seconds=settings.account_session_ttl_seconds,
    )
    response.set_cookie(
        _ACCOUNT_COOKIE,
        token,
        max_age=settings.account_session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )


@app.get("/explorar", response_class=HTMLResponse)
def explore_endpoint(
    request: Request,
    q: str = Query("", max_length=80),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Explorar: punto de entrada real a clips, creadores y secciones."""
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    people = [
        {
            "id": int(person.id),
            "name": profile_page.nickname_for(
                {"display_name": person.display_name, "first_name": person.first_name}
            ),
            "avatar": str(person.avatar or ""),
        }
        for person in community_pages.verified_accounts(session, limit=8)
    ]
    return HTMLResponse(
        griid2_pages.explore_page(
            user=_user_chip(request, session),
            notifications=bell,
            unread=unread,
            query=q,
            people=people,
            clips=social_feed.feed(session, limit=4, videos_only=True),
            missions_data=missions.snapshot(session, user.id) if user is not None else None,
            catalog=missions.MISSIONS,
        )
    )


@app.get("/publicar")
def publish_endpoint() -> RedirectResponse:
    """Publicar reutiliza el compositor real de Comunidad."""
    return RedirectResponse("/comunidad?compose=1", status_code=303)


@app.get("/monedas")
def coins_endpoint() -> RedirectResponse:
    """Monedas es el monedero real de la cuenta."""
    return RedirectResponse("/cuenta", status_code=303)


@app.get("/misiones", response_class=HTMLResponse)
def missions_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, token = _account_user(request, session)
    bell, unread = _bell(session, user)
    snapshot = missions.snapshot(session, user.id) if user is not None else None
    ok = request.query_params.get("ok") == "1"
    error = request.query_params.get("error", "")
    notice, notice_kind = ("", "")
    if ok:
        notice, notice_kind = ("Recompensa acreditada en tu monedero.", "ok")
    elif error:
        notice, notice_kind = (
            "No se pudo cobrar: la misión no está completa, ya fue cobrada o no existe.",
            "bad",
        )
    return HTMLResponse(
        griid2_pages.missions_page(
            user=_user_chip(request, session),
            missions_data=snapshot,
            csrf=csrf_token(token) if user is not None else "",
            notifications=bell,
            unread=unread,
            notice=notice,
            notice_kind=notice_kind,
            catalog=missions.MISSIONS,
        )
    )


@app.post("/misiones/cobrar")
def missions_claim_form(
    request: Request,
    mission_key: str = Form(""),
    csrf_token: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Cobro de misión desde la página, sin JavaScript."""
    user, token = _account_user(request, session)
    if user is None:
        return RedirectResponse("/cuenta/entrar", status_code=303)
    if not verify_csrf(token, csrf_token):
        return RedirectResponse("/misiones?error=csrf", status_code=303)
    try:
        missions.claim(session, user.id, mission_key)
    except missions.MissionError as exc:
        return RedirectResponse(f"/misiones?error={quote(exc.code)}", status_code=303)
    return RedirectResponse("/misiones?ok=1", status_code=303)


@app.get("/notificaciones", response_class=HTMLResponse)
def notifications_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    items = notifications_mod.collect(session, user.id) if user is not None else None
    return HTMLResponse(
        griid2_pages.notifications_page(
            user=_user_chip(request, session),
            items=items,
            notifications=bell,
            unread=unread,
        )
    )


@app.get("/torneos", response_class=HTMLResponse)
def tournaments_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    return HTMLResponse(
        griid2_pages.tournaments_page(
            user=_user_chip(request, session), notifications=bell, unread=unread
        )
    )


@app.get("/recompensas", response_class=HTMLResponse)
def rewards_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    return HTMLResponse(
        griid2_pages.rewards_page(
            user=_user_chip(request, session),
            balance=int(user.credits_balance) if user is not None else None,
            missions_data=missions.snapshot(session, user.id) if user is not None else None,
            notifications=bell,
            unread=unread,
        )
    )


@app.get("/servicios", response_class=HTMLResponse)
def services_endpoint(
    request: Request, session: Session = Depends(get_session)
) -> HTMLResponse:
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    return HTMLResponse(
        griid2_pages.services_page(
            user=_user_chip(request, session), notifications=bell, unread=unread
        )
    )


@app.get("/cuenta", response_class=HTMLResponse)
def account_home(
    request: Request,
    session: Session = Depends(get_session),
) -> Response:
    """Alta si no hay sesion; panel del usuario si la hay."""
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return HTMLResponse(
            account_page.register_page(
                csrf=csrf_token(token),
                nonce=getattr(request.state, "csp_nonce", ""),
            )
        )

    allowed, reason, remaining = credits.can_send(user)
    bell, unread = _bell(session, user)
    return HTMLResponse(
        account_page.account_page(
            nonce=getattr(request.state, "csp_nonce", ""),
            csrf=csrf_token(token),
            user=user.to_dict(),
            can_send=allowed,
            reason=reason,
            remaining=remaining,
            ledger=_account_ledger(session, user),
            history=history.for_user(session, user),
            notifications=bell,
            unread=unread,
            referral=referrals.stats_for(session, user),
        )
    )


@app.get("/cuenta/ajustes", response_class=HTMLResponse)
def account_settings(
    request: Request,
    session: Session = Depends(get_session),
) -> Response:
    """Pantalla dedicada de Ajustes (M99). Sustituye al menu hamburguesa.

    Es publica a proposito: sin sesion agrupa los mismos accesos y ofrece el
    alta, en vez de esconder media pantalla. Cada fila enlaza a una pagina real.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, _token = _account_user(request, session)
    bell, unread = _bell(session, user)
    return HTMLResponse(
        settings_page.settings_page(
            user=_user_chip(request, session),
            notifications=bell,
            unread=unread,
        )
    )


@app.get("/cuenta/perfil", response_class=HTMLResponse)
def profile_home(
    request: Request,
    session: Session = Depends(get_session),
) -> Response:
    """Mi perfil (M88). Requiere sesion: sin ella se manda al alta.

    La pagina se "desbloquea" al crear la cuenta, como pidio el usuario: no hay
    perfil publico, porque no hay nada que mostrar de alguien que no ha entrado.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta")

    ledger = _account_ledger(session, user)
    allowed, reason, remaining = credits.can_send(user)
    message, message_kind = _profile_message(request.query_params.get("ok", ""))
    user_rank, rank_score = ranks.rank_for_user(session, user.id)
    missing, span = ranks.progress_to_next(rank_score)
    bell, unread = _bell(session, user)
    return HTMLResponse(
        profile_page.profile_page(
            csrf=csrf_token(token),
            user=user.to_dict(),
            balance=int(user.credits_balance or 0),
            movements=_account_movement_count(session, user),
            ledger=ledger,
            can_send=allowed,
            reason=profile_page.describe_send_state(allowed, reason, remaining),
            message=message,
            message_kind=message_kind,
            social=social_feed.counts_for_user(session, user.id),
            rank={"key": user_rank.key, "label": user_rank.label, "color": user_rank.color},
            rank_score=rank_score,
            rank_missing=missing,
            rank_span=span,
            notifications=bell,
            unread=unread,
        )
    )


@app.get("/cuenta/sesiones", response_class=HTMLResponse)
def account_sessions(
    request: Request,
    session: Session = Depends(get_session),
) -> Response:
    """Sesiones y dispositivos (M96). Requiere sesion: sin ella se manda al alta.

    Solo hay una sesion que mostrar, la de este navegador. La pagina lo explica
    en vez de inventar una lista de dispositivos que el sistema no registra.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta")

    return HTMLResponse(
        sessions_page.sessions_page(
            nonce=getattr(request.state, "csp_nonce", ""),
            csrf=csrf_token(token),
            user=user.to_dict(),
            expires_at=session_expiry(token),
        )
    )


@app.post("/cuenta/perfil/avatar", response_class=HTMLResponse)
def profile_set_avatar(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    avatar: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Guarda el avatar elegido. Protegido por CSRF, como el resto de escrituras."""
    token = request.cookies.get(_ACCOUNT_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    user, _ = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta")

    ok = accounts.set_avatar(session, user, avatar)
    return _account_redirect(
        "/cuenta/perfil?ok=avatar" if ok else "/cuenta/perfil?ok=avatar_invalido"
    )


@app.post("/cuenta/perfil/marco", response_class=HTMLResponse)
def profile_set_frame(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    frame: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Guarda el marco de avatar elegido. Protegido por CSRF, como el avatar.

    Enviar el campo vacio quita el marco: es una eleccion valida, no un error.
    """
    token = request.cookies.get(_ACCOUNT_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    user, _ = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta")

    ok = accounts.set_frame(session, user, frame)
    return _account_redirect(
        "/cuenta/perfil?ok=marco" if ok else "/cuenta/perfil?ok=marco_invalido"
    )


@app.post("/cuenta/perfil/portada", response_class=HTMLResponse)
def profile_set_cover(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    cover: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Guarda la portada elegida. Protegido por CSRF, como el avatar."""
    token = request.cookies.get(_ACCOUNT_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    user, _ = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta")

    ok = accounts.set_cover(session, user, cover)
    return _account_redirect(
        "/cuenta/perfil?ok=portada" if ok else "/cuenta/perfil?ok=portada_invalida"
    )


@app.post("/cuenta/perfil/bio", response_class=HTMLResponse)
def profile_set_bio(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    bio: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Guarda la descripcion. Vacia es valido: vuelve a la de fabrica."""
    token = request.cookies.get(_ACCOUNT_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    user, _ = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta")

    try:
        accounts.set_bio(session, user, bio)
    except accounts.AccountError:
        session.rollback()
        return _account_redirect("/cuenta/perfil?ok=bio_invalida")
    return _account_redirect("/cuenta/perfil?ok=bio")


@app.post("/cuenta/perfil/datos", response_class=HTMLResponse)
def profile_set_card(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    country: str = Form(""),
    play_style: str = Form(""),
    main_mode: str = Form(""),
    squad: str = Form(""),
    game_uid: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Guarda la ficha de jugador. Cada campo se valida contra su catalogo."""
    token = request.cookies.get(_ACCOUNT_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    user, _ = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta")

    try:
        accounts.set_player_card(
            session,
            user,
            country=country,
            play_style=play_style,
            main_mode=main_mode,
            squad=squad,
            game_uid=game_uid,
        )
    except accounts.AccountError:
        session.rollback()
        return _account_redirect("/cuenta/perfil?ok=datos_invalidos")
    return _account_redirect("/cuenta/perfil?ok=datos")


#: Mensajes de retorno de ``/perfil``, por clave corta de la query. Se traduce en
#: el servidor y no se refleja nunca el texto de la query en la pagina.
_PROFILE_MESSAGES: dict[str, tuple[str, str]] = {
    "avatar": ("Avatar actualizado.", "ok"),
    "avatar_invalido": ("Ese avatar no existe en la coleccion.", "warn"),
    "portada": ("Portada actualizada.", "ok"),
    "portada_invalida": ("Esa portada no existe en la coleccion.", "warn"),
    "bio": ("Descripcion guardada.", "ok"),
    "bio_invalida": ("Esa descripcion no esta permitida en la comunidad.", "warn"),
    "datos": ("Ficha de jugador actualizada.", "ok"),
    "datos_invalidos": ("El nombre de escuadra no esta permitido.", "warn"),
    "marco": ("Marco actualizado.", "ok"),
    "marco_invalido": ("Ese marco no existe en la coleccion.", "warn"),
    "privacidad": ("Perfil restringido: tu ficha ya no se muestra a terceros.", "ok"),
    "publico": ("Perfil publico: tu ficha vuelve a mostrarse a terceros.", "ok"),
}


def _profile_message(key: str) -> tuple[str, str]:
    return _PROFILE_MESSAGES.get(key, ("", ""))


@app.post("/cuenta/perfil/privacidad", response_class=HTMLResponse)
def profile_set_private(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    private: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Restringe o publica el perfil. El campo ``private`` lleva el estado destino."""
    token = request.cookies.get(_ACCOUNT_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    user, _ = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta")

    now_private = accounts.set_private(session, user, private)
    return _account_redirect("/cuenta/perfil?ok=" + ("privacidad" if now_private else "publico"))


@app.get("/cuenta/entrar", response_class=HTMLResponse)
def account_login_form(
    request: Request,
    session: Session = Depends(get_session),
) -> Response:
    """Formulario de acceso. Con sesion ya abierta, redirige al panel."""
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    user, token = _account_user(request, session)
    if user is not None:
        return _account_redirect("/cuenta")
    return HTMLResponse(
        account_page.login_page(
            csrf=csrf_token(token),
            nonce=getattr(request.state, "csp_nonce", ""),
        )
    )


# --------------------------------------------------------------------------- #
# Google Sign-In (M101)
# --------------------------------------------------------------------------- #
#: Cookie temporal que guarda el ``state`` y el ``code_verifier`` del flujo de
#: Google. Es efimera (vive unos minutos) y ``HttpOnly``: el navegador la
#: devuelve en el callback sin que ningun script pueda leerla.
_GOOGLE_FLOW_COOKIE = "likes999_goflow"

#: Cuanto dura el viaje de ida y vuelta a Google. Corto a proposito: es el
#: tiempo que se le da a la persona para elegir su cuenta.
_GOOGLE_FLOW_TTL = 600


def _google_redirect_uri(request: Request) -> str:
    """URI de redireccion que debe coincidir con la registrada en Google.

    Se prefiere el origen configurado (``LIKES999_PUBLIC_BASE_URL``) porque
    detras del proxy de Render la peticion interna no siempre refleja el host
    publico. Sin configuracion se usa el origen de la propia peticion.
    """
    base = settings.google_redirect_base
    if not base:
        base = str(request.base_url).rstrip("/")
    return f"{base}/cuenta/google/callback"


def _pkce_pair() -> tuple[str, str]:
    """Genera ``(verifier, challenge)`` para PKCE (S256)."""
    verifier = secrets.token_urlsafe(48)
    digest = sha256(verifier.encode("ascii")).digest()
    challenge = urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def _google_error_redirect(code: str) -> RedirectResponse:
    """Vuelve al acceso con un aviso legible, sin exponer el detalle tecnico."""
    return _account_redirect(f"/cuenta/entrar?google={quote(code)}")


@app.get("/cuenta/google", response_class=HTMLResponse)
def account_google_start(
    request: Request,
    next: str = Query("", alias="next"),
) -> Response:
    """Inicia el acceso con Google.

    Construye la URL de autorizacion con PKCE y un ``state`` aleatorio que viaja
    en una cookie ``HttpOnly``: al volver, el callback comprueba que coincide.
    Ese doble amarre (state + verifier) es lo que impide que un ``code`` ajeno
    se canjee desde otro navegador.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    if not settings.google_oauth_enabled:
        return _google_error_redirect("no_configurado")

    state = secrets.token_urlsafe(24)
    verifier, challenge = _pkce_pair()
    # ``next`` solo se acepta si es una ruta interna: un destino absoluto seria
    # un redirect abierto. Se sanea a una barra inicial.
    target = next if next.startswith("/") and not next.startswith("//") else "/cuenta"

    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": _google_redirect_uri(request),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    authorize_url = settings.google_auth_uri + "?" + urlencode(params)

    response = _account_redirect(authorize_url)
    # El state, el verifier y el destino viajan juntos y firmados por el propio
    # servidor en la cookie. Firmar evita que un tercero inyecte un verifier.
    payload = f"{state}|{verifier}|{target}"
    response.set_cookie(
        _GOOGLE_FLOW_COOKIE,
        create_session(payload, ttl_seconds=_GOOGLE_FLOW_TTL),
        max_age=_GOOGLE_FLOW_TTL,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )
    return response


@app.get("/cuenta/google/callback", response_class=HTMLResponse)
def account_google_callback(
    request: Request,
    code: str = Query(""),
    state: str = Query(""),
    error: str = Query(""),
    session: Session = Depends(get_session),
) -> Response:
    """Callback de Google: valida el state, canjea el codigo y abre sesion."""
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    if not settings.google_oauth_enabled:
        return _google_error_redirect("no_configurado")

    if error:
        # El usuario cancelo o Google denego el consentimiento: se informa sin
        # tratarlo como un fallo del sistema.
        return _google_error_redirect("cancelado")

    flow_token = request.cookies.get(_GOOGLE_FLOW_COOKIE) or ""
    payload = verify_session(flow_token)
    if not payload:
        return _google_error_redirect("expirado")
    parts = payload.split("|")
    if len(parts) != 3:
        return _google_error_redirect("expirado")
    expected_state, verifier, target = parts

    if not state or not hmac.compare_digest(state, expected_state):
        # Un state que no coincide es un intento de CSRF o una cookie robada.
        return _google_error_redirect("estado_invalido")
    if not code:
        return _google_error_redirect("sin_codigo")

    redirect_uri = _google_redirect_uri(request)
    try:
        tokens = google_auth.exchange_code(
            code=code, redirect_uri=redirect_uri, code_verifier=verifier
        )
    except google_auth.GoogleAuthError as exc:
        logger.warning("Fallo el canje de Google: %s", exc.code)
        return _google_error_redirect(exc.code)

    id_token = str(tokens.get("id_token", "") or "")
    try:
        claims = google_auth.verify_id_token(id_token)
    except google_auth.GoogleAuthError as exc:
        logger.warning("Fallo la verificacion del token de Google: %s", exc.code)
        return _google_error_redirect(exc.code)

    identity = google_auth.claims_identity(claims)
    try:
        user, is_new = accounts.login_with_google(
            session,
            sub=identity["sub"],
            email=identity["email"],
            display_name=identity["name"],
        )
    except accounts.AccountError as exc:
        session.rollback()
        return _google_error_redirect(exc.code)

    # Antifraude: se aplica el mismo tope de altas por IP que en el registro con
    # contrasena. Si el host ya creo demasiadas cuentas, no se acredita esta.
    if is_new:
        try:
            antifraud.guard_registration(
                session, ip=_client_ip(request), device_fingerprint=_device_fingerprint(request)
            )
        except antifraud.AntifraudError as exc:
            session.rollback()
            logger.info("Alta con Google frenada por antifraude: %s", exc.message)
            return _google_error_redirect("limite")
        if _device_fingerprint(request):
            user.device_fingerprint = _device_fingerprint(request)
        if _client_ip(request):
            user.signup_ip = _client_ip(request)[:64]
        session.commit()

    response = _account_redirect(target if target.startswith("/") else "/cuenta")
    _set_account_cookie(response, user)
    # La cookie de flujo ya no sirve: se borra para que el state no se reutilice.
    response.delete_cookie(_GOOGLE_FLOW_COOKIE, path="/")
    logger.info("Acceso con Google (id %s, nueva %s)", user.id, is_new)
    return response


def _consent_given(value: str) -> bool:
    """True si el alta trae el consentimiento marcado.

    La casilla del navegador es una ayuda, no una garantia: el cliente puede
    saltarse el ``required``. Por eso el valor se comprueba aqui, en el servidor,
    que es el unico punto que no se puede eludir.
    """
    return str(value or "").strip().lower() in {"si", "sí", "1", "true", "on", "yes"}


@app.post("/cuenta/registro", response_class=HTMLResponse)
def account_register(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    first_name: str = Form(""),
    last_name: str = Form(""),
    display_name: str = Form(""),
    referral: str = Form(""),
    terms: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Crea la cuenta, acredita el bono de bienvenida y abre sesion.

    Si llega un codigo de referido valido (``referral``), el invitado recibe su
    bono extra. La huella de dispositivo se toma de una cabecera opaca que pone
    el cliente: no es un dato personal, solo sirve para no acreditar dos cuentas
    del mismo aparato.

    El consentimiento (``terms``) se comprueba aqui, no solo con el ``required``
    del navegador: una casilla que el cliente puede saltarse no es un
    consentimiento. Sin el, no se crea la cuenta.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    # Sin sesion previa no puede existir un token CSRF valido: el registro es un
    # endpoint anonimo, como el login de administracion. La proteccion real de
    # esta ruta es el limite de peticiones por IP.
    csrf = csrf_token(request.cookies.get(_ACCOUNT_COOKIE) or "")
    nonce = getattr(request.state, "csp_nonce", "")

    if not _consent_given(terms):
        return HTMLResponse(
            account_page.register_page(
                csrf=csrf,
                message="Debes aceptar los terminos y la politica de privacidad.",
                message_kind="bad",
                nonce=nonce,
            ),
            status_code=400,
        )

    device = _device_fingerprint(request)
    client_ip = _client_ip(request)
    # Antifraude antes de tocar la base: si los topes de IP o de dispositivo
    # estan alcanzados, no se crea nada. Un fallo al evaluarlos tambien rechaza
    # (fail-closed), porque un guardia roto no puede ser una via libre.
    try:
        antifraud.guard_registration(
            session, ip=client_ip, device_fingerprint=device
        )
    except antifraud.AntifraudError as exc:
        session.rollback()
        return HTMLResponse(
            account_page.register_page(
                csrf=csrf, message=exc.message, message_kind="bad", nonce=nonce
            ),
            status_code=exc.status_code,
        )

    try:
        user, _bonus = accounts.register(
            session,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            display_name=display_name,
            welcome=True,
        )
    except accounts.AccountError as exc:
        session.rollback()
        return HTMLResponse(
            account_page.register_page(
                csrf=csrf, message=exc.message, message_kind="bad", nonce=nonce
            ),
            status_code=exc.status_code,
        )

    # La huella y la IP quedan en la cuenta: la huella cierra el auto-referido
    # (dos cuentas del mismo aparato no se acreditan), la IP alimenta el tope
    # por host y dia. Ninguna se muestra en el perfil.
    if device:
        user.device_fingerprint = device
    if client_ip:
        user.signup_ip = client_ip[:64]
    session.flush()

    # El referido se aplica despues del alta y **no** puede tumbar el registro:
    # un codigo mal escrito no debe costarle la cuenta a nadie.
    try:
        referrals.register_signup(
            session,
            user=user,
            code=referral,
            device_fingerprint=device,
        )
    except Exception:  # noqa: BLE001 — el alta ya ocurrio; se registra y sigue
        logger.exception("Fallo al aplicar el referido; el alta continua.")

    session.commit()

    response = _account_redirect("/cuenta")
    _set_account_cookie(response, user)
    logger.info("Cuenta creada (id %s)", user.id)
    return response


def _device_fingerprint(request: Request) -> str:
    """Huella de dispositivo que manda el cliente, saneada.

    Es una cabecera opaca (``X-Device-Id``). No se valida su contenido mas alla
    de recortarla: es una pista para el anti-fraude, no una credencial. Vacia
    cuando el cliente no la manda, y entonces la regla no se aplica.
    """
    raw = request.headers.get("x-device-id", "") or ""
    return "".join(c for c in raw if c.isalnum() or c in "-_")[:64]


@app.post("/cuenta/entrar", response_class=HTMLResponse)
def account_login(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Autentica con email y contrasena. Mensaje generico si falla."""
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    ip = _client_ip(request)
    allowed, retry = check_login_attempt(ip)
    if not allowed:
        return HTMLResponse(
            account_page.login_page(
                csrf=csrf_token(request.cookies.get(_ACCOUNT_COOKIE) or ""),
                message=f"Demasiados intentos. Reintenta en {retry} segundos.",
                message_kind="bad",
            ),
            status_code=429,
        )

    # Mismo criterio que el registro: endpoint anonimo, sin CSRF previo.
    csrf = csrf_token(request.cookies.get(_ACCOUNT_COOKIE) or "")

    user = accounts.authenticate(session, email=email, password=password)
    if user is None:
        session.rollback()
        return HTMLResponse(
            account_page.login_page(
                csrf=csrf,
                message="Email o contrasena incorrectos.",
                message_kind="bad",
            ),
            status_code=401,
        )
    session.commit()

    response = _account_redirect("/cuenta")
    _set_account_cookie(response, user)
    return response


@app.post("/cuenta/salir")
def account_logout(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
) -> Response:
    """Cierra la sesion del usuario (protegido por CSRF)."""
    token = request.cookies.get(_ACCOUNT_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")
    revoke_session(token)
    response = _account_redirect("/cuenta")
    response.delete_cookie(
        _ACCOUNT_COOKIE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
    )
    return response


@app.post("/cuenta/anuncio/iniciar", response_class=JSONResponse)
def account_ad_start(
    request: Request,
    payload: dict = Body(default={}),
    session: Session = Depends(get_session),
) -> Response:
    """Emite un token de anuncio de un solo uso para el usuario en sesion."""
    user, token = _account_user(request, session)
    if user is None:
        return JSONResponse({"ok": False, "message": "Sesion requerida."}, status_code=401)
    if not verify_csrf(token, str(payload.get("csrf_token") or "")):
        return JSONResponse({"ok": False, "message": "Token CSRF invalido."}, status_code=403)
    return JSONResponse({"ok": True, "token": credits.issue_ad_token(user)})


@app.post("/cuenta/anuncio/cobrar", response_class=JSONResponse)
def account_ad_claim(
    request: Request,
    payload: dict = Body(default={}),
    session: Session = Depends(get_session),
) -> Response:
    """Cobra la recompensa de un anuncio visto. El token es de un solo uso."""
    user, token = _account_user(request, session)
    if user is None:
        return JSONResponse({"ok": False, "message": "Sesion requerida."}, status_code=401)
    if not verify_csrf(token, str(payload.get("csrf_token") or "")):
        return JSONResponse({"ok": False, "message": "Token CSRF invalido."}, status_code=403)

    try:
        reward = credits.claim_ad_reward(
            session, user, token=str(payload.get("token") or "")
        )
    except credits.CreditError as exc:
        session.rollback()
        return JSONResponse(
            {"ok": False, "message": exc.message}, status_code=exc.status_code
        )
    return JSONResponse(
        {"ok": True, "credits": reward, "balance": int(user.credits_balance or 0)}
    )


@app.post("/cuenta/misiones/cobrar", response_class=JSONResponse)
def account_mission_claim(
    request: Request,
    payload: dict = Body(default={}),
    session: Session = Depends(get_session),
) -> Response:
    """Cobra la recompensa de una mision completada.

    Requiere sesion y CSRF, como el resto de escrituras. La comprobacion de que
    la mision esta completa y sin cobrar la hace :mod:`app.missions` dentro de
    una transaccion ``BEGIN IMMEDIATE``: un doble POST no paga dos veces.
    """
    user, token = _account_user(request, session)
    if user is None:
        return JSONResponse({"ok": False, "message": "Sesion requerida."}, status_code=401)
    if not verify_csrf(token, str(payload.get("csrf_token") or "")):
        return JSONResponse({"ok": False, "message": "Token CSRF invalido."}, status_code=403)

    try:
        reward = missions.claim(session, user.id, str(payload.get("mission_key") or ""))
    except missions.MissionError as exc:
        session.rollback()
        return JSONResponse(
            {"ok": False, "code": exc.code, "message": exc.message},
            status_code=exc.status_code,
        )
    return JSONResponse(
        {"ok": True, "credits": reward, "balance": int(user.credits_balance or 0)}
    )


@app.post("/cuenta/envio", response_class=HTMLResponse)
def account_send(
    request: Request,
    uid: str = Form(""),
    region: str = Form(""),
    consent: str = Form(""),
    publish: str = Form(""),
    idempotency_key: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Envio gratuito: cobra 50 creditos y solicita 80 likes.

    La entrega solo se presenta como confirmada cuando existe evidencia
    independiente. En modo simulado el recibo lo dice explicitamente.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    user, token = _account_user(request, session)
    if user is None:
        return _account_redirect("/cuenta/entrar")
    csrf = csrf_token(token)
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    bell, unread = _bell(session, user)

    def _panel(message: str, kind: str, status: int, last_send: dict | None = None) -> Response:
        allowed, reason, remaining = credits.can_send(user)
        return HTMLResponse(
            account_page.account_page(
                nonce=getattr(request.state, "csp_nonce", ""),
                csrf=csrf,
                user=user.to_dict(),
                can_send=allowed,
                reason=reason,
                remaining=remaining,
                ledger=_account_ledger(session, user),
                history=history.for_user(session, user),
                message=message,
                message_kind=kind,
                last_send=last_send,
                notifications=bell,
                unread=unread,
            ),
            status_code=status,
        )

    # El consentimiento se pide una sola vez, al crear la cuenta: repetirlo en
    # cada envio es friccion sin valor juridico (la base del tratamiento no
    # cambia entre envios). Aqui solo queda el limite de abuso.

    # La region ya no se pregunta: se detecta a partir del UID. Si la fuente no
    # puede fijar una sola region, se deja vacia y se guarda como "no declarada";
    # nunca se adivina una region.
    if not region:
        region = _auto_region_for(uid)

    try:
        result = credits.send_likes(
            session,
            user,
            uid=uid,
            region=region,
            idempotency_key=idempotency_key,
            require_delivery=True,
        )
    except credits.CreditError as exc:
        session.rollback()
        return _panel(exc.message, "bad", exc.status_code)
    except public_portal.PublicError as exc:
        session.rollback()
        return _panel(exc.message, "bad", exc.status_code)

    if _form_true(publish):
        _publish_send_to_feed(session, user, result)

    if result.get("simulated"):
        message = (
            f"Solicitud simulada registrada para el UID {result['uid']}. "
            "No se envio ningun like real."
        )
        kind = "warn"
    elif result.get("confirmed") and int(
        (result.get("refund") or {}).get("amount") or 0
    ) > 0:
        refund = result.get("refund") or {}
        message = (
            f"Entrega parcial verificada: +{int(result.get('delivered_likes') or 0)} "
            f"de {int(result.get('likes') or 0)} likes para el UID {result['uid']}. "
            f"Se devolvieron {int(refund.get('amount') or 0)} creditos."
        )
        kind = "warn"
    elif result.get("confirmed"):
        message = (
            f"Entrega verificada: +{int(result.get('delivered_likes') or 0)} likes "
            f"para el UID {result['uid']}."
        )
        kind = "ok"
    elif result.get("uncertain"):
        message = (
            f"Solicitud registrada para el UID {result['uid']}, pero el resultado "
            "del proveedor es incierto. No se reintenta automaticamente."
        )
        kind = "warn"
    else:
        message = (
            f"Solicitud registrada para el UID {result['uid']}. "
            "La entrega aun no esta confirmada por evidencia independiente."
        )
        kind = "warn"

    return _panel(message, kind, 200, last_send=result)


def _auto_region_for(uid: object) -> str:
    """Region detectada a partir del UID, o ``""`` si no hay una sola clara.

    Delegado en :func:`app.boost.detected_region` para que la consola HTML y la
    app de ``/v2`` no puedan discrepar sobre un mismo UID. Solo devuelve una
    region cuando el resolvedor da una respuesta concluyente (``RESUELTA``).
    """
    return boost.detected_region(uid)


def _publish_send_to_feed(session: Session, user: User, result: dict) -> None:
    """Publish only an independently verified delivery.

    A simulated or unconfirmed request is never announced as a completed
    delivery. The feed is a public claim, so it uses ``delivered_likes`` (the
    measured amount), never the requested amount.
    """
    if not result.get("confirmed"):
        logger.info(
            "Envio %s no publicado: sin evidencia independiente (estado=%s).",
            result.get("uid", ""),
            result.get("status", ""),
        )
        return
    likes = int(result.get("delivered_likes") or 0)
    if likes <= 0:
        return
    uid_text = str(result.get("uid", ""))
    region = str(result.get("region", ""))
    body = (
        f"Entrega verificada: +{likes} likes para el UID {uid_text}."
        + (f" Region {region}." if region else "")
    )
    try:
        social_feed.publish(
            session,
            user=user,
            body=body,
            game_uid=uid_text,
            region=region,
            likes_added=likes,
            allow_feed_publish=True,
        )
    except social_feed.SocialError:
        logger.info("Envio %s no publicado en el feed: filtro de contenido.", uid_text)


@app.get("/privacidad", response_class=HTMLResponse)
def privacy_endpoint(request: Request) -> HTMLResponse:
    """Public privacy page. Explains what is stored, why, and for how long.

    The view itself shows an explicit placeholder when the controller's identity
    is missing, so nothing is invented here.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    return HTMLResponse(
        views.privacy_page(
            controller_name=settings.privacy_controller_name,
            controller_contact=settings.privacy_controller_contact,
            provider_available=public_portal.has_authorized_provider(),
        )
    )


@app.get("/terminos", response_class=HTMLResponse)
def terms_endpoint(request: Request) -> HTMLResponse:
    """Terminos del servicio. Misma disciplina que la politica de privacidad.

    La vista no inventa identidad legal ni promete entrega: deja el hueco
    explicito mientras falten los datos del responsable.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    return HTMLResponse(
        views.terms_page(
            controller_name=settings.privacy_controller_name,
            controller_contact=settings.privacy_controller_contact,
            provider_available=public_portal.has_authorized_provider(),
        )
    )


@app.get("/tiktok")
def tiktok_redirect() -> RedirectResponse:
    """Puente al TikTok oficial del desarrollador.

    Las paginas publicas no llevan ningun enlace a un host externo: la CSP es
    ``default-src 'none'`` y las pruebas lo fijan. Un enlace directo a
    tiktok.com romperia ese invariante y ademas expondria la URL del tercero en
    cada pagina. Esta ruta interna resuelve las dos cosas: el HTML solo nombra
    un destino propio y el salto ocurre aqui, en una respuesta aparte.
    """
    return RedirectResponse(url=DEVELOPER["tiktok_url"], status_code=302)


@app.get("/portal", response_class=HTMLResponse)
def portal_home_endpoint(request: Request) -> HTMLResponse:
    """Public portal: how to submit, and what is stored."""
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    return HTMLResponse(
        views.portal_home(
            allowed_regions=list(settings.allowed_regions),
            provider_available=public_portal.has_authorized_provider(),
        )
    )


@app.post("/portal/solicitud", response_class=HTMLResponse)
def portal_submit_endpoint(
    request: Request,
    uid: str = Form(""),
    region: str = Form(""),
    consent: str = Form(""),
    idempotency_key: str = Form(""),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Create a submission and show its tracking token exactly once."""
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    try:
        row, token = public_portal.create_submission(
            session,
            uid=uid,
            region=region,
            consent=_form_true(consent),
            client_ip=_client_ip(request),
            idempotency_key=idempotency_key,
        )
    except public_portal.PublicError as exc:
        # A rejection never yields a token. Validation errors (400) keep the
        # registration form; everything else (limits, dedup, provider gate) gets
        # the explicit "not accepted" page so the result is never mistaken for a
        # success.
        if exc.status_code == 400:
            return HTMLResponse(
                views.portal_home(
                    allowed_regions=list(settings.allowed_regions),
                    provider_available=public_portal.has_authorized_provider(),
                    message=exc.message,
                    message_kind="bad",
                ),
                status_code=exc.status_code,
            )
        return HTMLResponse(
            views.portal_rejection(message=exc.message),
            status_code=exc.status_code,
        )

    from .domain import RequestStatus

    return HTMLResponse(
        views.portal_submission(
            token=token,
            uid=row.uid,
            region=row.declared_region,
            status=row.status,
            likes_before=row.likes_before,
            likes_after=row.likes_after,
            likes_added=row.likes_added,
            created_at=(row.created_at.isoformat() if row.created_at else "")[:19],
            confirmed=row.status == PublicStatus.CONFIRMADA.value,
            provider=row.provider,
            rejection_reason=row.error_message,
        )
    )


@app.get("/portal/consulta", response_class=HTMLResponse)
def portal_status_form_endpoint(request: Request) -> HTMLResponse:
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    return HTMLResponse(
        views.portal_status_form(
            nonce=getattr(request.state, "csp_nonce", ""),
        )
    )


@app.post("/portal/consulta", response_class=HTMLResponse)
def portal_status_endpoint(
    request: Request,
    token: str = Form(""),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Show one submission by token. Never looks up by UID."""
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited

    row = public_portal.get_by_token(session, token)
    if row is None:
        # Same response whether the token never existed or was withdrawn.
        return HTMLResponse(
            views.portal_status_form(
                message="No se encontro ninguna solicitud con ese token.",
                message_kind="bad",
                nonce=getattr(request.state, "csp_nonce", ""),
            ),
            status_code=404,
        )
    return HTMLResponse(
        views.portal_submission(
            token=token,
            uid=row.uid,
            region=row.declared_region,
            status=row.status,
            likes_before=row.likes_before,
            likes_after=row.likes_after,
            likes_added=row.likes_added,
            created_at=(row.created_at.isoformat() if row.created_at else "")[:19],
            confirmed=row.status == PublicStatus.CONFIRMADA.value,
            provider=row.provider,
            rejection_reason=row.error_message,
        )
    )


@app.post("/portal/retirar", response_class=HTMLResponse)
def portal_withdraw_endpoint(
    request: Request,
    token: str = Form(""),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Withdraw consent: blank the UID and mark the submission deleted."""
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    row = public_portal.withdraw(session, token)
    if row is None:
        return HTMLResponse(
            views.portal_status_form(
                message="No se encontro ninguna solicitud con ese token.",
                message_kind="bad",
                nonce=getattr(request.state, "csp_nonce", ""),
            ),
            status_code=404,
        )
    return HTMLResponse(
        views.portal_status_form(
            message="Consentimiento retirado. Tus datos han sido borrados.",
            message_kind="ok",
            nonce=getattr(request.state, "csp_nonce", ""),
        )
    )


# --------------------------------------------------------------------------- #
# M70 — Premium web interface: UID console + reseller (vendor) panel
# --------------------------------------------------------------------------- #
def _recent_activity(session: Session, *, limit: int = 6) -> list[dict]:
    """Actividad reciente para "Ultimos registros" de la pantalla Perfiles.

    Para que una cuenta nueva nunca vea un hueco en blanco, la lista se rellena
    primero con las ultimas publicaciones difundidas y, si no las hay, con las
    ultimas cuentas creadas. Todo son hechos de la base: no se inventa actividad.
    """
    items: list[dict] = []
    for post in social_feed.feed(session, limit=limit):
        author = post.get("author") or {}
        items.append(
            {
                "icon": "spark",
                "name": author.get("display_name") or "Jugador",
                "text": (post.get("body") or "")[:80],
            }
        )
    if items:
        return items
    people = list(
        session.execute(
            select(User).order_by(User.created_at.desc(), User.id.desc()).limit(limit)
        ).scalars()
    )
    for person in people:
        name = (person.display_name or person.first_name or "").strip() or "Jugador"
        items.append({"icon": "user", "name": name, "text": "Se unio a GRIID"})
    return items


def _galaxy_uid_form(request: Request) -> dict:
    """Shared view context for the premium UID console."""
    galaxy = get_galaxy_service()
    source = galaxy.source
    return {
        "allowed_regions": list(settings.allowed_regions),
        "source_key": source.key,
        "is_real_source": bool(source.returns_real_data),
        # A real source with no credentials answers ``fuente_no_configurada`` for
        # every UID. The console must say "sin conectar" rather than advertise a
        # live feed it cannot serve.
        "source_ready": bool(source.configured),
        "provider_available": public_portal.has_authorized_provider(),
    }


def _nickname_for(uid: str) -> str:
    """Best-effort nickname for the result screen, or ``""`` when unknown.

    Read-only and non-fatal: any failure (unreachable source, timeouts, demo
    data) simply yields no nickname, and the screen shows "no disponible". It
    never blocks the submission response and never invents a name.

    A demonstration source is refused outright: showing ``Muestra-1906`` next to
    a real submission would present fabricated data as the player's, which is
    exactly the confusion this project exists to avoid.
    """
    galaxy = get_galaxy_service()
    if not galaxy.source.returns_real_data:
        return ""
    try:
        fetch, _ = galaxy.fetch_profile(uid)
    except Exception:  # pragma: no cover - defensive: a scan must never 500 a POST
        return ""
    if not fetch.has_real_profile or fetch.profile is None:
        return ""
    return str(fetch.profile.nickname or "")


@app.post("/api/public/scan", response_model=ProfileScanOut)
def public_scan(
    request: Request,
    payload: ProfileRequestIn,
) -> ProfileScanOut:
    """Unauthenticated, read-only UID scan for the premium web console.

    Same reasoning as ``/api/public/profile``: the product promise is "type only
    a UID". It is read-only, per-IP limited by the public read bucket, and never
    dispatches a like or leaks a credential. A malformed UID comes back with an
    honest ``error_code``/``region_status`` rather than a 5xx.
    """
    allowed, retry_after = check_public_read(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Demasiadas consultas. Reintenta en {retry_after} segundos.",
            headers={"Retry-After": str(retry_after)},
        )

    from .services.profile_scanner import ProfileScanner

    result = ProfileScanner().scan(payload.uid, payload.region or "")
    return ProfileScanOut(
        uid=result.uid,
        region=result.region,
        region_status=result.region_status,
        region_note=result.region_note,
        candidate_regions=list(result.candidate_regions),
        found=result.found,
        data_status=result.data_status,
        nickname=result.nickname,
        level=result.level,
        likes=result.likes,
        ranks=result.ranks,
        equipped=[ScanEquippedItemOut(**item.to_dict()) for item in result.equipped],
        sections=result.sections,
        source=result.source,
        is_real_data=result.is_real_data,
        detail=result.detail,
        error_code=result.error_code,
        cache=result.cache,
        consulted_at=result.consulted_at,
    )


@app.post("/cuenta/notificaciones/visto", response_class=HTMLResponse)
def account_notifications_seen(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Marca el centro de notificaciones como visto (M94).

    Es una escritura, asi que exige CSRF y sesion. Sin sesion responde 204: el
    navegador no debe mostrar un error por una marca que no aplica a nadie.
    """
    user, token = _account_user(request, session)
    if user is None:
        return Response(status_code=204)
    if not _csrf_ok(token, csrf_presented):
        return Response(status_code=403)
    notifications_mod.mark_seen(session, user.id)
    return Response(status_code=204)


@app.get("/galaxy", response_class=HTMLResponse)
def galaxy_console(
    request: Request, session: Session = Depends(get_session)
) -> Response:
    """Consola HTML historica: se conserva accesible, ya no es la entrada.

    Antes redirigia a ``/`` porque la raiz era la consola. Ahora la raiz lleva
    a la app de ``/v2``, asi que la consola se renderiza aqui de forma directa:
    si siguiera redirigiendo a ``/`` el usuario acabaria en ``/v2`` y la vista
    historica quedaria inalcanzable.
    """
    return _galaxy_console_response(request, session)


def _galaxy_console_response(request: Request, session: Session) -> HTMLResponse:
    """Documento de la consola avanzada (superficie historica).

    Solo ``/galaxy`` renderiza esta vista. La raiz ``/`` y ``/index`` llevan a
    la app de ``/v2``, que es la experiencia principal. El flujo anonimo sigue
    vivo en ``/portal``.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited
    nonce = getattr(request.state, "csp_nonce", "")
    # Con sesion, el appbar lleva el saldo real y enlaza al area de cuenta; sin
    # ella, ofrece "Entrar". La consola sigue siendo publica: esto no exige
    # cuenta, solo deja de ocultar la que ya existe.
    user, token = _account_user(request, session)
    notifications = None
    unread = 0
    csrf = ""
    referral = None
    social = None
    missions_data = None
    recent: list[dict] = []
    if user is not None:
        notifications = notifications_mod.collect(session, user.id)
        unread = notifications_mod.unread_count(session, user.id)
        csrf = csrf_token(token)
        referral = referrals.stats_for(session, user)
        social = social_feed.counts_for_user(session, user.id)
        # La visita de hoy cumple la mision diaria de explorador: se cobra al
        # instante, una sola vez por dia. Si ya estaba cobrada, no pasa nada.
        missions.credit_instant(session, user.id, "d_explorador")
        missions_data = missions.snapshot(session, user.id)
    recent = _recent_activity(session)
    # El Salon de la Fama es un adorno de portada: si la lectura falla (esquema
    # sin migrar, base bloqueada), la consola se sirve igual con el podio vacio.
    # Tumbar la superficie principal por un adorno seria peor que mostrarlo en
    # blanco, y el estado vacio ya es honesto.
    try:
        hall = hall_of_fame.podium(session)
    except Exception:  # noqa: BLE001 - adorno: nunca debe romper la portada
        logger.exception("No se pudo calcular el Salon de la Fama.")
        session.rollback()
        hall = {key: [] for key, _, _ in hall_of_fame.CATEGORIES}
    return HTMLResponse(
        galaxy_app.app_shell(
            nonce=nonce,
            credits=int(user.credits_balance) if user else None,
            signed_in=user is not None,
            user=_user_chip(request, session),
            official_posts=social_feed.feed(session, limit=6, official_only=True),
            weekly=clips.week_summary(session),
            hall=hall,
            notifications=notifications,
            unread=unread,
            csrf=csrf,
            referral=referral,
            social=social,
            recent=recent,
            missions_data=missions_data,
            **_galaxy_uid_form(request),
        )
    )


@app.post("/galaxy/solicitud", response_class=HTMLResponse)
def galaxy_submit_endpoint(
    request: Request,
    uid: str = Form(""),
    region: str = Form(""),
    consent: str = Form(""),
    publish: str = Form(""),
    idempotency_key: str = Form(""),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Register a likes request from the premium console.

    Reuses :func:`app.public_portal.create_submission`, so the 24 h per-UID
    cooldown, the daily quotas and the dispatch gate all apply unchanged. A
    rejection never mints a token and is shown as an explicit "not accepted".
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    try:
        row, token = public_portal.create_submission(
            session,
            uid=uid,
            region=region,
            consent=_form_true(consent),
            client_ip=_client_ip(request),
            idempotency_key=idempotency_key,
        )
    except public_portal.PublicError as exc:
        if exc.status_code == 400:
            return HTMLResponse(
                galaxy_app.app_shell(
                    nonce=getattr(request.state, "csp_nonce", ""),
                    message=exc.message,
                    message_kind="bad",
                    user=_user_chip(request, session),
                    **_galaxy_uid_form(request),
                ),
                status_code=exc.status_code,
            )
        return HTMLResponse(
            galaxy_web.submission_page(
                uid=uid,
                region=region,
                status="rechazada",
                likes_before=None,
                likes_after=None,
                likes_added=None,
                created_at="",
                confirmed=False,
                rejection_reason=exc.message,
                nonce=getattr(getattr(request, "state", None), "csp_nonce", ""),
            ),
            status_code=exc.status_code,
        )

    # Difusion opcional al feed. Solo con sesion: sin cuenta no hay autor. Se
    # publica el texto de la solicitud con los datos reales que devolvio el
    # pipeline; nunca se inventa una cifra de likes. Si el filtro antispam la
    # bloquea, la solicitud ya esta registrada y no se revierte por eso.
    if _form_true(publish):
        author, _token = _account_user(request, session)
        if author is not None:
            _publish_send_to_feed(
                session,
                author,
                {
                    "likes": row.likes_added or 0,
                    "uid": row.uid,
                    "region": row.declared_region,
                },
            )

    return HTMLResponse(
        galaxy_web.submission_page(
            token=token,
            uid=row.uid,
            region=row.declared_region,
            status=row.status,
            likes_before=row.likes_before,
            likes_after=row.likes_after,
            likes_added=row.likes_added,
            created_at=(row.created_at.isoformat() if row.created_at else "")[:19],
            confirmed=row.status == PublicStatus.CONFIRMADA.value,
            provider=row.provider,
            rejection_reason=row.error_message,
            nickname=_nickname_for(row.uid),
            requests_today=public_portal.count_accepted_today(session, row.uid),
            requests_limit=settings.max_requests_per_uid_per_day,
            nonce=getattr(getattr(request, "state", None), "csp_nonce", ""),
        )
    )


def _vendor_login_required() -> HTMLResponse:
    return HTMLResponse(
        galaxy_web.vendors_login(
            message="Sesion requerida. Introduce tu API Key.",
            message_kind="bad",
        ),
        status_code=401,
    )


#: Session cookie for the reseller panel. Path-scoped so it is only ever sent to
#: ``/vendedores`` and never leaks to the public pages.
_VENDOR_SESSION_COOKIE = "likes999_vendor"

#: Prefix the vendor session carries. Only the *public* key prefix is stored —
#: never the secret, which cannot be recovered from a signed cookie.
_VENDOR_SUBJECT_PREFIX = "vendor:"


def client_by_prefix(session: Session, prefix: str) -> ApiClient | None:
    """Look up an active client by its public key prefix.

    Only called with a prefix taken from a *signature-verified* session, so the
    prefix is trusted: the HMAC on the cookie proves we issued it after a real
    key check. This avoids ever putting the API key itself in the cookie.
    """
    if not prefix:
        return None
    client = session.execute(
        select(ApiClient).where(ApiClient.key_prefix == prefix)
    ).scalar_one_or_none()
    if client is None or not client.active or client.revoked_at is not None:
        return None
    return client


def _vendor_client(request: Request, session: Session) -> tuple[ApiClient | None, str]:
    """Resolve the vendor's client row from the signed session cookie.

    Returns ``(client, session_token)``. The cookie payload carries only
    ``vendor:<prefix>``; the secret key never leaves the login request.
    """
    token = request.cookies.get(_VENDOR_SESSION_COOKIE) or ""
    subject = verify_session(token)
    if not subject or not subject.startswith(_VENDOR_SUBJECT_PREFIX):
        return None, token
    prefix = subject[len(_VENDOR_SUBJECT_PREFIX):]
    return client_by_prefix(session, prefix), token


@app.get("/vendedores", response_class=HTMLResponse)
def vendors_panel_endpoint(
    request: Request,
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """B2B reseller dashboard: license, quota and API key status.

    Authenticated by the client's own API key via a signed session cookie
    (path-scoped to ``/vendedores``). It shows only the authenticated client's
    rows: an expired license still authenticates here so its countdown is
    visible, but the reseller cannot reach another client's data.
    """
    limited = _public_limit(request, write=False)
    if limited is not None:
        return limited

    client, token_session = _vendor_client(request, session)
    if client is None:
        return _vendor_login_required()

    return HTMLResponse(
        galaxy_web.vendors_panel(
            nonce=getattr(request.state, "csp_nonce", ""),
            csrf=csrf_token(token_session),
            license_view=license_view(client).to_dict(),
            keys=_vendor_key_rows(session, client),
            now_iso=dt.datetime.now(dt.timezone.utc).isoformat(),
            base_url=str(request.base_url),
        )
    )


@app.post("/vendedores/login", response_class=HTMLResponse)
def vendors_login_submit(
    request: Request,
    api_key: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Start a vendor session from an API key.

    The key is verified with HMAC and a constant-time compare; the failure
    message is deliberately generic and never echoes the key. Attempts are
    capped per source IP so the form cannot be brute-forced at network speed.
    """
    allowed, retry = check_login_attempt(_client_ip(request))
    if not allowed:
        logger.warning("Limite de intentos de vendedor alcanzado desde %s", _client_ip(request))
        return HTMLResponse(
            galaxy_web.vendors_login(
                message=f"Demasiados intentos. Reintenta en {retry} segundos.",
                message_kind="bad",
            ),
            status_code=429,
        )

    presented = api_key.strip()
    client = verify_api_key(session, presented) if presented else None
    if client is None:
        return HTMLResponse(
            galaxy_web.vendors_login(
                message="Clave no valida.", message_kind="bad"
            ),
            status_code=401,
        )

    # The session carries only the public key *prefix* (``vendor:<prefix>``),
    # never the secret: a signed cookie is readable by the holder, so putting the
    # key there would disclose it. The prefix is enough to re-resolve the row,
    # and the HMAC signature proves we issued it after a real key check.
    token = create_session(f"{_VENDOR_SUBJECT_PREFIX}{client.key_prefix}")
    response = RedirectResponse(url="/vendedores", status_code=303)
    response.set_cookie(
        _VENDOR_SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/vendedores",
    )
    return response


@app.post("/vendedores/logout")
def vendors_logout(
    request: Request,
    csrf_presented: str = Form("", alias="csrf_token"),
) -> Response:
    """End a vendor session (CSRF-protected)."""
    token = request.cookies.get(_VENDOR_SESSION_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")
    revoke_session(token)
    response = RedirectResponse(url="/vendedores", status_code=303)
    response.delete_cookie(
        _VENDOR_SESSION_COOKIE,
        path="/vendedores",
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
    )
    return response


@app.post("/vendedores/orden", response_class=HTMLResponse)
def vendors_order_endpoint(
    request: Request,
    uid: str = Form(""),
    region: str = Form(""),
    amount: int = Form(0),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Register a simulated likes order from the vendor panel.

    Uses the real order lifecycle (:meth:`SQLiteRepository.admit_order`): 24 h
    per-UID cooldown, license check and atomic quota reservation. The response
    is always *simulated* and *unconfirmed* — an accepted order is not delivery.
    """
    limited = _public_limit(request, write=True)
    if limited is not None:
        return limited

    client, token_session = _vendor_client(request, session)
    if client is None:
        return _vendor_login_required()
    if not verify_csrf(token_session, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    repo = make_repository(settings.database_type, session=session, home=_state_home())
    admission = repo.admit_order(
        client=client,
        uid=uid,
        region=region,
        amount=amount,
        idempotency_key="",
    )

    message = admission.message or (
        "Orden registrada." if admission.accepted else "La orden no fue aceptada."
    )
    return HTMLResponse(
        galaxy_web.vendors_panel(
            nonce=getattr(request.state, "csp_nonce", ""),
            csrf=csrf_token(token_session),
            license_view=license_view(client).to_dict(),
            keys=_vendor_key_rows(session, client),
            now_iso=dt.datetime.now(dt.timezone.utc).isoformat(),
            message=message,
            message_kind="ok" if admission.accepted else "bad",
            last_order={
                "accepted": admission.accepted,
                "order_id": admission.request.id if admission.request else None,
                "message": message,
            },
        ),
        status_code=200 if admission.accepted else admission.http_status,
    )


def _vendor_key_rows(session: Session, client: ApiClient) -> list[dict]:
    """The authenticated client's own key rows. Never another client's."""
    return [
        {
            "key_prefix": client.key_prefix,
            "active": bool(client.active) and client.revoked_at is None,
            "last_used_at": client.last_used_at.isoformat() if client.last_used_at else "",
        }
    ]


# --------------------------------------------------------------------------- #
# Admin panel: signed session cookie (browser) or HTTP Basic (automation)
# --------------------------------------------------------------------------- #
class PanelLoginRequired(Exception):
    """Raised when a browser navigation reaches the panel without a session.

    Not an error: the caller is simply redirected to the login form. Non-browser
    clients (scripts, tests) keep receiving the JSON 401 from
    :func:`require_admin_credentials`, so the API contract is unchanged.
    """


@app.exception_handler(PanelLoginRequired)
async def _panel_login_required(request: Request, exc: PanelLoginRequired) -> Response:
    return RedirectResponse(url="/admin/login", status_code=303)


class PanelPasswordRequired(Exception):
    """Raised when an operator must change the initial password first."""


@app.exception_handler(PanelPasswordRequired)
async def _panel_password_required(request: Request, exc: PanelPasswordRequired) -> Response:
    return RedirectResponse(url="/admin/password?required=1", status_code=303)


def _panel_user(
    request: Request,
    credentials: HTTPBasicCredentials | None = Depends(basic_auth),
    session: Session = Depends(get_session),
) -> str:
    """Resolve the panel user from a session cookie, else from HTTP Basic.

    Operator sessions use the ``operator:<id>`` subject and must still resolve
    to an active row. The environment-configured administrator remains as a
    compatibility path for existing deployments and tests.
    """
    subject = verify_session(request.cookies.get(SESSION_COOKIE))
    if subject:
        if subject.startswith(operators.SUBJECT_PREFIX):
            operator = operators.get_by_subject(session, subject)
            if operator is not None:
                if (
                    operator.must_change_password
                    and request.url.path not in ("/admin/password", "/admin/logout")
                ):
                    raise PanelPasswordRequired()
                return operator.username
        elif subject == settings.admin_username:
            return subject
    # A browser navigation (Accept: text/html) that has no session is sent to
    # the login form instead of the raw JSON 401, which is unusable on a phone.
    if "text/html" in request.headers.get("accept", ""):
        raise PanelLoginRequired()
    return require_admin_credentials(credentials)


def _panel_operator(
    request: Request, session: Session
) -> operators.AdminOperator | None:
    subject = verify_session(request.cookies.get(SESSION_COOKIE))
    return operators.get_by_subject(session, subject)


def _is_panel_owner(request: Request, session: Session, user: str) -> bool:
    operator = _panel_operator(request, session)
    if operator is not None:
        return operator.role == operators.ROLE_OWNER
    # Compatibility with the environment-configured bootstrap administrator.
    return bool(user and user == settings.admin_username)


def _require_session(request: Request) -> tuple[str, str]:
    """Require a *session* for a state-changing panel action.

    Returns ``(user, session_token)``. HTTP Basic is deliberately not accepted
    here: a browser replays Basic credentials automatically, which is exactly
    the condition CSRF protection exists for. State changes therefore need a
    session cookie plus a matching CSRF token.
    """
    token = request.cookies.get(SESSION_COOKIE) or ""
    user = verify_session(token)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Sesion requerida para esta operacion.",
            headers={"WWW-Authenticate": "Basic"},
        )
    return user, token


def _csrf_ok(session_token: str, presented: str) -> bool:
    return verify_csrf(session_token, presented)


def _panel_read_limit(user: str) -> HTMLResponse | None:
    allowed, retry = check_bucket(f"panel:{user}", settings.admin_reads_per_hour)
    if allowed:
        return None
    return HTMLResponse(
        views.error_page(
            title="Demasiadas consultas",
            message=f"Reintenta en {retry} segundos.",
            status=429,
        ),
        status_code=429,
    )


@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(message: str = Query("", max_length=200)) -> HTMLResponse:
    return HTMLResponse(
        views.admin_login(message=message, message_kind="bad" if message else "")
    )


@app.post("/admin/login", response_class=HTMLResponse)
def admin_login_submit(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """Verify credentials and start a signed session.

    Operator credentials are checked first. The environment-configured
    administrator remains as a compatibility path. Failure messages never echo
    the supplied username or password.
    """
    allowed, retry = check_login_attempt(_client_ip(request))
    if not allowed:
        logger.warning("Limite de intentos de login alcanzado desde %s", _client_ip(request))
        return HTMLResponse(
            views.admin_login(
                message=f"Demasiados intentos. Reintenta en {retry} segundos.",
                message_kind="bad",
            ),
            status_code=429,
        )

    operator = operators.authenticate(session, username, password)
    if operator is not None:
        token = create_session(operators.subject_for(operator))
        operators.record_operator_action(
            session,
            operator=operator,
            action="admin.login",
            target_type="admin",
            target_id=int(operator.id),
        )
        response = RedirectResponse(
            url="/admin/password?required=1" if operator.must_change_password else "/admin",
            status_code=303,
        )
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=settings.session_ttl_seconds,
            httponly=True,
            samesite="lax",
            secure=settings.session_cookie_secure,
            path="/",
        )
        return response

    expected_user = settings.admin_username
    stored = settings.admin_password_hash or settings.admin_password
    user_ok = hmac.compare_digest(expected_user, username)
    pass_ok = verify_password(password, stored)
    if not (user_ok and pass_ok):
        return HTMLResponse(
            views.admin_login(
                message="Credenciales invalidas.", message_kind="bad"
            ),
            status_code=401,
        )

    token = create_session(username)
    response = RedirectResponse(url="/admin", status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/admin",
    )
    return response


@app.post("/admin/logout")
def admin_logout(
    request: Request,
    csrf_token: str = Form(""),
    session: Session = Depends(get_session),
) -> Response:
    """End the session. CSRF-protected so a third-party page cannot log you out."""
    token = request.cookies.get(SESSION_COOKIE) or ""
    if not _csrf_ok(token, csrf_token):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")
    operator = _panel_operator(request, session)
    if operator is not None:
        operators.record_operator_action(
            session,
            operator=operator,
            action="admin.logout",
            target_type="admin",
            target_id=int(operator.id),
        )
    # Revoke the token server-side: deleting the cookie only tells this browser
    # to forget it. Without this a captured cookie stayed valid until expiry.
    revoke_session(token)
    response = RedirectResponse(url="/admin/login", status_code=303)
    # Match the attributes the cookie was set with (path/domain decide which
    # cookie is cleared; the rest keep the deletion cookie consistent and avoid
    # leaving a duplicate). Operator sessions are site-wide; the env bootstrap
    # administrator keeps its historical /admin scope.
    response.delete_cookie(
        SESSION_COOKIE,
        path="/" if operator is not None else "/admin",
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
    )
    return response


@app.get("/admin", response_class=HTMLResponse)
def admin_panel(
    request: Request,
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Dashboard: metrics derived from stored data. Requires admin credentials."""
    limited = _panel_read_limit(user)
    if limited is not None:
        return limited

    from .followers import stats as follower_stats

    metrics = _compute_metrics(session).model_dump()
    try:
        fstats = follower_stats(session)
    except Exception:  # pragma: no cover - defensive: never 500 the dashboard
        fstats = {"active": 0, "paused": 0, "deleted": 0}

    csrf = csrf_token(request.cookies.get(SESSION_COOKIE) or "")
    return HTMLResponse(
        views.admin_dashboard(
            user=user,
            csrf=csrf,
            metrics=metrics,
            follower_stats=fstats,
            provider=settings.active_provider,
            dry_run=settings.dry_run,
        )
    )



@app.get("/admin/password", response_class=HTMLResponse)
def admin_password_page(
    request: Request,
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
    required: bool = Query(False),
    message: str = Query("", max_length=200),
    error: str = Query("", max_length=200),
) -> HTMLResponse:
    operator = _panel_operator(request, session)
    if operator is None:
        return HTMLResponse(
            views.error_page(
                title="Contraseña",
                message="El cambio de contraseña requiere una cuenta de operador.",
                status=403,
            ),
            status_code=403,
        )
    return HTMLResponse(
        views.admin_password(
            user=user,
            csrf=csrf_token(request.cookies.get(SESSION_COOKIE) or ""),
            required=required or operator.must_change_password,
            message=message,
            error=error,
        )
    )


@app.post("/admin/password", response_class=HTMLResponse)
def admin_password_submit(
    request: Request,
    current_password: str = Form(""),
    new_password: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    user, token = _require_session(request)
    if not _csrf_ok(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")
    operator = _panel_operator(request, session)
    if operator is None:
        raise HTTPException(status_code=403, detail="Operador requerido.")
    if not verify_password(current_password, operator.password_hash or ""):
        return HTMLResponse(
            views.admin_password(
                user=user,
                csrf=csrf_token(token),
                required=True,
                error="La contraseña actual no coincide.",
            ),
            status_code=403,
        )
    try:
        operators.change_password(
            session, operator=operator, new_password=new_password
        )
    except operators.OperatorError as exc:
        session.rollback()
        return HTMLResponse(
            views.admin_password(
                user=user,
                csrf=csrf_token(token),
                required=True,
                error=f"{exc.code}: {exc.message}",
            ),
            status_code=422,
        )
    operators.record_operator_action(
        session,
        operator=operator,
        action="admin.password",
        target_type="operator",
        target_id=int(operator.id),
    )
    return RedirectResponse(url="/admin?message=Contraseña+actualizada", status_code=303)


def _admin_operators_response(
    request: Request,
    user: str,
    session: Session,
    *,
    message: str = "",
    error: str = "",
    status_code: int = 200,
) -> HTMLResponse:
    items = [operator.to_dict() for operator in operators.list_operators(session)]
    return HTMLResponse(
        views.admin_operators(
            user=user,
            csrf=csrf_token(request.cookies.get(SESSION_COOKIE) or ""),
            items=items,
            roles=sorted(operators.ROLES),
            message=message,
            error=error,
        ),
        status_code=status_code,
    )


@app.get("/admin/operadores", response_class=HTMLResponse)
def admin_operators_page(
    request: Request,
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
    message: str = Query("", max_length=200),
    error: str = Query("", max_length=200),
) -> HTMLResponse:
    if not _is_panel_owner(request, session, user):
        return HTMLResponse(
            views.error_page(
                title="Solo owner",
                message="Esta sección solo está disponible para el owner.",
                status=403,
            ),
            status_code=403,
        )
    return _admin_operators_response(
        request, user, session, message=message, error=error
    )


@app.post("/admin/operadores", response_class=HTMLResponse)
def admin_operators_create(
    request: Request,
    username: str = Form(""),
    email: str = Form(""),
    display_name: str = Form(""),
    role: str = Form(operators.ROLE_EDITOR),
    password: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    user, token = _require_session(request)
    if not _csrf_ok(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")
    if not _is_panel_owner(request, session, user):
        return HTMLResponse(
            views.error_page(title="Solo owner", message="No autorizado.", status=403),
            status_code=403,
        )
    actor = _panel_operator(request, session)
    try:
        created = operators.create_operator(
            session,
            username=username,
            email=email,
            password=password,
            role=role,
            display_name=display_name,
            created_by_operator_id=int(actor.id) if actor else None,
        )
    except operators.OperatorError as exc:
        session.rollback()
        return _admin_operators_response(
            request, user, session, error=f"{exc.code}: {exc.message}", status_code=422
        )
    if actor is not None:
        operators.record_operator_action(
            session,
            operator=actor,
            action="admin.operator.create",
            target_type="operator",
            target_id=int(created.id),
            detail=f"username={created.username} role={created.role}",
        )
    return RedirectResponse(url="/admin/operadores?message=Operador+creado", status_code=303)


@app.post("/admin/operadores/{operator_id}", response_class=HTMLResponse)
def admin_operators_update(
    operator_id: int,
    request: Request,
    role: str = Form(""),
    active: str = Form(""),
    display_name: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    user, token = _require_session(request)
    if not _csrf_ok(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")
    if not _is_panel_owner(request, session, user):
        return HTMLResponse(
            views.error_page(title="Solo owner", message="No autorizado.", status=403),
            status_code=403,
        )
    target = session.get(operators.AdminOperator, int(operator_id))
    if target is None:
        return _admin_operators_response(
            request, user, session, error="Ese operador no existe.", status_code=404
        )
    actor = _panel_operator(request, session)
    try:
        operators.update_operator(
            session,
            operator=target,
            role=role or target.role,
            active=bool(active),
            display_name=display_name,
        )
    except operators.OperatorError as exc:
        session.rollback()
        return _admin_operators_response(
            request, user, session, error=f"{exc.code}: {exc.message}", status_code=422
        )
    if actor is not None:
        operators.record_operator_action(
            session,
            operator=actor,
            action="admin.operator.update",
            target_type="operator",
            target_id=int(target.id),
            detail=f"role={target.role} active={target.active}",
        )
    return RedirectResponse(url="/admin/operadores?message=Operador+actualizado", status_code=303)


@app.post("/admin/operadores/{operator_id}/password", response_class=HTMLResponse)
def admin_operators_password(
    operator_id: int,
    request: Request,
    new_password: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    user, token = _require_session(request)
    if not _csrf_ok(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")
    if not _is_panel_owner(request, session, user):
        return HTMLResponse(
            views.error_page(title="Solo owner", message="No autorizado.", status=403),
            status_code=403,
        )
    target = session.get(operators.AdminOperator, int(operator_id))
    if target is None:
        return _admin_operators_response(
            request, user, session, error="Ese operador no existe.", status_code=404
        )
    actor = _panel_operator(request, session)
    try:
        operators.change_password(session, operator=target, new_password=new_password)
    except operators.OperatorError as exc:
        session.rollback()
        return _admin_operators_response(
            request, user, session, error=f"{exc.code}: {exc.message}", status_code=422
        )
    if actor is not None:
        operators.record_operator_action(
            session,
            operator=actor,
            action="admin.operator.password",
            target_type="operator",
            target_id=int(target.id),
        )
    return RedirectResponse(
        url="/admin/operadores?message=Contraseña+actualizada", status_code=303
    )


@app.get("/admin/participantes", response_class=HTMLResponse)
def admin_participants(
    request: Request,
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    state: str = Query("", max_length=16),
    region: str = Query("", max_length=8),
    uid: str = Query("", max_length=32),
) -> HTMLResponse:
    """Paginated participant list. UID search requires an exact match."""
    limited = _panel_read_limit(user)
    if limited is not None:
        return limited

    from .followers import FollowerError, list_followers

    error = ""
    result = None
    try:
        result = list_followers(
            session,
            page=page,
            page_size=min(page_size, settings.admin_max_page_size),
            state=state,
            region=region,
            uid=uid,
            uid_exact=True,
        )
    except FollowerError as exc:
        error = exc.message

    csrf = csrf_token(request.cookies.get(SESSION_COOKIE) or "")
    items = [f.to_dict() for f in (result.items if result else [])]
    total = result.total if result else 0
    effective_size = result.page_size if result else page_size
    pages = max(1, -(-total // effective_size)) if effective_size else 1
    return HTMLResponse(
        views.admin_participants(
            user=user,
            csrf=csrf,
            items=items,
            total=total,
            page=result.page if result else 1,
            pages=pages,
            page_size=page_size,
            filters={"uid": uid, "region": region, "state": state},
            allowed_regions=list(settings.allowed_regions),
            error=error,
        )
    )


@app.get("/admin/participantes/{follower_id}", response_class=HTMLResponse)
def admin_participant_detail(
    follower_id: int,
    request: Request,
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
    error: str = Query("", max_length=200),
    message: str = Query("", max_length=200),
) -> HTMLResponse:
    limited = _panel_read_limit(user)
    if limited is not None:
        return limited

    from .followers import follower_events, get_follower

    follower = get_follower(session, follower_id)
    csrf = csrf_token(request.cookies.get(SESSION_COOKIE) or "")
    if follower is None or follower.state == "deleted":
        return HTMLResponse(
            views.error_page(
                title="Participante no encontrado",
                message="El registro no existe o fue retirado.",
                status=404,
            ),
            status_code=404,
        )
    events = [e.to_dict() for e in follower_events(session, follower_id, limit=50)]
    return HTMLResponse(
        views.admin_participant_detail(
            user=user,
            csrf=csrf,
            follower=follower.to_dict(),
            events=events,
            error=error,
            message=message,
            nonce=getattr(request.state, "csp_nonce", ""),
        )
    )


@app.post("/admin/participantes/{follower_id}/validate")
def admin_participant_validate(
    follower_id: int,
    request: Request,
    csrf_token_field: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Validate the UID against the active resolver (read-only operation)."""
    _, token = _require_session(request)
    if not _csrf_ok(token, csrf_token_field):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    from .followers import get_follower, validate_uid

    follower = get_follower(session, follower_id)
    if follower is None or follower.state == "deleted":
        raise HTTPException(status_code=404, detail="Seguidor no encontrado.")
    validate_uid(session, follower)
    return RedirectResponse(
        url=f"/admin/participantes/{follower_id}?message=Validacion+ejecutada",
        status_code=303,
    )


@app.post("/admin/participantes/{follower_id}/state")
def admin_participant_state(
    follower_id: int,
    request: Request,
    state: str = Form(""),
    csrf_token_field: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Pause or reactivate a participant."""
    _, token = _require_session(request)
    if not _csrf_ok(token, csrf_token_field):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    from .followers import FollowerError, get_follower, set_state

    follower = get_follower(session, follower_id)
    if follower is None or follower.state == "deleted":
        raise HTTPException(status_code=404, detail="Seguidor no encontrado.")
    try:
        set_state(session, follower, state, actor="panel")
    except FollowerError as exc:
        return RedirectResponse(
            url=f"/admin/participantes/{follower_id}?error={exc.code}",
            status_code=303,
        )
    return RedirectResponse(
        url=f"/admin/participantes/{follower_id}?message=Estado+actualizado",
        status_code=303,
    )


@app.post("/admin/participantes/{follower_id}/revoke")
def admin_participant_revoke(
    follower_id: int,
    request: Request,
    csrf_token_field: str = Form("", alias="csrf_token"),
    session: Session = Depends(get_session),
) -> Response:
    """Withdraw consent and erase the participant's data (explicit confirm)."""
    _, token = _require_session(request)
    if not _csrf_ok(token, csrf_token_field):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    from .followers import get_follower, withdraw_consent

    follower = get_follower(session, follower_id)
    if follower is None or follower.state == "deleted":
        raise HTTPException(status_code=404, detail="Seguidor no encontrado.")
    withdraw_consent(session, follower, actor="panel")
    return RedirectResponse(
        url="/admin/participantes?message=Consentimiento+retirado",
        status_code=303,
    )


@app.get("/admin/solicitudes", response_class=HTMLResponse)
def admin_requests(
    request: Request,
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Recent like requests. Never presents an unproven result as confirmed."""
    limited = _panel_read_limit(user)
    if limited is not None:
        return limited

    csrf = csrf_token(request.cookies.get(SESSION_COOKIE) or "")
    rows = (
        session.execute(select(LikeRequest).order_by(LikeRequest.id.desc()).limit(50))
        .scalars()
        .all()
    )
    return HTMLResponse(
        views.admin_requests(
            user=user, csrf=csrf, items=[r.to_dict() for r in rows]
        )
    )


@app.get("/admin/api-keys", response_class=HTMLResponse)
def admin_api_keys_page(
    request: Request,
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Lista de clientes de API y formulario de emision (M85).

    Solo muestra metadatos: nombre, prefijo, plan, cuota y estado. Nunca el hash
    ni una clave en claro. La cuota que se muestra es la que aplica el servidor,
    tomada de la propia fila del cliente.
    """
    limited = _panel_read_limit(user)
    if limited is not None:
        return limited

    csrf = csrf_token(request.cookies.get(SESSION_COOKIE) or "")
    rows = _api_key_rows(session)
    return HTMLResponse(
        admin_api_keys.admin_api_keys(user=user, csrf=csrf, rows=rows)
    )


@app.post("/admin/api-keys", response_class=HTMLResponse)
def admin_api_keys_create(
    request: Request,
    name: str = Form(""),
    plan: str = Form(""),
    license_days: int = Form(365),
    csrf_presented: str = Form("", alias="csrf_token"),
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Emite una API Key vinculada a un plan de ``app.plans`` (M85).

    La cuota diaria sale del plan, nunca de un campo del formulario: asi el
    limite que promete ``/planes`` y el que aplica el servidor no pueden divergir.
    Un plan desconocido se rechaza sin crear nada. La clave en claro se devuelve
    **una sola vez**, en la respuesta de esta misma peticion.
    """
    token = request.cookies.get(SESSION_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    plan_obj = get_plan(plan)
    clean_name = name.strip()
    csrf = csrf_token(token)

    def _render(**kw) -> HTMLResponse:
        return HTMLResponse(
            admin_api_keys.admin_api_keys(
                user=user, csrf=csrf, rows=_api_key_rows(session), **kw
            )
        )

    if plan_obj is None:
        return _render(
            message="Plan desconocido: elige Starter, Pro o Elite.",
            message_kind="bad",
        )
    if len(clean_name) < 3:
        return _render(
            message="El nombre debe tener al menos 3 caracteres.", message_kind="bad"
        )
    if session.execute(
        select(ApiClient).where(ApiClient.name == clean_name)
    ).scalar_one_or_none():
        return _render(
            message="Ya existe un cliente con ese nombre.", message_kind="bad"
        )

    full_key, prefix, key_hash = generate_api_key()
    expires = None
    if license_days and license_days > 0:
        expires = annual_expiry(
            dt.datetime.now(dt.timezone.utc), days=min(int(license_days), 3650)
        )
    client = ApiClient(
        name=clean_name,
        role=Role.OPERATOR.value,
        key_prefix=prefix,
        key_hash=key_hash,
        plan_tier=plan_obj.code,
        daily_limit=plan_obj.likes_per_day,
        expires_at=expires,
        license_status="active",
    )
    session.add(client)
    session.commit()
    logger.info("API Key emitida para %s (plan %s)", clean_name, plan_obj.code)
    return _render(
        issued_key=full_key,
        message=f"Clave emitida para {clean_name} con el plan {plan_obj.name}.",
        message_kind="ok",
    )


@app.post("/admin/api-keys/mayorista", response_class=HTMLResponse)
def admin_reseller_key_create(
    request: Request,
    name: str = Form(""),
    plan: str = Form(""),
    csrf_presented: str = Form("", alias="csrf_token"),
    user: str = Depends(_panel_user),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    """Emite una clave del canal mayorista (``sec_``) atada a su cuota.

    Va por separado de ``/admin/api-keys`` a proposito: son dos catalogos
    distintos y el formulario web no debe poder emitir una clave de revendedor
    con una cuota de likes, ni al reves.
    """
    token = request.cookies.get(SESSION_COOKIE) or ""
    if not verify_csrf(token, csrf_presented):
        raise HTTPException(status_code=403, detail="Token CSRF invalido.")

    csrf = csrf_token(token)

    def _render(**kw) -> HTMLResponse:
        return HTMLResponse(
            admin_api_keys.admin_api_keys(
                user=user, csrf=csrf, rows=_api_key_rows(session), **kw
            )
        )

    try:
        full_key, plan_obj = reseller.issue_reseller_key(
            session, name=name, plan_code=plan
        )
    except reseller.ResellerError as exc:
        return _render(message=exc.message, message_kind="bad")

    logger.info("Clave mayorista emitida para %s (plan %s)", name, plan_obj.code)
    return _render(
        issued_key=full_key,
        message=(
            f"Clave mayorista emitida para {name} con el plan {plan_obj.name} "
            f"({plan_obj.requests_per_day} peticiones/dia)."
        ),
        message_kind="ok",
    )


def _api_key_rows(session: Session) -> list[dict]:
    """Filas de clientes de API para el panel. Nunca el hash ni la clave."""
    clients = (
        session.execute(select(ApiClient).order_by(ApiClient.id.desc()).limit(100))
        .scalars()
        .all()
    )
    return [
        {
            "name": c.name,
            "key_prefix": c.key_prefix,
            "plan_tier": c.plan_tier or "",
            "daily_limit": c.daily_limit or 0,
            "active": bool(c.active) and c.revoked_at is None,
            "last_used_at": c.last_used_at.isoformat() if c.last_used_at else "",
        }
        for c in clients
    ]
