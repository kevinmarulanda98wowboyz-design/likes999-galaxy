"""Registro de proveedores por Tier (Regla 86).

Lee ``config/providers.yaml`` y construye solo adaptadores que pueden operar.
Tier A/B se autorizan por defecto con referencia de evidencia; Tier C queda
fuera hasta que exista la clave del tercero. Nada se activa por un 200: el
router exige baseline y delta medidos.
"""

from __future__ import annotations

import datetime as dt
import os
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml
from cryptography.fernet import Fernet

from ..wire.adapters.likesffx import SITEKEY, SUPABASE_URL_DEFAULT, LikesFFXAdapter
from ..wire.adapters.tier_b import LikeFFAdapter, LimiteLikeAdapter, LikesFFAdapter
from ..wire.idempotency import IdempotencyStore
from ..wire.keypool import DEFAULT_PATH as KEYPOOL_DEFAULT_PATH
from ..wire.keypool import KeyPool, KeyPoolError
from ..wire.pipeline import WirePipeline
from ..wire.quota import Quota
from ..wire.router import RouterState, TransportAdapter, WireRouter
from ..wire.vault import WireVault
from ..wire.windows import WindowSchedule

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
    """Vault con clave persistente.

    Sin ``LIKES999_WIRE_VAULT_KEY`` la clave se guarda junto al vault (0600).
    Un refresh token de Supabase rota en cada uso: si la clave cambiara en cada
    reinicio, el token guardado sería ilegible y el adaptador volvería a
    ``sin_adaptador``.
    """
    path = str(env.get("LIKES999_WIRE_VAULT") or "").strip()
    if not path:
        path = str(Path(tempfile.gettempdir()) / "likes999-wire-vault.json")
    key = str(env.get("LIKES999_WIRE_VAULT_KEY") or "").strip()
    if not key:
        keyfile = Path(path).with_suffix(".key")
        try:
            key = keyfile.read_text(encoding="utf-8").strip()
        except OSError:
            key = ""
        if not key:
            key = Fernet.generate_key().decode("ascii")
            try:
                keyfile.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                key = keyfile.read_text(encoding="utf-8").strip()
            except OSError:
                # Sin disco escribible no se puede prometer persistencia; la
                # clave vive solo en este proceso y el fallo se verá al reiniciar.
                pass
            else:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(key)
                try:
                    os.chmod(keyfile, 0o600)
                except OSError:
                    pass
    return WireVault(path, key=key)


def _garena_meter_missing(env: dict[str, str]) -> tuple[str, ...]:
    """El medidor es Garena: sin sus claves de perfil no hay veredicto."""
    if not (
        str(env.get("GARENA_MAIN_KEY") or "").strip()
        and str(env.get("GARENA_MAIN_IV") or "").strip()
    ):
        return ("medidor_garena",)
    return ()


def _keypool(env: dict[str, str], *, use_default: bool) -> KeyPool | None:
    """Pool de claves públicas. En tests el entorno es explícito y no se lee."""
    raw = str(env.get("LIKES999_KEYPOOL") or env.get("FF_KEYS") or "").strip()
    if not raw and not use_default:
        return None
    try:
        return KeyPool(raw or KEYPOOL_DEFAULT_PATH)
    except KeyPoolError:
        return None


def _public_key(pool: KeyPool | None, provider: str, *kinds: str) -> str:
    if pool is None:
        return ""
    for kind in kinds:
        value = pool.get(provider, kind)
        if value:
            return value
    return ""


def likesffx_public_config(
    env: dict[str, str] | None = None,
    keypool: KeyPool | None = None,
) -> dict[str, str]:
    """Datos públicos de likesffx, disponibles aunque falte la cuenta operadora.

    El endpoint de vinculación necesita la anon key antes de que exista un
    refresh token. No devuelve ni lee secretos.
    """
    active_env = dict(os.environ if env is None else env)
    pool = keypool
    if pool is None:
        pool = _keypool(active_env, use_default=True)
    return {
        "anon_key": str(
            active_env.get("LIKESFFX_SUPABASE_ANON_KEY")
            or _public_key(pool, "likesffx", "anon_key", "supabase_jwt")
            or ""
        ).strip(),
        "supabase_url": str(
            active_env.get("LIKESFFX_SUPABASE_URL")
            or _public_key(pool, "likesffx", "supabase_url")
            or SUPABASE_URL_DEFAULT
        ).strip(),
        "sitekey": str(
            active_env.get("LIKESFFX_TURNSTILE_SITEKEY")
            or _public_key(pool, "likesffx", "turnstile_sitekey")
            or SITEKEY
        ).strip(),
    }


def _optional_vault(env: dict[str, str]) -> WireVault | None:
    key = str(env.get("LIKES999_WIRE_VAULT_KEY") or "").strip()
    path = str(env.get("LIKES999_WIRE_VAULT") or "").strip()
    if not key and not path:
        return None
    try:
        return _vault(env)
    except Exception:
        return None


