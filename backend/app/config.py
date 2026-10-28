"""Application settings.

Region codes are treated as *configuration*, not as facts baked into code.
The values below are the codes the project is expected to target (LATAM/BR),
but they must be confirmed against each provider's own documentation before a
real adapter is enabled. See ``docs/PROVIDERS.md``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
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


@dataclass(frozen=True)
class Settings:
    app_name: str = "LIKES 999"
    version: str = "0.4.0"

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

    #: API key for that service. Never logged, never returned to clients.
    profile_api_key: str = field(
        default_factory=lambda: os.environ.get("LIKES999_PROFILE_API_KEY", "")
    )

    #: Timeout, in seconds, for a read-only profile lookup. Kept short so a
    #: hung provider degrades to INDETERMINADA instead of blocking a worker.
    profile_api_timeout_seconds: float = field(
        default_factory=lambda: float(
            os.environ.get("LIKES999_PROFILE_API_TIMEOUT", "10")
        )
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

    #: True when session cookies should carry the ``Secure`` flag. On by
    #: default outside development so a cookie is never sent over plain HTTP;
    #: in development it is off so the panel works over local HTTP.
    session_cookie_secure: bool = field(
        default_factory=lambda: _env_bool(
            "LIKES999_SESSION_COOKIE_SECURE",
            os.environ.get("LIKES999_ENV", "dev").strip().lower() != "dev",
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
    # Public portal (unauthenticated, per-IP limited)
    # ------------------------------------------------------------------ #
    #: Read requests (profile lookup, status check) per IP per rolling hour.
    public_reads_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_PUBLIC_READS_PER_HOUR", 60)
    )

    #: Write requests (submission, consent, withdrawal) per IP per rolling hour.
    public_writes_per_hour: int = field(
        default_factory=lambda: _env_int("LIKES999_PUBLIC_WRITES_PER_HOUR", 20)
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

    #: Test-only hardening. When true, only loopback clients may reach the admin
    #: panel and the data API; the public portal stays reachable from the LAN.
    #: ``scripts/run_test_server.sh`` enables it so a phone on the same Wi-Fi can
    #: exercise the public flow without exposing administration. Never enable it
    #: in production (see :meth:`validate_for_environment`).
    test_mode: bool = field(
        default_factory=lambda: _env_bool("LIKES999_TEST_MODE", False)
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

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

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
        return problems


settings = Settings()
