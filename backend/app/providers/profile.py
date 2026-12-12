"""Profile and region resolution.

The product promise is "the user types only a UID". That requires answering two
questions *before* anything else can happen:

1. Does this UID exist, and what is its nickname and like counter?
2. Which region/server does it live on?

Both answers come from a :class:`ProfileResolver`. A resolver is a small,
replaceable object: the shipped one is read-only and offline, and a future
read-only HTTP resolver can be added without touching the request pipeline.

Design rules enforced here
--------------------------
* **Never guess silently.** If the region cannot be determined, the result is
  :attr:`ResolutionStatus.AMBIGUA` (several candidates) or
  :attr:`ResolutionStatus.INDETERMINADA` (none) — never a default like ``BR``.
* **Never invent data.** A field that was not observed is ``None``, not a
  plausible-looking value.
* **A cluster is not a region.** Probing can at best reveal which *server
  cluster* answered. When that cluster holds several country codes, the exact
  code stays unresolved (see ``region_map.py``).
* **No side effects.** Resolvers only read. They never dispatch likes.
"""

from __future__ import annotations

import abc
import json
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable

from .region_map import group_is_ambiguous, regions_in_group

DEFAULT_METER_PATH = Path.home() / ".ff_meter.json"


class ResolutionStatus(str, Enum):
    """How conclusive a profile lookup was."""

    #: Profile found and the region is a single, confirmed code.
    RESUELTA = "resuelta"
    #: Profile found, but the cluster holds several region codes.
    AMBIGUA = "ambigua"
    #: No resolver could read the profile (offline, unsupported, error).
    INDETERMINADA = "indeterminada"
    #: The UID does not exist on any server we can query.
    NO_ENCONTRADO = "no_encontrado"
    #: The UID itself is malformed; nothing was queried.
    UID_INVALIDO = "uid_invalido"
    #: The resolver itself is misconfigured or unavailable.
    ERROR = "error"


#: Statuses that must never be presented as a working lookup.
FAILED_STATUSES = frozenset(
    {
        ResolutionStatus.INDETERMINADA,
        ResolutionStatus.NO_ENCONTRADO,
        ResolutionStatus.UID_INVALIDO,
        ResolutionStatus.ERROR,
    }
)


@dataclass
class ProfileResult:
    """Outcome of resolving a UID to a profile and a region.

    ``region`` is only populated when we are confident of a *single* code.
    When the status is ``AMBIGUA``, ``region`` is ``None`` and
    ``candidate_regions`` lists the codes that remain possible.
    """

    uid: str
    status: ResolutionStatus
    nickname: str | None = None
    region: str | None = None
    likes: int | None = None
    #: Where the data came from, e.g. ``offline-catalog:1.0.0``.
    source: str = ""
    #: Region codes still possible when the answer is ambiguous.
    candidate_regions: tuple[str, ...] = ()
    #: Free-text explanation for operators; never contains secrets.
    detail: str = ""
    #: True only when a counter value was actually observed.
    likes_verified: bool = False
    raw: dict = field(default_factory=dict)

    @property
    def is_conclusive(self) -> bool:
        return self.status is ResolutionStatus.RESUELTA

    @property
    def found(self) -> bool:
        return self.status in (ResolutionStatus.RESUELTA, ResolutionStatus.AMBIGUA)

    def to_dict(self) -> dict:
        return {
            "uid": self.uid,
            "status": self.status.value,
            "nickname": self.nickname,
            "region": self.region,
            "likes": self.likes,
            "source": self.source,
            "candidate_regions": list(self.candidate_regions),
            "detail": self.detail,
            "likes_verified": self.likes_verified,
        }


class ProfileResolver(abc.ABC):
    """Interface for read-only profile/region lookups."""

    key: str = "abstract"
    display_name: str = "Abstract resolver"
    version: str = "0"
    #: True when the resolver can determine a region without being told.
    supports_region_detection: bool = False
    #: True when the resolver performs network calls.
    is_remote: bool = False
    #: True when a "not found" answer from this resolver is trustworthy enough
    #: to record ``no_encontrado`` on a participant record. Defaults to False:
    #: an offline test catalog must never claim a real UID does not exist.
    is_authoritative: bool = False

    @abc.abstractmethod
    def resolve(self, uid: str) -> ProfileResult:
        """Look up ``uid`` and return a :class:`ProfileResult`.

        Implementations must not raise for expected conditions (missing UID,
        ambiguous region, unreachable service); they return the matching
        status instead. They may raise only for programming errors.
        """

    def describe(self) -> dict:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "version": self.version,
            "supports_region_detection": self.supports_region_detection,
            "is_remote": self.is_remote,
            "is_authoritative": self.is_authoritative,
        }


