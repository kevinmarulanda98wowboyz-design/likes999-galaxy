"""Application settings.

Region codes are treated as *configuration*, not as facts baked into code.
The values below are the codes the project is expected to target (LATAM/BR),
but they must be confirmed against each provider's own documentation before a
real adapter is enabled. See ``docs/PROVIDERS.md``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .brand import BRAND


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return list(default)
    return [item.strip().upper() for item in raw.split(",") if item.strip()]


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _env_list_raw(name: str, default: list[str]) -> list[str]:
    """Like :func:`_env_list` but preserves case.

    Host names are case-insensitive but are stored lowercased, and uppercasing
    them here would silently produce a list that never matches a real host.
    """
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return list(default)
    return [item.strip().lower() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str = BRAND.name
    version: str = "0.6.0"

    #: Build identity of the running container. Render injects the deployed
    #: commit as ``RENDER_GIT_COMMIT``; locally it is unset. ``/health``
    #: publishes the short form so a stale deploy (the container serving an
    #: older commit than ``main``) is visible in one request instead of
    #: guessed from a byte-diff of the rendered HTML. A short SHA is not a
    #: secret: it names public history, never a credential.
    revision: str = field(
        default_factory=lambda: (
            os.environ.get("RENDER_GIT_COMMIT", "").strip()[:12] or "dev"
        )
    )

    #: ``dev`` or ``production``. In production, security-critical settings are
    #: mandatory and the process refuses to start without them.
    environment: str = field(
        default_factory=lambda: os.environ.get("LIKES999_ENV", "dev").strip().lower()
    )

    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_DATABASE_URL", "sqlite:///./likes999.db"
        )
    )

    #: Directorio fisico de los archivos subidos por usuarios. Vacio conserva
    #: ``backend/app/static/uploads`` (desarrollo); en el VPS se configura con
    #: ``/data/uploads``, dentro del volumen persistente que ya monta la app.
    uploads_dir: str = field(
        default_factory=lambda: os.environ.get("LIKES999_UPLOADS_DIR", "").strip()
    )

    #: Directorio privado para media de historias. Si esta vacio se deriva como
    #: hermano de ``uploads_dir`` (nunca dentro del arbol publico). En produccion
    #: debe apuntar a una ruta persistente fuera de ``/static/uploads``.
    story_uploads_dir: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_STORY_UPLOADS_DIR", ""
        ).strip()
    )

    #: Secreto opcional para firmar claves de media de historias. Si no existe,
    #: se usa ``session_secret`` (obligatorio en produccion).
    story_media_secret: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_STORY_MEDIA_SECRET", ""
        ).strip()
    )

    #: Dias que una historia caducada se conserva para el archivo y las
    #: destacadas antes de que la purga pueda borrarla. 0 purga al caducar.
    story_archive_days: int = field(
        default_factory=lambda: _env_int("LIKES999_STORY_ARCHIVE_DAYS", 30)
    )

    #: Directorio privado de archivos de herramientas de la comunidad. Si esta
    #: vacio se deriva como hermano de ``uploads_dir``. Nunca se sirve como
    #: estatico: las descargas pasan por la API con cuota y contador.
    tool_uploads_dir: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_TOOL_UPLOADS_DIR", ""
        ).strip()
    )

    #: Limites de almacenamiento de herramientas. Se expresan en MB para que el
    #: operador pueda ajustarlos sin tocar el codigo ni reiniciar la logica.
    tool_max_bytes: int = field(
        default_factory=lambda: max(1, _env_int("LIKES999_TOOL_MAX_MB", 100))
        * 1024
        * 1024
    )
    tool_user_quota_bytes: int = field(
        default_factory=lambda: max(1, _env_int("LIKES999_TOOL_USER_QUOTA_MB", 500))
        * 1024
        * 1024
    )
    tool_global_quota_bytes: int = field(
        default_factory=lambda: max(1, _env_int("LIKES999_TOOL_GLOBAL_QUOTA_MB", 2048))
        * 1024
        * 1024
    )
    tool_user_max_files: int = field(
        default_factory=lambda: max(1, _env_int("LIKES999_TOOL_USER_MAX_FILES", 25))
    )
    tool_daily_uploads: int = field(
        default_factory=lambda: max(1, _env_int("LIKES999_TOOL_DAILY_UPLOADS", 10))
    )

    #: Secret pepper used to HMAC-hash API keys before storage. Mandatory in
    #: production: without it a database leak would expose keys directly.
    api_key_pepper: str = field(
        default_factory=lambda: os.environ.get("LIKES999_API_KEY_PEPPER", "")
    )

    #: Optional bootstrap admin key, used once on startup when no client exists.
    #: Intended for first boot and CI; rotate it immediately afterwards.
    bootstrap_api_key: str = field(
        default_factory=lambda: os.environ.get("LIKES999_BOOTSTRAP_API_KEY", "")
    )

    #: Admin panel credentials. The password may be given as a PBKDF2 hash
    #: (``pbkdf2_sha256$...``) or, less preferably, as plaintext.
    admin_username: str = field(
        default_factory=lambda: os.environ.get("LIKES999_ADMIN_USERNAME", "admin")
    )
    admin_password: str = field(
        default_factory=lambda: os.environ.get("LIKES999_ADMIN_PASSWORD", "")
    )
    admin_password_hash: str = field(
        default_factory=lambda: os.environ.get("LIKES999_ADMIN_PASSWORD_HASH", "")
    )

    #: Allow the health endpoint to reveal the database DSN. Off by default so a
    #: production probe does not leak internal topology.
    expose_database_dsn: bool = field(
        default_factory=lambda: _env_bool("LIKES999_EXPOSE_DATABASE_DSN", False)
    )

    #: Region allowlist. Uppercase ISO-ish codes as used by the game/providers.
    allowed_regions: list[str] = field(
        default_factory=lambda: _env_list(
            "LIKES999_ALLOWED_REGIONS",
            ["BR", "SAC", "US", "NA"],
        )
    )

    #: Active provider adapter key. ``simulated`` is the only safe default.
    active_provider: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PROVIDER", "simulated")
    )

    #: When true the whole submission path is forced into dry-run mode.
    #: Defaults to true: nothing is dispatched until explicitly enabled.
    dry_run: bool = field(
        default_factory=lambda: os.environ.get("LIKES999_DRY_RUN", "true").lower()
        not in {"0", "false", "no"}
    )

    # ------------------------------------------------------------------ #
    # Real dispatch provider (opt-in, fail-closed)
    # ------------------------------------------------------------------ #
    #: Base URL of a *real* dispatch provider. Empty means none is configured,
    #: and the ``template`` adapter stays inert (it cannot make a request).
    provider_base_url: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PROVIDER_BASE_URL", "")
    )

    #: API key for that provider. Injected from the environment only; never
    #: logged, never returned to clients, never bundled into the APK.
    provider_api_key: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PROVIDER_API_KEY", "")
    )

    #: Path that reads the like counter, e.g. ``/api/v1/check``.
    provider_read_path: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PROVIDER_READ_PATH", "")
    )

    #: Path that requests a like delivery, e.g. ``/api/v1/like``.
    provider_dispatch_path: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PROVIDER_DISPATCH_PATH", "")
    )

    #: Regions the provider's own documentation says it serves, uppercase.
    #: Empty means "unknown", which the gateway reads as "cannot do it".
    provider_regions: list[str] = field(
        default_factory=lambda: _env_list("LIKES999_PROVIDER_REGIONS", [])
    )

    #: Where the *written* authorization for real side effects is recorded (a
    #: contract clause, ticket id, or URL). Required before any real dispatch:
    #: an authorization nobody can point at is not an authorization.
    provider_authorization_reference: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_PROVIDER_AUTHORIZATION_REFERENCE", ""
        )
    )

    #: Timeout, in seconds, for a dispatch request.
    provider_timeout_seconds: float = field(
        default_factory=lambda: _env_float("LIKES999_PROVIDER_TIMEOUT", 15.0)
    )

    # ------------------------------------------------------------------ #
    # Controlled real-dispatch sandbox (M69)
    # ------------------------------------------------------------------ #
    #: Enables the *controlled* dispatch mode: a real network request is made,
    #: but only to an operator-designated sandbox whose host must also appear in
    #: ``sandbox_allowed_hosts``. Off by default. This is deliberately a
    #: *separate* switch from ``dry_run`` so enabling the sandbox can never, on
    #: its own, point traffic at an arbitrary host.
    sandbox_dispatch_enabled: bool = field(
        default_factory=lambda: _env_bool("LIKES999_SANDBOX_DISPATCH_ENABLED", False)
    )

    #: Host allowlist for the controlled sandbox. A sandbox dispatch is refused
    #: unless the target host is listed here **exactly**. An empty list means no
    #: host is allowed, so enabling the switch alone changes nothing.
    sandbox_allowed_hosts: list[str] = field(
        default_factory=lambda: _env_list_raw("LIKES999_SANDBOX_ALLOWED_HOSTS", [])
    )

    #: Allow the sandbox to resolve to a loopback/private address. Off by
    #: default: a real sandbox normally has a public host name, and permitting
    #: private ranges would turn the sandbox into an SSRF primitive against the
    #: host's own network. Turn on only for a local sandbox you control.
    sandbox_allow_private_hosts: bool = field(
        default_factory=lambda: _env_bool("LIKES999_SANDBOX_ALLOW_PRIVATE_HOSTS", False)
    )

    #: Minimum seconds between two accepted requests for the same (uid, region).
    dedup_cooldown_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_DEDUP_COOLDOWN_SECONDS", 900)
    )

    #: Maximum accepted requests per uid per rolling 24h window.
    max_requests_per_uid_per_day: int = field(
        default_factory=lambda: _env_int("LIKES999_MAX_PER_UID_PER_DAY", 5)
    )

    #: Maximum accepted requests per client IP per rolling hour.
    max_requests_per_ip_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_MAX_PER_IP_PER_HOUR", 30)
    )

    #: Global cap on accepted requests per rolling hour (anti-abuse backstop).
    max_requests_global_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_MAX_GLOBAL_PER_HOUR", 200)
    )

    #: Free Fire uids are numeric; this is the accepted length range.
    uid_min_length: int = field(
        default_factory=lambda: _env_int("LIKES999_UID_MIN_LENGTH", 6)
    )
    uid_max_length: int = field(
        default_factory=lambda: _env_int("LIKES999_UID_MAX_LENGTH", 12)
    )

    #: Which read-only profile resolver is active. ``offline-catalog`` is the
    #: only one that works out of the box; ``remote-http`` stays inert until
    #: both a base URL and an API key are supplied.
    profile_resolver: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_PROFILE_RESOLVER", "offline-catalog"
        )
    )

    #: Base URL of a read-only profile service, if one is ever verified.
    profile_api_base_url: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PROFILE_API_BASE_URL", "")
    )

    #: Public read-only endpoint used by the ``public-http`` source.
    public_profile_url: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_PUBLIC_PROFILE_URL",
            "https://api2.nftoken.info/player-info",
        )
    )

    #: API key for that service. Never logged, never returned to clients.
    profile_api_key: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PROFILE_API_KEY", "")
    )

    #: User-Agent sent to the profile service. The audited provider runs a
    #: firewall that rejects requests whose User-Agent looks like a generic
    #: HTTP library (``axios``, ``python-requests``, ``bot``...) with HTTP 403.
    #: The default is already a compliant, app-style UA; operators configuring
    #: a real provider should point it at their own deployment URL.
    profile_api_user_agent: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_PROFILE_API_USER_AGENT",
            "LIKES999/0.4 (+https://likesgalaxy.ianai.blitz.cloud)",
        )
    )

    #: Timeout, in seconds, for a read-only profile lookup. Kept short so a
    #: hung provider degrades to INDETERMINADA instead of blocking a worker.
    profile_api_timeout_seconds: float = field(
        default_factory=lambda: _env_float("LIKES999_PROFILE_API_TIMEOUT", 10.0)
    )

    #: Minimum length of an issued API key secret part.
    api_key_min_length: int = field(
        default_factory=lambda: _env_int("LIKES999_API_KEY_MIN_LENGTH", 32)
    )

    # ------------------------------------------------------------------ #
    # Catalog (Phase GALAXY)
    # ------------------------------------------------------------------ #
    #: Path to the normalized catalog JSON built by
    #: ``backend/scripts/import-catalog.py``. When absent, catalog lookups
    #: report ``available = False`` instead of failing.
    catalog_path: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_CATALOG_PATH", "catalog/catalog.json"
        )
    )

    #: Documented public icon CDN pattern. We only *reference* images; see
    #: ``app/catalog.py`` for the licensing rationale.
    icon_cdn_base: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_ICON_CDN_BASE",
            "https://cdn.jsdelivr.net/gh/AfnanTawsif/ff-catalog@main/Item-icons",
        )
    )

    #: Which profile source is active: ``offline-sample`` (default, no network)
    #: or ``remote-http`` (real, requires base URL + key).
    profile_source: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_PROFILE_SOURCE", "offline-sample"
        )
    )

    #: How long a fetched profile stays fresh, in seconds. Clients get the
    #: remaining TTL so they never have to guess.
    profile_cache_ttl_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_PROFILE_CACHE_TTL", 300)
    )

    # ------------------------------------------------------------------ #
    # Participant registry retention
    # ------------------------------------------------------------------ #
    #: Days a ``deleted`` (consent withdrawn) record's audit trail is kept
    #: before the row and its events are purged. The identifying fields are
    #: already cleared at withdrawal time; this bounds how long the residual
    #: audit row exists. 0 disables automatic purging.
    follower_retention_days: int = field(
        default_factory=lambda: _env_int("LIKES999_FOLLOWER_RETENTION_DAYS", 30)
    )

    #: Maximum admin listing requests per client per rolling hour. Guards the
    #: participant registry against bulk enumeration by a low-privilege key.
    admin_reads_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_ADMIN_READS_PER_HOUR", 120)
    )

    #: Hard cap on rows returned by a single admin listing page, independent of
    #: what the client asks for.
    admin_max_page_size: int = field(
        default_factory=lambda: _env_int("LIKES999_ADMIN_MAX_PAGE_SIZE", 100)
    )

    #: Failed (and successful) admin login attempts per source IP per rolling
    #: hour. Without this the login endpoint can be brute-forced at network
    #: speed. 0 disables the cap.
    admin_login_attempts_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_ADMIN_LOGIN_ATTEMPTS_PER_HOUR", 20)
    )

    # ------------------------------------------------------------------ #
    # Admin panel sessions (cookie-based login/logout)
    # ------------------------------------------------------------------ #
    #: Secret used to sign admin session cookies and CSRF tokens. There is no
    #: insecure default: when empty, an ephemeral per-process secret is
    #: generated (sessions then do not survive a restart, which is fine for
    #: development). Production refuses to start without it.
    session_secret: str = field(
        default_factory=lambda: os.environ.get("LIKES999_SESSION_SECRET", "")
    )

    #: Admin session lifetime, in seconds. Short by default.
    session_ttl_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_SESSION_TTL", 3600)
    )

    #: Player session lifetime, in seconds. Long by default (30 days).
    #:
    #: The admin panel wants a *short* session: it holds elevated powers and a
    #: shared machine should drop it fast. A player account is the opposite: it
    #: is a normal "stay signed in" login, and reusing the 1-hour admin TTL meant
    #: every player was logged out an hour after signing up. That is the bug the
    #: user reported as "al crear cuentas no se recuerda".
    account_session_ttl_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_ACCOUNT_SESSION_TTL", 30 * 24 * 3600)
    )

    #: True when session cookies should carry the ``Secure`` flag. On by
    #: default outside development so a cookie is never sent over plain HTTP;
    #: in development it is off so the panel works over local HTTP.
    session_cookie_secure: bool = field(
        default_factory=lambda: _env_bool(
            "LIKES999_SESSION_COOKIE_SECURE",
            os.environ.get("LIKES999_ENV", "dev").strip().lower()
            not in ("dev", "development", "local"),
        )
    )

    # ------------------------------------------------------------------ #
    # HTTP Strict Transport Security
    # ------------------------------------------------------------------ #
    #: ``max-age`` for the ``Strict-Transport-Security`` header, in seconds.
    #: **0 disables it (the default).** HSTS must only be sent when the panel is
    #: actually served over HTTPS: sending it over plain HTTP is ignored by
    #: browsers and, worse, a wrong max-age pins a broken HTTPS for its duration.
    #: Even when this is non-zero, the header is emitted *only* on responses the
    #: app itself sees arrive over HTTPS (see ``_security_headers``), so enabling
    #: it cannot affect a local HTTP deployment.
    hsts_max_age_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_HSTS_MAX_AGE", 0)
    )

    #: Add ``includeSubDomains`` to the HSTS header. Off by default: it forces
    #: HTTPS on every subdomain, which is a commitment the operator must make
    #: deliberately.
    hsts_include_subdomains: bool = field(
        default_factory=lambda: _env_bool("LIKES999_HSTS_INCLUDE_SUBDOMAINS", False)
    )

    # ------------------------------------------------------------------ #
    # Recuperación de contraseña por correo
    # ------------------------------------------------------------------ #
    #: Proveedor transaccional. ``smtp`` es la unica integracion implementada;
    #: vacio desactiva la recuperacion y la API responde 503 (fail-closed).
    #: No se inventa un proveedor ni se simula un envio.
    email_provider: str = field(
        default_factory=lambda: os.environ.get("LIKES999_EMAIL_PROVIDER", "").strip().lower()
    )
    email_from: str = field(
        default_factory=lambda: os.environ.get("LIKES999_EMAIL_FROM", "").strip()
    )
    smtp_host: str = field(
        default_factory=lambda: os.environ.get("LIKES999_SMTP_HOST", "").strip()
    )
    smtp_port: int = field(
        default_factory=lambda: _env_int("LIKES999_SMTP_PORT", 587)
    )
    smtp_username: str = field(
        default_factory=lambda: os.environ.get("LIKES999_SMTP_USERNAME", "").strip()
    )
    smtp_password: str = field(
        default_factory=lambda: os.environ.get("LIKES999_SMTP_PASSWORD", "")
    )
    #: ``starttls`` (587), ``ssl`` (465) o ``none``. En produccion solo se
    #: aceptan los dos primeros para no enviar credenciales en claro.
    smtp_security: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_SMTP_SECURITY", "starttls"
        ).strip().lower()
    )
    smtp_timeout_seconds: float = field(
        default_factory=lambda: _env_float("LIKES999_SMTP_TIMEOUT", 10.0)
    )

    # ------------------------------------------------------------------ #
    # Web Push (notificaciones del navegador/PWA)
    # ------------------------------------------------------------------ #
    #: Par de claves VAPID. Sin ellas el push queda desactivado y la app sigue
    #: funcionando con el centro de notificaciones y los avisos en pantalla.
    #: La privada nunca se sirve al cliente; la pública sí, para suscribirse.
    vapid_private_key: str = field(
        default_factory=lambda: os.environ.get("LIKES999_VAPID_PRIVATE_KEY", "").strip()
    )
    vapid_public_key: str = field(
        default_factory=lambda: os.environ.get("LIKES999_VAPID_PUBLIC_KEY", "").strip()
    )
    vapid_subject: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_VAPID_SUBJECT", "mailto:soporte@griid.online"
        ).strip()
    )
    push_timeout_seconds: float = field(
        default_factory=lambda: _env_float("LIKES999_PUSH_TIMEOUT", 5.0)
    )

    #: Cuenta de servicio de Firebase para FCM HTTP v1. Acepta el JSON pegado,
    #: una ruta al archivo o el JSON en base64. Sin ella el push nativo queda
    #: apagado y la APK conserva los avisos locales mientras está despierta.
    fcm_service_account: str = field(
        default_factory=lambda: os.environ.get("LIKES999_FCM_SERVICE_ACCOUNT", "").strip()
    )
    fcm_project_id: str = field(
        default_factory=lambda: os.environ.get("LIKES999_FCM_PROJECT_ID", "").strip()
    )
    fcm_timeout_seconds: float = field(
        default_factory=lambda: _env_float("LIKES999_FCM_TIMEOUT", 8.0)
    )

    #: Pepper para HMAC del codigo de seis digitos. Si falta se usa el secreto
    #: de sesion (obligatorio en produccion), nunca se guarda el codigo en claro.
    password_reset_pepper: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PASSWORD_RESET_PEPPER", "")
    )
    password_reset_code_ttl_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_PASSWORD_RESET_CODE_TTL", 600)
    )
    password_reset_token_ttl_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_PASSWORD_RESET_TOKEN_TTL", 900)
    )
    password_reset_max_attempts: int = field(
        default_factory=lambda: _env_int("LIKES999_PASSWORD_RESET_MAX_ATTEMPTS", 5)
    )
    password_reset_request_cooldown_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_PASSWORD_RESET_COOLDOWN", 60)
    )
    password_reset_requests_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_PASSWORD_RESET_REQUESTS_PER_HOUR", 5)
    )
    password_reset_retention_days: int = field(
        default_factory=lambda: _env_int("LIKES999_PASSWORD_RESET_RETENTION_DAYS", 7)
    )

    @property
    def email_configured(self) -> bool:
        """True solo si hay un transporte real completo y usable."""
        if self.email_provider != "smtp":
            return False
        return bool(self.email_from and self.smtp_host and 0 < self.smtp_port < 65536)

    # ------------------------------------------------------------------ #
    # Public portal (unauthenticated, per-IP limited)
    # ------------------------------------------------------------------ #
    #: Read requests (profile lookup, status check) per IP per rolling hour.
    #: Navegar la consola consume este cupo; 60/h bloqueaba a los diez minutos.
    public_reads_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_PUBLIC_READS_PER_HOUR", 600)
    )

    #: Write requests (submission, consent, withdrawal) per IP per rolling hour.
    public_writes_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_PUBLIC_WRITES_PER_HOUR", 120)
    )

    # --- Webhooks B2B (M63) ------------------------------------------------ #
    #: Master switch. False by default so a test cannot cause egress by accident.
    #: With it false, deliveries are recorded as ``omitida_deshabilitado``.
    webhooks_enabled: bool = field(
        default_factory=lambda: _env_bool("LIKES999_WEBHOOKS_ENABLED", False)
    )

    #: SQLite file for subscriptions and deliveries. Separate from the main DB
    #: so a webhook write can never block a request transaction.
    webhooks_db_path: str = field(
        default_factory=lambda: os.environ.get("LIKES999_WEBHOOKS_DB", "")
    )

    #: Per-delivery HTTP timeout, seconds.
    webhook_timeout_seconds: float = field(
        default_factory=lambda: _env_float("LIKES999_WEBHOOK_TIMEOUT_SECONDS", 5.0)
    )

    #: Bounded retries for a single delivery (technical recovery only).
    webhook_max_attempts: int = field(
        default_factory=lambda: _env_int("LIKES999_WEBHOOK_MAX_ATTEMPTS", 3)
    )

    #: Replay window for inbound signature verification, seconds.
    webhook_replay_window_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_WEBHOOK_REPLAY_WINDOW_SECONDS", 300)
    )

    # --- Fase B: persistencia y cooldown (M64) ----------------------------- #
    #: Backend de persistencia. Solo ``sqlite`` esta implementado; ``postgres``
    #: selecciona un adaptador que falla de forma explicita. Nunca se cambia de
    #: base de datos en silencio.
    database_type: str = field(
        default_factory=lambda: os.environ.get("LIKES999_DATABASE_TYPE", "sqlite").strip().lower()
    )

    #: Carpeta de los almacenes de la cola y del cooldown (tasks.db, cooldowns.db).
    state_home: str = field(
        default_factory=lambda: os.environ.get("LIKES999_STATE_HOME", "")
    )

    # --- Worker durable de la cola mayorista ----------------------------- #
    #: Off by default: a deployment must explicitly start the worker. Even then
    #: the provider gate and ``LIKES999_DRY_RUN`` keep real dispatch closed.
    worker_enabled: bool = field(
        default_factory=lambda: _env_bool("LIKES999_WORKER_ENABLED", False)
    )
    worker_id: str = field(
        default_factory=lambda: os.environ.get("LIKES999_WORKER_ID", "").strip()[:64]
    )
    worker_poll_seconds: float = field(
        default_factory=lambda: max(0.2, _env_float("LIKES999_WORKER_POLL_SECONDS", 2.0))
    )
    worker_lease_seconds: int = field(
        default_factory=lambda: max(5, _env_int("LIKES999_WORKER_LEASE_SECONDS", 300))
    )
    worker_max_attempts: int = field(
        default_factory=lambda: max(1, _env_int("LIKES999_WORKER_MAX_ATTEMPTS", 3))
    )
    worker_backoff_seconds: int = field(
        default_factory=lambda: max(0, _env_int("LIKES999_WORKER_BACKOFF_SECONDS", 30))
    )
    worker_batch_size: int = field(
        default_factory=lambda: max(1, _env_int("LIKES999_WORKER_BATCH_SIZE", 10))
    )

    #: Cooldown por UID, en segundos. 24 h por defecto.
    target_cooldown_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_TARGET_COOLDOWN_SECONDS", 24 * 60 * 60)
    )

    # --- Fase D: rate limiting por IP, fachada comercial (M66) ------------- #
    #: Peticiones permitidas por IP en cada ventana de ``rate_limit_window_seconds``
    #: sobre ``POST /api/orders``. Es una politica inicial configurable, **no** una
    #: garantia de proteccion absoluta. 0 desactiva el limite.
    orders_per_ip_per_window: int = field(
        default_factory=lambda: _env_int("LIKES999_ORDERS_PER_IP_PER_WINDOW", 5)
    )

    #: Peticiones permitidas por IP y ventana sobre las operaciones sensibles de
    #: administracion (rotacion de API Key y renovacion de licencia).
    sensitive_per_ip_per_window: int = field(
        default_factory=lambda: _env_int("LIKES999_SENSITIVE_PER_IP_PER_WINDOW", 3)
    )

    #: Peticiones permitidas por IP y ventana sobre la recepcion del webhook de
    #: WhatsApp (GET y POST). Protege el procesamiento de mensajes.
    whatsapp_webhook_per_ip_per_window: int = field(
        default_factory=lambda: _env_int("LIKES999_WHATSAPP_WEBHOOK_PER_IP_PER_WINDOW", 30)
    )

    #: Longitud de la ventana del rate limiter de M66, en segundos. Alineada al
    #: epoch para que varios workers coincidan sin coordinarse.
    rate_limit_window_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_RATE_LIMIT_WINDOW_SECONDS", 60)
    )

    #: Tamano maximo del cuerpo del webhook POST de WhatsApp, en bytes. Un cuerpo
    #: mayor se rechaza antes de verificar la firma.
    whatsapp_max_body_bytes: int = field(
        default_factory=lambda: _env_int("LIKES999_WHATSAPP_MAX_BODY_BYTES", 64 * 1024)
    )

    #: Token de verificacion del webhook GET (``hub.verify_token``). Vacio por
    #: defecto: sin secreto configurado la verificacion **falla de forma segura**.
    #: Nunca se registra ni se devuelve.
    whatsapp_verify_token: str = field(
        default_factory=lambda: os.environ.get("LIKES999_WHATSAPP_VERIFY_TOKEN", "")
    )

    #: Secreto de aplicacion de Meta para verificar ``X-Hub-Signature-256`` del
    #: webhook POST. Vacio por defecto: sin secreto, toda firma se rechaza.
    whatsapp_app_secret: str = field(
        default_factory=lambda: os.environ.get("LIKES999_WHATSAPP_APP_SECRET", "")
    )

    #: Ventana de idempotencia del webhook, en segundos. Un evento cuyo id ya se
    #: proceso dentro de esta ventana no vuelve a ejecutarse.
    whatsapp_idempotency_window_seconds: int = field(
        default_factory=lambda: _env_int(
            "LIKES999_WHATSAPP_IDEMPOTENCY_WINDOW_SECONDS", 24 * 60 * 60
        )
    )

    #: Days a withdrawn public submission's residual audit row is kept before it
    #: is purged. Mirrors ``follower_retention_days``.
    public_retention_days: int = field(
        default_factory=lambda: _env_int("LIKES999_PUBLIC_RETENTION_DAYS", 30)
    )

    #: Days a ``like_requests`` row is kept before it is purged, whatever its
    #: status. This is the retention for the internal request log, which holds a
    #: UID and the client IP. A withdrawn submission's row has its identifying
    #: fields blanked immediately; this window bounds the residual row.
    request_retention_days: int = field(
        default_factory=lambda: _env_int("LIKES999_REQUEST_RETENTION_DAYS", 30)
    )

    #: Days a ``counter_observations`` row (a stored counter reading, which
    #: carries a UID) is kept before it is purged. Independent of the request
    #: log because a reading can exist without a request.
    observation_retention_days: int = field(
        default_factory=lambda: _env_int("LIKES999_OBSERVATION_RETENTION_DAYS", 30)
    )

    # ------------------------------------------------------------------ #
    # Privacy page: data controller identity
    # ------------------------------------------------------------------ #
    #: Name of the data controller shown on the privacy page. Empty by default
    #: on purpose: the page must never invent a legal identity. While empty, the
    #: page shows an explicit placeholder and public beta approval stays blocked.
    privacy_controller_name: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PRIVACY_CONTROLLER", "").strip()
    )

    #: Contact (email or other channel) for privacy requests. Empty by default;
    #: see ``privacy_controller_name``. The operator must fill and review it.
    privacy_controller_contact: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PRIVACY_CONTACT", "").strip()
    )

    #: Honour ``X-Forwarded-For`` when deriving the client IP for rate limits.
    #: Off by default: the header is attacker-controlled unless a reverse proxy
    #: we operate always overwrites it. Turn on only behind such a proxy.
    trust_forwarded_for: bool = field(
        default_factory=lambda: _env_bool("LIKES999_TRUST_FORWARDED_FOR", False)
    )

    #: Cuantos proxies de confianza hay delante de la aplicacion. Con ``1`` (el
    #: caso de Render, un solo borde) la IP real es la **ultima** entrada de
    #: ``X-Forwarded-For``: esa la anade nuestro propio borde, y un cliente no
    #: puede falsificarla (lo que envia el se antepone y queda a la izquierda).
    #: Tomar la primera, en cambio, dejaria que cualquiera eligiera su propia
    #: cubeta de limite escribiendo la cabecera. ``0`` desactiva el uso de la
    #: cabecera por completo. Solo se aplica con ``trust_forwarded_for`` activo.
    forwarded_for_hops: int = field(
        default_factory=lambda: _env_int("LIKES999_FORWARDED_FOR_HOPS", 1)
    )

    #: Test-only hardening. When true, only loopback clients may reach the admin
    #: panel and the data API; the public portal stays reachable from the LAN.
    #: ``scripts/run_test_server.sh`` enables it so a phone on the same Wi-Fi can
    #: exercise the public flow without exposing administration. Never enable it
    #: in production (see :meth:`validate_for_environment`).
    test_mode: bool = field(
        default_factory=lambda: _env_bool("LIKES999_TEST_MODE", False)
    )

    #: Aplica las migraciones de Alembic durante el arranque (M67 pendiente).
    #: Apagado por defecto: en la suite cada test crea su propia base con
    #: ``create_all`` y encadenar Alembic por prueba multiplicaria el tiempo sin
    #: comprobar nada nuevo. Se enciende en el despliegue, donde la base si
    #: sobrevive entre arranques. Ver :mod:`app.auto_migrations`.
    auto_migrate: bool = field(
        default_factory=lambda: _env_bool("LIKES999_AUTO_MIGRATE", False)
    )

    #: Siembra el escaparate de demostracion al arrancar (ver
    #: :mod:`app.demo_seed`). **Apagado por defecto**: encendido rellena el podio
    #: y el Pase Epico con un grafo real de cuentas de demostracion, que es lo
    #: que evita que el Salon de la Fama quede en "Puesto libre" tras el disco
    #: efimero de Render. Apagado, la base nace honesta y vacia, que es el
    #: comportamiento de la suite y de cualquier despliegue que no lo pida. Las
    #: cuentas sembradas no pueden iniciar sesion (nacen sin contrasena).
    demo_seed: bool = field(
        default_factory=lambda: _env_bool("LIKES999_DEMO_SEED", False)
    )

    #: Serve the interactive API docs (``/docs``, ``/redoc``) and the OpenAPI
    #: schema (``/openapi.json``). They are unauthenticated and enumerate every
    #: route, including the admin panel's, so they are off in production and on
    #: elsewhere unless explicitly overridden.
    enable_api_docs: bool = field(
        default_factory=lambda: _env_bool(
            "LIKES999_ENABLE_API_DOCS",
            os.environ.get("LIKES999_ENV", "dev").strip().lower() != "production",
        )
    )

    # ------------------------------------------------------------------ #
    # Commercial plans and payment gateway (M75)
    # ------------------------------------------------------------------ #
    #: Master switch for the payment buttons on ``/planes``. Off by default.
    #: Even when on, a button only links to the gateway if an *authorized*
    #: delivery provider exists (see ``app.plans.checkout_enabled``): charging
    #: for a delivery the system cannot perform is not a feature.
    payments_enabled: bool = field(
        default_factory=lambda: _env_bool("LIKES999_PAYMENTS_ENABLED", False)
    )

    #: Base URL of the PayPal checkout, e.g. ``https://paypal.me/likesgalaxy999``.
    #: The plan code is appended as a path segment. Empty means "no gateway",
    #: and the buttons stay inert.
    payments_paypal_base_url: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_PAYPAL_BASE_URL", ""
        ).strip().rstrip("/")
    )

    #: PayPal Sandbox API credentials. Read from the environment at startup,
    #: never written to the repository or the logs. Accepts both the plain
    #: names the operator asked for and the ``LIKES999_``-prefixed variants so
    #: either spelling works.
    #:
    #: Presence of these values does **not** open the checkout: ``checkout_enabled``
    #: still requires an authorized delivery provider, so no charge can occur
    #: while real dispatch is disabled. They exist so a future sandbox flow has
    #: its credentials plumbed, and so the app can report honestly whether the
    #: sandbox is configured.
    payments_paypal_client_id: str = field(
        default_factory=lambda: (
            os.environ.get("PAYPAL_CLIENT_ID")
            or os.environ.get("LIKES999_PAYPAL_CLIENT_ID")
            or ""
        ).strip()
    )
    payments_paypal_client_secret: str = field(
        default_factory=lambda: (
            os.environ.get("PAYPAL_CLIENT_SECRET")
            or os.environ.get("LIKES999_PAYPAL_CLIENT_SECRET")
            or ""
        ).strip()
    )
    #: PayPal REST base URL. Defaults to the sandbox host, never the live one:
    #: the live endpoint has to be chosen on purpose.
    payments_paypal_api_base: str = field(
        default_factory=lambda: os.environ.get(
            "PAYPAL_API_BASE", "https://api-m.sandbox.paypal.com"
        ).strip().rstrip("/")
    )

    # ------------------------------------------------------------------ #
    # Google Sign-In (M101) — optional, fail-closed and off by default.
    # ------------------------------------------------------------------ #
    #: Client id of the Google OAuth "Web application" credential. Public by
    #: nature (it travels in the browser), so it is not a secret; it is read
    #: from the environment so the same image works in dev and production.
    google_client_id: str = field(
        default_factory=lambda: (
            os.environ.get("GOOGLE_CLIENT_ID")
            or os.environ.get("LIKES999_GOOGLE_CLIENT_ID")
            or ""
        ).strip()
    )

    #: Client secret of the same credential. It never reaches the browser: it is
    #: only used server-to-server when exchanging the authorization code for the
    #: ID token. Empty means the flow is not usable, so the button stays hidden.
    google_client_secret: str = field(
        default_factory=lambda: (
            os.environ.get("GOOGLE_CLIENT_SECRET")
            or os.environ.get("LIKES999_GOOGLE_CLIENT_SECRET")
            or ""
        ).strip()
    )

    #: Google OAuth endpoints. Overridable so tests can point them at a local
    #: stub; both are public URLs, never credentials.
    google_auth_uri: str = field(
        default_factory=lambda: os.environ.get(
            "GOOGLE_AUTH_URI", "https://accounts.google.com/o/oauth2/v2/auth"
        ).strip()
    )
    google_token_uri: str = field(
        default_factory=lambda: os.environ.get(
            "GOOGLE_TOKEN_URI", "https://oauth2.googleapis.com/token"
        ).strip()
    )

    #: Google's public JWKS endpoint, used to fetch the RSA keys that sign the
    #: ID tokens. Overridable so tests can point at a local key set; it is a
    #: public URL either way, never a credential.
    google_jwks_uri: str = field(
        default_factory=lambda: os.environ.get(
            "GOOGLE_JWKS_URI", "https://www.googleapis.com/oauth2/v3/certs"
        ).strip()
    )

    #: Public origin of this deployment, used to build the OAuth redirect URI
    #: that must match the one registered in the Google console. Falls back to
    #: the request's own origin when empty, which is correct behind Render's
    #: proxy because the forwarded host is the public host.
    google_redirect_base: str = field(
        default_factory=lambda: (
            os.environ.get("LIKES999_PUBLIC_BASE_URL")
            or os.environ.get("GOOGLE_REDIRECT_BASE")
            or ""
        ).strip().rstrip("/")
    )

    @property
    def google_oauth_enabled(self) -> bool:
        """True only when both halves of the credential are configured.

        There is no separate on/off switch on purpose: the code exchange needs
        the id *and* the secret, so with either missing the flow cannot finish.
        Requiring both here means an unconfigured deployment never renders a
        Google button that would dead-end at the callback.
        """
        return bool(self.google_client_id and self.google_client_secret)

    # ------------------------------------------------------------------ #
    # Advertising (M76) — Adsterra units, fail-closed and off by default.
    # ------------------------------------------------------------------ #
    #: Master switch for the third-party ad units. Off by default: while it is
    #: off, the public pages render only the self-contained house slots from
    #: ``app.banners`` and the CSP stays ``default-src 'none'``.
    #:
    #: Turning this on relaxes the Content-Security-Policy for exactly one host
    #: (the ad network), which is a real trade-off on a page that handles UIDs.
    #: That is why it is opt-in, documented, and never enabled by default.
    ads_enabled: bool = field(
        default_factory=lambda: _env_bool("LIKES999_ADS_ENABLED", False)
    )

    #: Full Adsterra invoke script URL, e.g.
    #: ``https://pl12345678.profitableratecpm.com/ab12cd/invoke.js``. Empty
    #: means "no ad network configured": even with ``ads_enabled`` on, no unit
    #: is rendered (a half-configured ad must not draw a broken box).
    ads_adsterra_invoke_url: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_ADSTERRA_INVOKE_URL", ""
        ).strip()
    )

    #: Container id Adsterra gave for the unit, e.g. ``ab12cd``. Empty is
    #: treated the same as an empty invoke URL: nothing is rendered.
    ads_adsterra_container: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_ADSTERRA_CONTAINER", ""
        ).strip()
    )

    # --- M86: economia de creditos (web de usuarios finales) ---------------- #
    #: Bono de bienvenida al registrarse. Se acredita una sola vez.
    welcome_bonus_credits: int = field(
        default_factory=lambda: _env_int("LIKES999_WELCOME_BONUS_CREDITS", 20)
    )

    #: Creditos que otorga ver un anuncio recompensado.
    ad_reward_credits: int = field(
        default_factory=lambda: _env_int("LIKES999_AD_REWARD_CREDITS", 15)
    )

    #: Coste en creditos de un envio de likes.
    send_cost_credits: int = field(
        default_factory=lambda: _env_int("LIKES999_SEND_COST_CREDITS", 50)
    )

    #: Likes que entrega un envio. 30 por defecto (T-46a).
    #:
    #: 30 x 3 envios = 90 likes por cuenta y dia, por debajo del techo real de
    #: Garena por destino (100). Con 80 el plan de 3 envios pedia 240: el
    #: tercer envio del dia no lo puede cubrir ninguna cuenta.
    send_likes: int = field(
        default_factory=lambda: _env_int("LIKES999_SEND_LIKES", 30)
    )

    #: Cooldown entre envios gratuitos, en segundos. 1 hora por defecto.
    send_cooldown_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_SEND_COOLDOWN_SECONDS", 60 * 60)
    )

    #: Envios gratuitos permitidos por usuario y dia UTC. 3 por defecto.
    max_sends_per_day: int = field(
        default_factory=lambda: _env_int("LIKES999_MAX_SENDS_PER_DAY", 3)
    )

    #: Tiempo minimo, en segundos, entre el "play" y la recompensa de un anuncio.
    #: Un anuncio de 20 s no puede recompensarse en 0 s: este margen es lo que
    #: evita que un script reclame el bono instantaneamente.
    ad_min_watch_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_AD_MIN_WATCH_SECONDS", 20)
    )

    #: Tope estricto de anuncios recompensados por usuario y dia UTC. Al llegar,
    #: el boton se deshabilita hasta el dia siguiente. Blindaje de la economia:
    #: sin tope, un script podria acunar creditos sin limite mirando anuncios.
    ad_max_per_day: int = field(
        default_factory=lambda: _env_int("LIKES999_AD_MAX_PER_DAY", 10)
    )

    # --- FASE 14: proveedores externos de video recompensado ---------------- #
    #: Interruptor maestro. Apagado por defecto: un despliegue sin credenciales
    #: no puede emitir sesiones ni aceptar callbacks de recompensa.
    rewarded_ads_enabled: bool = field(
        default_factory=lambda: _env_bool("LIKES999_REWARDED_ADS_ENABLED", False)
    )

    #: ``off``, ``gam``, ``adsterra`` o ``auto``. No se deduce del trafico: el
    #: operador debe declararlo. ``auto`` elige GAM si esta configurado y, si no,
    #: Adsterra. Un valor desconocido se comporta como ``off``.
    rewarded_ads_provider: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_REWARDED_ADS_PROVIDER", "off"
        ).strip().lower()
    )

    #: Clave publica ECDSA que Google usa para firmar SSV. Es publica, no un
    #: secreto; se configura como PEM para no depender de una descarga en vivo.
    gam_ssv_public_key_pem: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_GAM_SSV_PUBLIC_KEY_PEM", ""
        ).strip()
    )

    #: Identificador de la clave de Google. Se publica en el callback; sirve
    #: para diagnostico y para documentar que clave se esperaba.
    gam_ssv_key_id: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_GAM_SSV_KEY_ID", ""
        ).strip()
    )

    #: Margen de frescura del callback SSV. Un callback firmado pero viejo no
    #: prueba una visualizacion reciente.
    gam_ssv_max_age_seconds: int = field(
        default_factory=lambda: _env_int("LIKES999_GAM_SSV_MAX_AGE_SECONDS", 300)
    )

    #: Secreto HMAC del adaptador genérico de proveedor (contrato de
    #: ``app.ad_rewards``). Adsterra no documenta un callback de finalizacion
    #: para publishers; por eso el adaptador solo se activa si el operador
    #: configura un intermediario que firme el evento.
    adsterra_reward_secret: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_ADSTERRA_REWARD_SECRET", ""
        ).strip()
    )

    #: Frescura del evento HMAC del adaptador genérico.
    adsterra_reward_max_age_seconds: int = field(
        default_factory=lambda: _env_int(
            "LIKES999_ADSTERRA_REWARD_MAX_AGE_SECONDS", 300
        )
    )

    # --- Misiones y antifraude ---------------------------------------------- #
    #: Registros permitidos por direccion IP y dia UTC. Frena las granjas de
    #: bots que crean cuentas en serie desde el mismo host.
    signups_per_ip_per_day: int = field(
        default_factory=lambda: _env_int("LIKES999_SIGNUPS_PER_IP_PER_DAY", 5)
    )

    #: Cuentas permitidas por huella de dispositivo. 1 cierra el auto-referido y
    #: el auto-seguimiento por completo; se deja configurable por si una familia
    #: legitima comparte un telefono.
    signups_per_device: int = field(
        default_factory=lambda: _env_int("LIKES999_SIGNUPS_PER_DEVICE", 1)
    )

    #: Antiguedad minima, en horas, para que una cuenta cuente como activa en
    #: las misiones de referidos y seguidores. Una cuenta fantasma recien creada
    #: no vale: hay que esperar.
    mission_min_account_age_hours: int = field(
        default_factory=lambda: _env_int("LIKES999_MISSION_MIN_ACCOUNT_AGE_HOURS", 6)
    )

    #: Acciones reales minimas (publicar, comentar o reaccionar) para que una
    #: cuenta cuente como activa. 1 basta para excluir a la cuenta vacia.
    mission_min_actions_required: int = field(
        default_factory=lambda: _env_int("LIKES999_MISSION_MIN_ACTIONS", 1)
    )

    #: Si esta activo, copiar el enlace de referido cumple la mision diaria de
    #: embajador. Apagado, la mision exige un referido real; encendido, basta el
    #: gesto de compartir, que es lo que promete el texto de la mision.
    mission_referral_share_credit: bool = field(
        default_factory=lambda: _env_bool("LIKES999_MISSION_REFERRAL_SHARE_CREDIT", True)
    )

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    #: Techo real observado de Garena: likes por destino y dia.
    GARENA_DAILY_LIKES_CAP = 100

    def limit_warnings(self) -> list[str]:
        """Avisos **no fatales** de la politica de envios.

        El techo real de Garena por destino es ~100 likes/dia. Si el plan
        promete mas (``send_likes * max_sends_per_day``), el ultimo envio del
        dia no se puede cubrir: se avisa al arrancar en vez de descubrirlo con
        un pedido a medias.
        """
        try:
            total = max(0, int(self.send_likes)) * max(0, int(self.max_sends_per_day))
        except (TypeError, ValueError):
            return []
        if total <= self.GARENA_DAILY_LIKES_CAP:
            return []
        return [
            "El plan diario pide "
            f"{total} likes por cuenta ({self.send_likes} x {self.max_sends_per_day}), "
            f"por encima del techo real de Garena (~{self.GARENA_DAILY_LIKES_CAP} "
            "por destino y dia): el ultimo envio del dia no se puede cubrir. "
            "Baja LIKES999_SEND_LIKES o LIKES999_MAX_SENDS_PER_DAY."
        ]

    def validate_for_environment(self) -> list[str]:
        """Return a list of fatal configuration problems for this environment."""
        problems: list[str] = []
        if self.is_production:
            if not self.api_key_pepper:
                problems.append(
                    "LIKES999_API_KEY_PEPPER es obligatorio en produccion: sin el, "
                    "un volcado de la base de datos expondria las claves API."
                )
            elif len(self.api_key_pepper) < 16:
                problems.append("LIKES999_API_KEY_PEPPER debe tener al menos 16 caracteres.")
            if not (self.admin_password_hash or self.admin_password):
                problems.append(
                    "Define LIKES999_ADMIN_PASSWORD_HASH (preferido) o "
                    "LIKES999_ADMIN_PASSWORD: el panel de administracion no puede "
                    "quedar sin credenciales en produccion."
                )
            if self.dry_run is False and self.active_provider == "simulated":
                problems.append(
                    "LIKES999_DRY_RUN=false con el proveedor 'simulated' no tiene "
                    "sentido: el adaptador simulado nunca envia nada."
                )
            if not self.session_secret:
                problems.append(
                    "LIKES999_SESSION_SECRET es obligatorio en produccion: sin un "
                    "secreto estable, las sesiones del panel no se pueden firmar."
                )
            elif len(self.session_secret) < 32:
                problems.append(
                    "LIKES999_SESSION_SECRET debe tener al menos 32 caracteres."
                )
            if not self.session_cookie_secure:
                problems.append(
                    "LIKES999_SESSION_COOKIE_SECURE debe estar activo en produccion: "
                    "la cookie de sesion no debe viajar por HTTP sin cifrar."
                )
            if self.test_mode:
                problems.append(
                    "LIKES999_TEST_MODE no puede estar activo en produccion: restringe "
                    "el panel a loopback y no debe usarse con datos reales."
                )
            if self.hsts_max_age_seconds > 0 and not self.session_cookie_secure:
                problems.append(
                    "LIKES999_HSTS_MAX_AGE esta activo pero "
                    "LIKES999_SESSION_COOKIE_SECURE no: HSTS solo tiene sentido "
                    "cuando el panel se sirve por HTTPS."
                )

        # La recuperacion por correo es opcional, pero si se declara un
        # proveedor debe estar completo. Un proveedor a medias no puede
        # "parecer" configurado y fallar en cada solicitud.
        if self.email_provider not in ("", "smtp"):
            problems.append(
                "LIKES999_EMAIL_PROVIDER solo admite 'smtp' (o vacio para "
                "desactivar la recuperacion por correo)."
            )
        elif self.email_provider == "smtp":
            if not self.email_from:
                problems.append("LIKES999_EMAIL_FROM es obligatorio con LIKES999_EMAIL_PROVIDER=smtp.")
            if not self.smtp_host:
                problems.append("LIKES999_SMTP_HOST es obligatorio con LIKES999_EMAIL_PROVIDER=smtp.")
            if not (0 < self.smtp_port < 65536):
                problems.append("LIKES999_SMTP_PORT debe estar entre 1 y 65535.")
            if bool(self.smtp_username) != bool(self.smtp_password):
                problems.append(
                    "LIKES999_SMTP_USERNAME y LIKES999_SMTP_PASSWORD deben "
                    "definirse juntos o dejarse ambos vacios."
                )
            if self.smtp_security not in ("starttls", "ssl", "none"):
                problems.append("LIKES999_SMTP_SECURITY solo admite starttls, ssl o none.")
            if self.is_production and self.smtp_security == "none":
                problems.append(
                    "LIKES999_SMTP_SECURITY=none no se permite en produccion: "
                    "las credenciales SMTP no pueden viajar sin TLS."
                )

        # Applies in any environment: the persistence backend must be one we
        # actually implement. Selecting postgres without an implementation must
        # fail loudly here, never fall back to SQLite silently.
        if self.database_type not in ("sqlite",):
            problems.append(
                f"LIKES999_DATABASE_TYPE={self.database_type!r} no esta implementado: "
                "hoy solo se admite 'sqlite'. El adaptador de PostgreSQL existe como "
                "hueco explicito y no se activa hasta tener implementacion y pruebas "
                "propias; no se cambia de base de datos en silencio."
            )

        # A worker must never turn a simulation into a confirmed delivery.
        if self.worker_enabled and self.active_provider == "simulated" and not self.dry_run:
            problems.append(
                "LIKES999_WORKER_ENABLED=true con LIKES999_PROVIDER=simulated exige "
                "LIKES999_DRY_RUN=true: un worker no puede presentar una simulacion "
                "como entrega confirmada."
            )

        # Applies in any environment: an enabled real provider must be complete.
        if self.active_provider == "template":
            if not (
                self.provider_base_url
                and self.provider_api_key
                and self.provider_read_path
                and self.provider_dispatch_path
            ):
                problems.append(
                    "LIKES999_PROVIDER=template exige LIKES999_PROVIDER_BASE_URL, "
                    "LIKES999_PROVIDER_API_KEY, LIKES999_PROVIDER_READ_PATH y "
                    "LIKES999_PROVIDER_DISPATCH_PATH: sin los cuatro, el adaptador "
                    "no se construye y el envio real no es posible."
                )
            if self.dry_run is False and not self.provider_authorization_reference:
                problems.append(
                    "LIKES999_DRY_RUN=false con LIKES999_PROVIDER=template exige "
                    "LIKES999_PROVIDER_AUTHORIZATION_REFERENCE: un envio real sin "
                    "autorizacion escrita verificable no se permite."
                )

        # Applies in any environment: the controlled sandbox must never be
        # enabled without a host allowlist, or "sandbox" would mean "any host".
        if self.sandbox_dispatch_enabled and not self.sandbox_allowed_hosts:
            problems.append(
                "LIKES999_SANDBOX_DISPATCH_ENABLED=true exige "
                "LIKES999_SANDBOX_ALLOWED_HOSTS: un sandbox sin lista de hosts "
                "permitidos equivale a permitir cualquier destino."
            )
        if self.sandbox_dispatch_enabled and self.dry_run is False:
            if not self.provider_authorization_reference:
                problems.append(
                    "Envio controlado (sandbox) con LIKES999_DRY_RUN=false exige "
                    "LIKES999_PROVIDER_AUTHORIZATION_REFERENCE: ni el sandbox se "
                    "usa sin autorizacion escrita verificable."
                )
        return problems


settings = Settings()