def _likeff_device_file(env: dict[str, str]) -> Path:
    raw = str(env.get("LIKES999_LIKEOFF_DEVICE_FILE") or "").strip()
    return Path(raw).expanduser() if raw else Path.home() / ".ff_likeff_device"


def _persistent_likeff_device(env: dict[str, str], *, rotate: bool) -> str:
    """``device_id`` estable entre corridas cuando no hay vault configurado."""
    path = _likeff_device_file(env)
    current = ""
    if not rotate:
        try:
            current = path.read_text(encoding="utf-8").strip()
        except OSError:
            current = ""
    if current:
        return current
    value = uuid.uuid4().hex
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(value)
        tmp.replace(path)
        os.chmod(path, 0o600)
    except OSError:
        pass
    return value


def _build_likesff(
    spec: ProviderSpec,
    env: dict[str, str],
    measure: MeasureFn | None,
    pool: KeyPool | None = None,
) -> tuple[TransportAdapter | None, tuple[str, ...]]:
    refresh = str(env.get("LIKESFF_REFRESH_TOKEN") or "").strip()
    web_key = str(
        env.get("LIKESFF_WEB_API_KEY")
        or env.get("LIKESFF_WEB_KEY")
        or _public_key(pool, "likesff", "firebase_key")
        or ""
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
    spec: ProviderSpec,
    env: dict[str, str],
    measure: MeasureFn | None,
    pool: KeyPool | None = None,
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
    spec: ProviderSpec,
    env: dict[str, str],
    measure: MeasureFn | None,
    pool: KeyPool | None = None,
) -> tuple[TransportAdapter | None, tuple[str, ...]]:
    anon = str(
        env.get("LIKESFF_LIKEOFF_ANON")
        or _public_key(pool, "likeff", "anon_key", "supabase_jwt")
        or ""
    ).strip()
    missing: list[str] = []
    if not anon:
        missing.append("LIKESFF_LIKEOFF_ANON")
    missing.extend(_garena_meter_missing(env))
    if missing:
        return None, tuple(missing)
    vault = _optional_vault(env)
    rotate = str(env.get("LIKESFF_LIKEOFF_ROTATE_DEVICE") or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "si",
        "sí",
    )
    device_id = ""
    if vault is not None:
        try:
            device_id = vault.get_device_id("likeff")
        except Exception:
            device_id = ""
    if vault is None:
        device_id = _persistent_likeff_device(env, rotate=rotate)
    adapter = LikeFFAdapter(
        anon,
        measure,
        authorization_reference=spec.authorization_reference,
        device_id=device_id,
        vault=vault,
        rotate_device_id=rotate and vault is not None,
    )
    return adapter, ()


def _build_likesffx(
    spec: ProviderSpec,
    env: dict[str, str],
    measure: MeasureFn | None,
    pool: KeyPool | None = None,
    *,
    refresh_override: str | None = None,
    account_override: str | None = None,
    refresh_sink: Callable[[str], None] | None = None,
) -> tuple[TransportAdapter | None, tuple[str, ...]]:
    public = likesffx_public_config(env, pool)
    anon = public["anon_key"]
    supabase_url = public["supabase_url"]
    sitekey = public["sitekey"]
    vault = _vault(env)
    use_override = refresh_override is not None
    if use_override:
        # Credencial del usuario: no se mezcla con la del operador ni se
        # escribe en el vault compartido.
        refresh = str(refresh_override or "").strip()
    else:
        # Un refresh token de Supabase rota en cada uso. Si el vault ya tiene
        # uno guardado, es el vigente; el de entorno solo es semilla inicial.
        try:
            stored_refresh = vault.get_refresh_token("likesffx")
        except Exception:
            stored_refresh = ""
        refresh = stored_refresh or str(
            env.get("LIKESFFX_REFRESH_TOKEN") or ""
        ).strip()
    turnstile = str(env.get("LIKESFFX_TURNSTILE_TOKEN") or "").strip()
    missing: list[str] = []
    if not anon:
        missing.append("LIKESFFX_SUPABASE_ANON_KEY")
    if not refresh:
        missing.append("LIKESFFX_REFRESH_TOKEN")
    missing.extend(_garena_meter_missing(env))
    if missing:
        return None, tuple(missing)

    if refresh and not use_override:
        vault.put_refresh_token("likesffx", refresh)
    if turnstile and not use_override:
        # Semilla para la CLI. El endpoint público aporta el suyo por envío.
        vault.put_turnstile(sitekey, turnstile)
    idem_path = str(env.get("LIKES999_WIRE_IDEMPOTENCY") or "").strip()
    idem = IdempotencyStore(
        idem_path or str(Path(tempfile.gettempdir()) / "likes999-wire-idem.json")
    )
    account = str(
        account_override
        if account_override is not None
        else env.get("LIKESFFX_ACCOUNT") or ""
    ).strip()
    adapter = LikesFFXAdapter(
        supabase_url=supabase_url,
        anon_key=anon,
        refresh_token=refresh,
        vault=vault,
        sitekey=sitekey,
        idempotency=idem,
        measure=measure,
        account=account,
        refresh_sink=refresh_sink,
    )
    adapter.authorization_reference = spec.authorization_reference
    return adapter, ()


