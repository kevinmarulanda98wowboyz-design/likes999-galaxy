"""Registro de proveedores por Tier (Regla 86).

Lee ``config/providers.yaml`` y construye solo adaptadores que pueden operar.
Tier A/B se autorizan por defecto con referencia de evidencia; Tier C queda
fuera hasta que exista la clave del tercero. Nada se activa por un 200: el
router exige baseline y delta medidos.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml
from cryptography.fernet import Fernet

from ..wire.adapters.likesffx import SITEKEY, LikesFFXAdapter
from ..wire.adapters.tier_b import LikeFFAdapter, LimiteLikeAdapter, LikesFFAdapter
from ..wire.idempotency import IdempotencyStore
from ..wire.router import RouterState, TransportAdapter, WireRouter
from ..wire.vault import WireVault

_MODULE = Path(__file__).resolve()
# repo: backend/app/providers/... -> parents[3]; image: /app/app/providers/... -> parents[2]
REPO_ROOT = _MODULE.parents[3]
if not (REPO_ROOT / "config" / "providers.yaml").exists():
    REPO_ROOT = _MODULE.parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config" / "providers.yaml"
VALID_TIERS = ("A", "B", "C")
MeasureFn = Callable[[str, str], int | None]


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    tier: str
    enabled: bool
    authorized: bool
    authorization_reference: str
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class TierEntry:
    spec: ProviderSpec
    adapter: TransportAdapter | None = None
    missing: tuple[str, ...] = ()

    @property
    def ready(self) -> bool:
        return bool(
            self.adapter is not None
            and self.spec.enabled
            and self.spec.authorized
            and self.spec.tier in ("A", "B")
            and not self.missing
            and self.adapter.health()
        )

    def describe(self) -> dict[str, Any]:
        adapter = self.adapter
        return {
            "name": self.spec.name,
            "tier": self.spec.tier,
            "enabled": self.spec.enabled,
            "authorized": self.spec.authorized,
            "authorization_reference": self.spec.authorization_reference,
            "ready": self.ready,
            "missing": list(self.missing),
            "transport": adapter.__class__.__name__ if adapter else "",
            "regions": list(getattr(adapter, "regions", ()) or ()),
            "limite_dia": int(getattr(adapter, "limite_dia", 0) or 0),
        }


def load_specs(path: str | Path | None = None) -> list[ProviderSpec]:
    config_path = Path(path or DEFAULT_CONFIG)
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    raw_items = data.get("providers") if isinstance(data, dict) else None
    if not isinstance(raw_items, list):
        return []

    specs: list[ProviderSpec] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        tier = str(item.get("tier") or "").strip().upper()
        if not name or tier not in VALID_TIERS:
            continue
        enabled = bool(item.get("enabled", False))
        authorized = bool(item.get("authorized", tier in ("A", "B")))
        reference = str(item.get("authorization_reference") or "").strip()
        if tier == "C":
            authorized = False
        if tier in ("A", "B") and authorized and not reference:
            authorized = False
        specs.append(
            ProviderSpec(
                name=name,
                tier=tier,
                enabled=enabled,
                authorized=authorized,
                authorization_reference=reference,
                raw=dict(item),
            )
        )
    return specs


def _vault(env: dict[str, str]) -> WireVault:
    key = str(env.get("LIKES999_WIRE_VAULT_KEY") or "").strip()
    path = str(env.get("LIKES999_WIRE_VAULT") or "").strip()
    if not key:
        key = Fernet.generate_key().decode("ascii")
        path = path or str(Path(tempfile.gettempdir()) / "likes999-wire-vault.json")
    return WireVault(path or None, key=key)


def _garena_meter_missing(env: dict[str, str]) -> tuple[str, ...]:
    """El medidor es Garena: sin sus claves de perfil no hay veredicto."""
    if not (
        str(env.get("GARENA_MAIN_KEY") or "").strip()
        and str(env.get("GARENA_MAIN_IV") or "").strip()
    ):
        return ("medidor_garena",)
    return ()


def _build_likesff(
    spec: ProviderSpec, env: dict[str, str], measure: MeasureFn | None
) -> tuple[TransportAdapter | None, tuple[str, ...]]:
    refresh = str(env.get("LIKESFF_REFRESH_TOKEN") or "").strip()
    web_key = str(
        env.get("LIKESFF_WEB_API_KEY") or env.get("LIKESFF_WEB_KEY") or ""
    ).strip()
    missing = tuple(
        name
        for name, value in (
            ("LIKESFF_REFRESH_TOKEN", refresh),
            ("LIKESFF_WEB_API_KEY", web_key),
        )
        if not value
    )
    missing += _garena_meter_missing(env)
    if missing:
        return None, missing
    adapter = LikesFFAdapter(
        refresh,
        web_key,
        measure,
        authorization_reference=spec.authorization_reference,
    )
    return adapter, ()


def _build_limitelike(
    spec: ProviderSpec, env: dict[str, str], measure: MeasureFn | None
) -> tuple[TransportAdapter | None, tuple[str, ...]]:
    code = str(env.get("LIMITELIKE_CODE") or "").strip()
    missing = () if code else ("LIMITELIKE_CODE",)
    missing += _garena_meter_missing(env)
    if missing:
        return None, missing
    adapter = LimiteLikeAdapter(
        lambda: code,
        measure,
        authorization_reference=spec.authorization_reference,
    )
    return adapter, ()


def _build_likeff(
    spec: ProviderSpec, env: dict[str, str], measure: MeasureFn | None
) -> tuple[TransportAdapter | None, tuple[str, ...]]:
    anon = str(env.get("LIKESFF_LIKEOFF_ANON") or "").strip()
    missing: list[str] = []
    if not anon:
        missing.append("LIKESFF_LIKEOFF_ANON")
    missing.extend(_garena_meter_missing(env))
    if missing:
        return None, tuple(missing)
    vault = _vault(env)
    try:
        device_id = vault.get_device_id("likeff")
    except Exception:
        # Sin LIKES999_WIRE_VAULT_KEY el vault usa una clave efimera: no se
        # puede leer lo que escribio otro proceso. Se usa uno nuevo.
        device_id = ""
    if not device_id:
        device_id = uuid.uuid4().hex
        persisted = True
        try:
            vault.put_device_id("likeff", device_id)
        except Exception:
            persisted = False
    adapter = LikeFFAdapter(
        anon,
        measure,
        authorization_reference=spec.authorization_reference,
        device_id=device_id,
    )
    return adapter, ()


def _build_likesffx(
    spec: ProviderSpec, env: dict[str, str], measure: MeasureFn | None
) -> tuple[TransportAdapter | None, tuple[str, ...]]:
    anon = str(env.get("LIKESFFX_SUPABASE_ANON_KEY") or "").strip()
    refresh = str(env.get("LIKESFFX_REFRESH_TOKEN") or "").strip()
    turnstile = str(env.get("LIKESFFX_TURNSTILE_TOKEN") or "").strip()
    missing: list[str] = []
    if not anon:
        missing.append("LIKESFFX_SUPABASE_ANON_KEY")
    if not refresh:
        missing.append("LIKESFFX_REFRESH_TOKEN")
    if not turnstile:
        missing.append("LIKESFFX_TURNSTILE_TOKEN")
    missing.extend(_garena_meter_missing(env))
    if missing:
        return None, tuple(missing)

    vault = _vault(env)
    vault.put_refresh_token("likesffx", refresh)
    vault.put_turnstile(SITEKEY, turnstile)
    idem_path = str(env.get("LIKES999_WIRE_IDEMPOTENCY") or "").strip()
    idem = IdempotencyStore(
        idem_path or str(Path(tempfile.gettempdir()) / "likes999-wire-idem.json")
    )
    adapter = LikesFFXAdapter(
        anon_key=anon,
        refresh_token=refresh,
        vault=vault,
        idempotency=idem,
        measure=measure,
    )
    adapter.authorization_reference = spec.authorization_reference
    return adapter, ()


def build_entries(
    *,
    config_path: str | Path | None = None,
    env: dict[str, str] | None = None,
    measure: MeasureFn | None = None,
) -> list[TierEntry]:
    active_env = dict(os.environ if env is None else env)
    entries: list[TierEntry] = []
    builders = {
        "likeff": _build_likeff,
        "likesff": _build_likesff,
        "limitelike": _build_limitelike,
        "likesffx": _build_likesffx,
    }
    for spec in load_specs(config_path):
        if spec.tier == "C":
            missing = ("tier_c",)
            falta = str(spec.raw.get("falta") or "").strip()
            if falta:
                missing += (falta,)
            entries.append(TierEntry(spec, None, missing))
            continue
        if not spec.enabled:
            entries.append(TierEntry(spec, None, ("deshabilitado",)))
            continue
        if not spec.authorized:
            missing = ("no_autorizado",)
            falta = str(spec.raw.get("falta") or "").strip()
            if falta:
                missing += (falta,)
            entries.append(TierEntry(spec, None, missing))
            continue
        builder = builders.get(spec.name)
        if builder is None:
            entries.append(TierEntry(spec, None, ("adaptador_no_implementado",)))
            continue
        adapter, missing = builder(spec, active_env, measure)
        entries.append(TierEntry(spec, adapter, missing))
    return entries


def resolver_measure(uid: str, region: str) -> int | None:
    """Lectura independiente vía el resolver de perfiles activo.

    Solo devuelve un contador cuando el resolver lo observó y la región no es
    ambigua. Un ``None`` obliga al adaptador a fallar cerrado.
    """
    from . import active_resolver

    try:
        result = active_resolver().resolve(str(uid))
    except Exception:
        return None
    if not result.likes_verified or result.likes is None:
        return None
    if not result.region or result.region.upper() != str(region).upper():
        return None
    return int(result.likes)


class TierRegistry:
    def __init__(self, entries: list[TierEntry]) -> None:
        self.entries = entries

    @classmethod
    def from_config(
        cls,
        *,
        config_path: str | Path | None = None,
        env: dict[str, str] | None = None,
        measure: MeasureFn | None = None,
    ) -> "TierRegistry":
        return cls(build_entries(config_path=config_path, env=env, measure=measure))

    def describe(self) -> list[dict[str, Any]]:
        return [entry.describe() for entry in self.entries]

    def get(self, name: str) -> TierEntry | None:
        target = str(name or "").strip()
        for entry in self.entries:
            if entry.spec.name == target:
                return entry
        return None

    def ready_provider_names(self) -> list[str]:
        """Proveedores habilitados por doctrina (Tier A/B autorizados).

        Es la lista de candidatos que la Regla 86 permite construir; no
        certifica credenciales ni delta. Para despacho real se usa
        :meth:`ready_adapters`, que sigue fallando cerrado sin medidor.
        """
        return [
            entry.spec.name
            for entry in self.entries
            if entry.spec.enabled
            and entry.spec.authorized
            and entry.spec.tier in ("A", "B")
        ]

    def ready_adapters(self) -> list[TransportAdapter]:
        return [entry.adapter for entry in self.entries if entry.ready and entry.adapter]

    def router(self, *, state_path: str | Path | None = None) -> WireRouter:
        path = state_path or os.environ.get("LIKES999_WIRE_STATE") or (
            str(Path(tempfile.gettempdir()) / "likes999-wire-router.json")
        )
        return WireRouter(self.ready_adapters(), RouterState(path))

    def route(self, uid: str, region: str, *, operation_id: str = "") -> dict:
        return self.router().send(uid, region, operation_id=operation_id)


__all__ = [
    "DEFAULT_CONFIG",
    "ProviderSpec",
    "TierEntry",
    "TierRegistry",
    "build_entries",
    "load_specs",
    "resolver_measure",
]