class OfflineCatalogResolver(ProfileResolver):
    """Deterministic, offline resolver for development and tests.

    It is backed by a small explicit catalog of test profiles. It performs no
    network calls and invents nothing: a UID that is not in the catalog is
    reported as ``NO_ENCONTRADO``.

    The catalog deliberately contains one *ambiguous* profile to exercise the
    real-world case where a server cluster covers several region codes.
    """

    key = "offline-catalog"
    display_name = "Catalogo offline (sin red, solo pruebas)"
    version = "1.0.0"
    supports_region_detection = True
    is_remote = False

    #: uid -> (nickname, likes, cluster). The cluster is what a probe could
    #: plausibly observe; the exact region code may still be ambiguous.
    DEFAULT_CATALOG: dict[str, tuple[str, int, str]] = {
        # A profile whose cluster maps to exactly one region code.
        "100000001": ("JugadorBR", 1234, "US"),
        # A profile on the India cluster (single code: IND).
        "200000002": ("IndiaPlayer", 555, "IND"),
        # A profile on the blueshark cluster: many codes, so ambiguous.
        "300000003": ("SEAPlayer", 777, "BLUESHARK"),
    }

    def __init__(
        self,
        catalog: dict[str, tuple[str, int, str]] | None = None,
        *,
        unavailable: bool = False,
    ) -> None:
        self._catalog = dict(catalog if catalog is not None else self.DEFAULT_CATALOG)
        self._unavailable = unavailable

    def resolve(self, uid: str) -> ProfileResult:
        if self._unavailable:
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                source=f"{self.key}:{self.version}",
                detail="El catalogo offline esta deshabilitado en esta configuracion.",
            )

        entry = self._catalog.get(uid)
        if entry is None:
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.NO_ENCONTRADO,
                source=f"{self.key}:{self.version}",
                detail="El UID no figura en el catalogo offline.",
            )

        nickname, likes, cluster = entry
        regions = regions_in_group(_group_from_name(cluster))
        ambiguous = group_is_ambiguous(_group_from_name(cluster))

        if ambiguous:
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.AMBIGUA,
                nickname=nickname,
                region=None,
                likes=likes,
                source=f"{self.key}:{self.version}",
                candidate_regions=regions,
                detail=(
                    f"El perfil esta en el cluster '{cluster.lower()}', que agrupa "
                    f"varias regiones ({', '.join(regions)}). No se puede fijar una "
                    "sola sin que la aporte el usuario."
                ),
                likes_verified=True,
                raw={"cluster": cluster},
            )

        return ProfileResult(
            uid=uid,
            status=ResolutionStatus.RESUELTA,
            nickname=nickname,
            region=regions[0] if regions else None,
            likes=likes,
            source=f"{self.key}:{self.version}",
            candidate_regions=regions,
            detail=f"Perfil encontrado en el cluster '{cluster.lower()}'.",
            likes_verified=True,
            raw={"cluster": cluster},
        )


def load_meter(path: str | Path | None = None) -> dict:
    """Carga el medidor existente; nunca crea cuentas ni imprime el token."""
    raw = str(path or os.environ.get("LIKES999_METER_FILE") or DEFAULT_METER_PATH).strip()
    try:
        data = json.loads(Path(raw).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def meter_likes(
    uid: str,
    region: str,
    *,
    meter_path: str | Path | None = None,
    client_factory: Callable[[], object] | None = None,
) -> int | None:
    """Lee likes con un token de medidor ya existente.

    No llama a ``oauth.register_guest`` ni crea invitados. Si falta el token,
    el login falla o el perfil no trae contador, devuelve ``None`` para que el
    llamador falle cerrado.
    """
    meter = load_meter(meter_path)
    token = str(meter.get("access_token") or "").strip()
    open_id = str(meter.get("open_id") or "").strip()
    if not token:
        return None

    from ..guests import garena, register

    client = client_factory() if client_factory is not None else garena.GarenaClient()
    server_url = str(meter.get("server_url") or "").strip()
    if server_url:
        client.base_url = server_url

    # Un JWT de sesión ya sirve para leer el perfil; open_id solo hace falta
    # para canjearlo en major_login.
    if not open_id:
        if not server_url:
            return None
        try:
            response = client.read_profile(str(uid), str(region), access_token=token)
        except Exception:
            return None
        return register.decode_likes(getattr(response, "raw", b""))

    try:
        session = client.major_login(
            open_id=open_id,
            login_token=token,
            access_token=token,
        )
        response = client.read_profile(str(uid), str(region), access_token=session.token)
    except Exception:
        return None
    return register.decode_likes(getattr(response, "raw", b""))


class MeterProfileResolver(ProfileResolver):
    """Resolver de solo lectura sobre ``~/.ff_meter.json``.

    Reutiliza el token del medidor; no registra invitados ni resuelve captchas.
    ``likes_for`` permite al pipeline medir la región solicitada, aunque el
    medidor se haya acuñado en otra.
    """

    key = "meter"
    display_name = "Medidor Garena (token existente)"
    version = "1.0.0"
    supports_region_detection = False
    is_remote = True
    is_authoritative = False

    def __init__(
        self,
        meter_path: str | Path | None = None,
        *,
        client_factory: Callable[[], object] | None = None,
    ) -> None:
        self._meter_path = meter_path
        self._client_factory = client_factory

    def likes_for(self, uid: str, region: str) -> int | None:
        return meter_likes(
            uid,
            region,
            meter_path=self._meter_path,
            client_factory=self._client_factory,
        )

    def resolve(self, uid: str) -> ProfileResult:
        meter = load_meter(self._meter_path)
        region = str(meter.get("region") or "").strip().upper()
        if not region:
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                source=f"{self.key}:{self.version}",
                detail="El medidor no declara region.",
            )
        likes = self.likes_for(uid, region)
        if likes is None:
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                source=f"{self.key}:{self.version}",
                detail="El medidor no pudo leer el perfil.",
            )
        return ProfileResult(
            uid=uid,
            status=ResolutionStatus.RESUELTA,
            region=region,
            likes=likes,
            source=f"{self.key}:{self.version}",
            detail="Contador leido con el medidor Garena.",
            likes_verified=True,
        )


def _group_from_name(name: str):
    from .region_map import RegionGroup

    try:
        return RegionGroup(name.lower())
    except ValueError:
        return RegionGroup.DESCONOCIDO
