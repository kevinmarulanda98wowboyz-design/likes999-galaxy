"""T-09 — lectura del contador por una via distinta al despacho.

Reglas:

* Se lee con el endpoint ``profile`` (perfil publico), **nunca** con la
  respuesta del ``like`` ni con una cache.
* Si ``profile`` comparte host **y** ruta con ``like``, no es una via
  independiente: es un autorreporte del mismo servicio y se rechaza.
* El campo del contador debe estar declarado en ``response_fields``. Un valor
  que no sea entero >= 0 no es una lectura: se rechaza en vez de valer 0.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .garena import GarenaClient, load_endpoints


class CounterUnavailable(RuntimeError):
    """No hay una lectura valida (endpoint pendiente, campo ausente, valor raro)."""


class NotIndependentRoute(RuntimeError):
    """La lectura y el despacho comparten servicio: no puede confirmar."""


@dataclass(frozen=True)
class CounterReading:
    uid: str
    region: str
    likes: int
    at: str
    route: str = "profile"

    def to_dict(self) -> dict:
        return {
            "uid": self.uid,
            "region": self.region,
            "likes": self.likes,
            "at": self.at,
            "route": self.route,
        }


class IndependentCounter:
    def __init__(self, *, client=None, endpoints_path=None) -> None:
        self._endpoints_path = endpoints_path
        self._client = client or GarenaClient(endpoints_path=endpoints_path)

    def _assert_independent(self) -> None:
        endpoints = load_endpoints(self._endpoints_path)
        like = endpoints["like"]
        profile = endpoints["profile"]
        if profile.missing():
            raise CounterUnavailable("profile_pendiente:" + ",".join(profile.missing()))
        if (
            like.host
            and like.host == profile.host
            and like.path == profile.path
        ):
            raise NotIndependentRoute(
                "profile y like comparten host y ruta: es el mismo servicio"
            )

    def read(self, uid: str, region: str, *, now: dt.datetime | None = None) -> CounterReading:
        self._assert_independent()
        endpoints = load_endpoints(self._endpoints_path)
        profile = endpoints["profile"]
        if "likes" not in tuple(profile.response_fields):
            raise CounterUnavailable("campo_likes_no_declarado")
        response = self._client.read_profile(str(uid), str(region))
        value = response.field("likes")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise CounterUnavailable(f"lectura_invalida:{value!r}")
        moment = now or dt.datetime.now(dt.timezone.utc)
        return CounterReading(
            uid=str(uid),
            region=str(region),
            likes=int(value),
            at=moment.astimezone(dt.timezone.utc).isoformat(),
        )


__all__ = [
    "CounterReading",
    "CounterUnavailable",
    "IndependentCounter",
    "NotIndependentRoute",
]