def build_entries(
    *,
    config_path: str | Path | None = None,
    env: dict[str, str] | None = None,
    measure: MeasureFn | None = None,
    keypool: KeyPool | None = None,
    use_keypool: bool | None = None,
    likesffx_refresh: str | None = None,
    likesffx_account: str | None = None,
    likesffx_refresh_sink: Callable[[str], None] | None = None,
) -> list[TierEntry]:
    active_env = dict(os.environ if env is None else env)
    pool = keypool
    if pool is None and (env is None if use_keypool is None else use_keypool):
        pool = _keypool(active_env, use_default=True)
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
        if spec.name == "likesffx":
            adapter, missing = _build_likesffx(
                spec,
                active_env,
                measure,
                pool,
                refresh_override=likesffx_refresh,
                account_override=likesffx_account,
                refresh_sink=likesffx_refresh_sink,
            )
        else:
            adapter, missing = builder(spec, active_env, measure, pool)
        entries.append(TierEntry(spec, adapter, missing))
    return entries


def resolver_measure(uid: str, region: str) -> int | None:
    """Lectura independiente vía el resolver de perfiles activo.

    Solo devuelve un contador cuando el resolver lo observó y la región no es
    ambigua. Un ``None`` obliga al adaptador a fallar cerrado.
    """
    from . import active_resolver

    resolver = active_resolver()
    likes_for = getattr(resolver, "likes_for", None)
    if callable(likes_for):
        try:
            likes = likes_for(str(uid), str(region))
        except Exception:
            return None
        return int(likes) if likes is not None else None
    try:
        result = resolver.resolve(str(uid))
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
    def from_env(
        cls,
        *,
        measure: MeasureFn | None = None,
        config_path: str | Path | None = None,
        keypool: KeyPool | None = None,
        use_keypool: bool | None = None,
        likesffx_refresh: str | None = None,
        likesffx_account: str | None = None,
        likesffx_refresh_sink: Callable[[str], None] | None = None,
    ) -> "TierRegistry":
        """Construye el registro leyendo ``os.environ``.

        El medidor por defecto es el resolver de perfiles activo: un envío sin
        lectura independiente del contador queda en ``sin_baseline``, nunca se
        declara entregado. ``likesffx_refresh`` permite usar la credencial de
        un usuario en vez de la cuenta operadora; el sink persiste la rotación.
        """
        return cls.from_config(
            config_path=config_path,
            env=None,
            measure=measure or resolver_measure,
            keypool=keypool,
            use_keypool=use_keypool,
            likesffx_refresh=likesffx_refresh,
            likesffx_account=likesffx_account,
            likesffx_refresh_sink=likesffx_refresh_sink,
        )

    @classmethod
    def from_config(
        cls,
        *,
        config_path: str | Path | None = None,
        env: dict[str, str] | None = None,
        measure: MeasureFn | None = None,
        keypool: KeyPool | None = None,
        use_keypool: bool | None = None,
        likesffx_refresh: str | None = None,
        likesffx_account: str | None = None,
        likesffx_refresh_sink: Callable[[str], None] | None = None,
    ) -> "TierRegistry":
        return cls(
            build_entries(
                config_path=config_path,
                env=env,
                measure=measure,
                keypool=keypool,
                use_keypool=use_keypool,
                likesffx_refresh=likesffx_refresh,
                likesffx_account=likesffx_account,
                likesffx_refresh_sink=likesffx_refresh_sink,
            )
        )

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

    def pipeline(
        self,
        *,
        contract_path: str | Path | None = None,
        windows: WindowSchedule | None = None,
        state_dir: str | Path | None = None,
        quota: Quota | None = None,
        quota_today: str | None = None,
        vault: WireVault | None = None,
        clock=None,
        dedup_day_fn: Callable[[dt.datetime], str] | None = None,
    ) -> WirePipeline:
        return WirePipeline(
            self,
            contract_path=contract_path,
            windows=windows,
            state_dir=state_dir,
            quota=quota,
            quota_today=quota_today,
            vault=vault,
            clock=clock,
            dedup_day_fn=dedup_day_fn,
        )

    def route(
        self,
        uid: str,
        region: str,
        *,
        operation_id: str = "",
        mode: str = "probing",
        surface: str = "",
        turnstile: str = "",
        quota_today: str | None = None,
        dedup_day_fn: Callable[[dt.datetime], str] | None = None,
    ) -> dict:
        return self.pipeline(
            quota_today=quota_today, dedup_day_fn=dedup_day_fn
        ).dispatch(
            uid,
            region,
            operation_id=operation_id,
            mode=mode,
            surface=surface,
            turnstile=turnstile,
        )


__all__ = [
    "DEFAULT_CONFIG",
    "ProviderSpec",
    "TierEntry",
    "TierRegistry",
    "build_entries",
    "load_specs",
    "resolver_measure",
]
