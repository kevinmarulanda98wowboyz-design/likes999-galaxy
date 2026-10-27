"""Application settings.

Region codes are treated as *configuration*, not as facts baked into code.
The values below are the codes the project is expected to target (LATAM/BR),
but they must be confirmed against each provider's own documentation before a
real adapter is enabled. See ``docs/providers-comparison.md``.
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


@dataclass(frozen=True)
class Settings:
    app_name: str = "LIKES 999"
    version: str = "0.1.0"

    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "LIKES999_DATABASE_URL", "sqlite:///./likes999.db"
        )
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


settings = Settings()
