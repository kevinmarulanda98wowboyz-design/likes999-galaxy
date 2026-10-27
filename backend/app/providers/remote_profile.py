"""Read-only HTTP profile resolvers.

This is the "future" path: a resolver that queries a documented, read-only
profile service over HTTP. It ships **disabled**, because none of the services
we audited can be used responsibly today:

* The repositories that return profile data either expose unlicensed Garena
  internals (protobuf/AES against ``client*.freefiremobile.com``) or resell
  access through a paid key sold over Telegram.
* The paid, third-party APIs we read *require* the region as an input
  parameter — so they cannot detect a region, which is the whole point of
  Phase 2.

Rather than pretend otherwise, the remote resolver is a real, tested component
that refuses to run until it is explicitly configured with a base URL and an
API key. When it runs, it:

* only issues ``GET`` requests to a *read* endpoint;
* never sends credentials, tokens or passwords of any player;
* never calls any endpoint that changes state;
* returns ``INDETERMINADA`` on any doubt, rather than guessing.

The HTTP client is injected so tests can exercise the parsing and error paths
against a local mock server without any network access.
"""

from __future__ import annotations

import json

from .profile import ProfileResolver, ProfileResult, ResolutionStatus
from .region_map import RegionGroup, group_is_ambiguous, regions_in_group


class RemoteProfileResolver(ProfileResolver):
    """Queries a configured read-only profile endpoint.

    The response is expected to contain, at minimum, a nickname and a cluster
    hint. Because no public service documents a stable, region-revealing
    contract, the parser is intentionally strict: anything it cannot map to a
    *documented* cluster yields ``INDETERMINADA``.
    """

    key = "remote-http"
    display_name = "Resolver HTTP remoto (solo lectura, desactivado por defecto)"
    version = "1.0.0"
    supports_region_detection = True
    is_remote = True

    #: Maps the cluster label a service returns to our documented clusters.
    _CLUSTER_ALIASES: dict[str, RegionGroup] = {
        "blueshark": RegionGroup.BLUESHARK,
        "sg": RegionGroup.BLUESHARK,
        "ind": RegionGroup.IND,
        "india": RegionGroup.IND,
        "us": RegionGroup.US,
        "br": RegionGroup.US,
        "latam": RegionGroup.US,
    }

    def __init__(
        self,
        base_url: str = "",
        api_key: str = "",
        *,
        client=None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self._api_key = api_key or ""
        self._client = client
        self._timeout = timeout

    @property
    def configured(self) -> bool:
        """True only when both a base URL and a key are present."""
        return bool(self.base_url and self._api_key)

    def resolve(self, uid: str) -> ProfileResult:
        if not self.configured:
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                source=f"{self.key}:{self.version}",
                detail=(
                    "El resolver remoto no esta configurado. No existe hoy un "
                    "servicio de perfil verificado y autorizado; ver "
                    "docs/PROVIDERS.md."
                ),
            )

        url = f"{self.base_url}/info"
        headers = {
            "x-api-key": self._api_key,
            # Some third-party services reject library/bot User-Agents, so we
            # identify ourselves explicitly rather than impersonating a client.
            "User-Agent": "LIKES999/0.3 (+https://example.invalid/likes999)",
        }
        params = {"uid": uid}

        try:
            response = self._get(url, headers=headers, params=params)
        except Exception as exc:  # noqa: BLE001 - any transport failure is "unknown"
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                source=f"{self.key}:{self.version}",
                detail=f"Fallo de red al consultar el perfil: {type(exc).__name__}.",
            )

        status = getattr(response, "status_code", 0)
        if status == 404:
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.NO_ENCONTRADO,
                source=f"{self.key}:{self.version}",
                detail="El servicio no encontro el UID.",
            )
        if status != 200:
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                source=f"{self.key}:{self.version}",
                detail=f"El servicio respondio HTTP {status}.",
            )

        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError):
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                source=f"{self.key}:{self.version}",
                detail="Respuesta no interpretable como JSON.",
            )

        return self._parse(uid, payload)

    def _get(self, url: str, *, headers: dict, params: dict):
        if self._client is not None:
            return self._client.get(
                url, headers=headers, params=params, timeout=self._timeout
            )
        import httpx  # imported lazily so the module has no hard dependency

        with httpx.Client(timeout=self._timeout) as client:
            return client.get(url, headers=headers, params=params)

    def _parse(self, uid: str, payload: object) -> ProfileResult:
        if not isinstance(payload, dict):
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                source=f"{self.key}:{self.version}",
                detail="La respuesta no tiene la forma esperada.",
            )

        basic = payload.get("basicInfo")
        basic = basic if isinstance(basic, dict) else payload

        nickname = basic.get("nickname") or basic.get("PlayerNickname")
        likes = basic.get("liked")
        if likes is None:
            likes = basic.get("Likes")

        # A region code returned *by the service* is trusted only if it is one
        # of the codes documented for a known cluster.
        region_hint = str(basic.get("region") or "").strip().upper()

        cluster = self._CLUSTER_ALIASES.get(region_hint.lower())
        if cluster is None and region_hint:
            # Try interpreting the value as a region code directly.
            from .region_map import REGION_TO_GROUP

            cluster = REGION_TO_GROUP.get(region_hint)

        if cluster is None:
            # An unrecognised hint is *not* ambiguity: ambiguity means "several
            # documented candidates". With no candidates at all, the honest
            # answer is that we could not determine anything.
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.INDETERMINADA,
                nickname=str(nickname) if nickname else None,
                region=None,
                likes=int(likes) if isinstance(likes, int) else None,
                source=f"{self.key}:{self.version}",
                candidate_regions=(),
                detail=(
                    "El servicio no devolvio un cluster reconocido; no se puede "
                    "fijar la region."
                ),
                likes_verified=isinstance(likes, int),
            )

        regions = regions_in_group(cluster)
        if group_is_ambiguous(cluster):
            return ProfileResult(
                uid=uid,
                status=ResolutionStatus.AMBIGUA,
                nickname=str(nickname) if nickname else None,
                region=None,
                likes=int(likes) if isinstance(likes, int) else None,
                source=f"{self.key}:{self.version}",
                candidate_regions=regions,
                detail=(
                    f"El cluster '{cluster.value}' agrupa varias regiones "
                    f"({', '.join(regions)}); hace falta que el usuario elija una."
                ),
                likes_verified=isinstance(likes, int),
                raw={"cluster": cluster.value},
            )

        return ProfileResult(
            uid=uid,
            status=ResolutionStatus.RESUELTA,
            nickname=str(nickname) if nickname else None,
            region=regions[0] if regions else None,
            likes=int(likes) if isinstance(likes, int) else None,
            source=f"{self.key}:{self.version}",
            candidate_regions=regions,
            detail=f"Cluster '{cluster.value}' resuelto a una unica region.",
            likes_verified=isinstance(likes, int),
            raw={"cluster": cluster.value},
        )
