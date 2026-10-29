"""M58 — integration readiness for a real dispatch provider.

The pipeline (API -> service -> provider -> transport -> verification) is already
complete; what blocks a real dispatch is *configuration plus authorization*, not
missing code. This module turns that into a machine-readable answer: it reports
**exactly** which prerequisites are met and which are missing, split into the two
kinds that matter:

* **Técnicos** — things we can satisfy ourselves (a base URL, a read path, a
  dispatch path, a declared region, a supported authentication mode).
* **Autorización** — things only an external party can grant (an API key issued
  to us and a written authorization reference).

It performs **no I/O**: it inspects settings and the provider registry only. It
never enables a dispatch, never reads a secret, and never claims an operation was
accepted. Its whole value is telling the truth about what is missing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: The two kinds of prerequisite. Technical ones we can fulfil; an authorization
#: one is external and cannot be produced by any amount of code.
KIND_TECNICO = "tecnico"
KIND_AUTORIZACION = "autorizacion"


@dataclass(frozen=True)
class Requirement:
    """One prerequisite for a real dispatch."""

    key: str
    kind: str
    satisfied: bool
    detail: str
    env: str = ""

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "kind": self.kind,
            "satisfied": self.satisfied,
            "detail": self.detail,
            "env": self.env,
        }


@dataclass
class IntegrationReadiness:
    """The readiness verdict for one provider key."""

    provider: str
    configured: bool
    authorized: bool
    dry_run: bool
    requirements: list[Requirement] = field(default_factory=list)

    @property
    def technical_missing(self) -> list[Requirement]:
        return [r for r in self.requirements if r.kind == KIND_TECNICO and not r.satisfied]

    @property
    def authorization_missing(self) -> list[Requirement]:
        return [r for r in self.requirements if r.kind == KIND_AUTORIZACION and not r.satisfied]

    @property
    def ready_for_real_dispatch(self) -> bool:
        """True only when every requirement is met *and* dry-run is lifted.

        Deliberately conservative: even a fully configured, authorized provider
        is not "ready" while the global dry-run flag is on, because the pipeline
        will still simulate.
        """
        return not self.technical_missing and not self.authorization_missing and not self.dry_run

    @property
    def blocking_reason(self) -> str:
        """A single sentence naming the exact external requirement, if any."""
        if self.authorization_missing:
            names = ", ".join(r.env or r.key for r in self.authorization_missing)
            return (
                "Bloqueo de AUTORIZACION: falta un requisito que solo puede "
                f"aportar un tercero ({names}). Ningun cambio de codigo lo resuelve."
            )
        if self.technical_missing:
            names = ", ".join(r.env or r.key for r in self.technical_missing)
            return f"Bloqueo TECNICO: falta configurar {names}."
        if self.dry_run:
            return (
                "Todo lo verificable esta presente, pero LIKES999_DRY_RUN sigue "
                "activo: el pipeline simula y no envia."
            )
        return "Sin bloqueos detectados."

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "configured": self.configured,
            "authorized": self.authorized,
            "dry_run": self.dry_run,
            "ready_for_real_dispatch": self.ready_for_real_dispatch,
            "blocking_reason": self.blocking_reason,
            "technical_missing": [r.to_dict() for r in self.technical_missing],
            "authorization_missing": [r.to_dict() for r in self.authorization_missing],
            "requirements": [r.to_dict() for r in self.requirements],
        }


def _settings():
    from .config import settings

    return settings


def assess_readiness(*, settings=None, provider=None) -> IntegrationReadiness:
    """Report what is missing before a real dispatch could proceed.

    ``settings`` and ``provider`` are injectable so this is testable without
    touching the environment or the registry. No network call is made.
    """
    s = settings if settings is not None else _settings()

    if provider is None:
        from .providers import get_provider

        try:
            provider = get_provider(s.active_provider)
        except Exception:  # provider desconocido: se reporta como no configurado
            provider = None

    reqs: list[Requirement] = []

    # --- Técnicos ------------------------------------------------------- #
    reqs.append(
        Requirement(
            "base_url",
            KIND_TECNICO,
            bool(s.provider_base_url),
            "URL base del proveedor autorizado.",
            "LIKES999_PROVIDER_BASE_URL",
        )
    )
    reqs.append(
        Requirement(
            "read_path",
            KIND_TECNICO,
            bool(s.provider_read_path),
            "Ruta de LECTURA del contador (para verificar antes/despues).",
            "LIKES999_PROVIDER_READ_PATH",
        )
    )
    reqs.append(
        Requirement(
            "dispatch_path",
            KIND_TECNICO,
            bool(s.provider_dispatch_path),
            "Ruta de ENVIO de la operacion.",
            "LIKES999_PROVIDER_DISPATCH_PATH",
        )
    )
    reqs.append(
        Requirement(
            "regions_declared",
            KIND_TECNICO,
            bool(s.provider_regions),
            "Regiones que la documentacion del proveedor dice servir (BR/SAC/US/NA).",
            "LIKES999_PROVIDER_REGIONS",
        )
    )
    auth_mode_ok = provider is not None and not getattr(provider, "requires_player_password", False)
    reqs.append(
        Requirement(
            "auth_mode_uid_only",
            KIND_TECNICO,
            auth_mode_ok,
            "El adaptador no exige la contrasena del jugador (solo UID + clave de API).",
        )
    )

    # --- Autorización --------------------------------------------------- #
    reqs.append(
        Requirement(
            "api_key",
            KIND_AUTORIZACION,
            bool(s.provider_api_key),
            "Credencial emitida para LIKES999 por el proveedor autorizado.",
            "LIKES999_PROVIDER_API_KEY",
        )
    )
    reqs.append(
        Requirement(
            "authorization_reference",
            KIND_AUTORIZACION,
            bool(s.provider_authorization_reference),
            "Referencia de la autorizacion escrita (clausula, ticket o URL).",
            "LIKES999_PROVIDER_AUTHORIZATION_REFERENCE",
        )
    )

    configured = bool(
        s.provider_base_url
        and s.provider_api_key
        and s.provider_read_path
        and s.provider_dispatch_path
    )
    authorized = bool(getattr(provider, "authorized", False)) and bool(
        getattr(provider, "authorization_reference", "")
    )

    return IntegrationReadiness(
        provider=s.active_provider,
        configured=configured,
        authorized=authorized,
        dry_run=bool(s.dry_run),
        requirements=reqs,
    )


__all__ = [
    "KIND_TECNICO",
    "KIND_AUTORIZACION",
    "Requirement",
    "IntegrationReadiness",
    "assess_readiness",
]
