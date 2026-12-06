"""T-44 — API externa de likes como **primera capa** (nunca confirma).

Una API externa puede aceptar un pedido y devolver un identificador, pero eso
no es evidencia de entrega: el contador independiente sigue siendo el único que
confirma. Este cliente:

* solo habla **https** (una URL ``http`` deja el gate cerrado);
* exige clave y cuota local por día y por UID (reutiliza el contador atómico de
  ``app.shared_state``: sin tablas nuevas);
* devuelve ``cerrado`` / ``aceptado`` / ``rechazado`` / ``incierto``, y
  ``confirmed`` es **siempre** ``False``;
* no toca el pool de invitados: un 401 de la API externa no quema nada.

Ninguna API externa está autorizada por Garena: como mucho, tolerada. Ver
``docs/PROVEEDORES-EXTERNOS.md``.
"""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass

DEFAULT_TIMEOUT = 10.0
URL_ENV = "GRIID_EXTERNAL_LIKES_URL"
KEY_ENV = "GRIID_EXTERNAL_LIKES_KEY"
DAILY_ENV = "GRIID_EXTERNAL_LIKES_DAILY_QUOTA"
UID_ENV = "GRIID_EXTERNAL_LIKES_UID_QUOTA"


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return default


@dataclass(frozen=True)
class ExternalResult:
    status: str
    motivo: str = ""
    provider_id: str = ""
    http_status: int | None = None

    @property
    def confirmed(self) -> bool:
        """Una API externa **nunca** confirma una entrega."""
        return False

    @property
    def has_evidence(self) -> bool:
        return bool(self.provider_id)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "motivo": self.motivo,
            "provider_id": self.provider_id,
            "http_status": self.http_status,
            "confirmed": False,
        }


def _default_quota(bucket: str, limit: int, *, now: int | None = None) -> tuple[bool, int]:
    from .. import shared_state

    return shared_state.check_and_increment(bucket, limit, window_seconds=86400, now=now)


class ExternalLikesProvider:
    """Cliente de una API externa. Sin clave/URL el gate está cerrado."""

    name = "external-api"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        daily_quota: int | None = None,
        uid_quota: int | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        transport=None,
        quota=None,
    ) -> None:
        self._base_url = (
            base_url if base_url is not None else os.environ.get(URL_ENV, "")
        ).strip()
        self._api_key = (
            api_key if api_key is not None else os.environ.get(KEY_ENV, "")
        ).strip()
        self._daily_quota = (
            daily_quota if daily_quota is not None else _env_int(DAILY_ENV, 0)
        )
        self._uid_quota = uid_quota if uid_quota is not None else _env_int(UID_ENV, 0)
        self._timeout = float(timeout)
        self._transport = transport
        self._quota = quota or _default_quota

    # -- gate ---------------------------------------------------------- #
    def closed_reason(self) -> str:
        if not self._api_key:
            return "sin_clave"
        if not self._base_url:
            return "sin_url"
        if not self._base_url.lower().startswith("https://"):
            return "url_no_https"
        if self._daily_quota <= 0:
            return "sin_cuota_diaria"
        return ""

    def configured(self) -> bool:
        return not self.closed_reason()

    def quota_status(self, now: dt.datetime | None = None) -> dict:
        """T-49: cuota restante del dia, para pintarla en la UI.

        Es una **lectura**: no consume cuota. Si no se puede leer, ``restante``
        es ``None`` (desconocida), nunca 0 ni el limite completo.
        """
        day = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%d")
        status = {
            "limite": int(self._daily_quota),
            "usado": None,
            "restante": None,
        }
        if self._daily_quota <= 0:
            status["usado"] = 0
            status["restante"] = 0
            return status
        from .. import shared_state

        try:
            used = shared_state.peek(
                f"ext:{self.name}:{day}",
                window_seconds=86400,
                now=int((now or dt.datetime.now(dt.timezone.utc)).timestamp()),
            )
        except Exception:
            return status
        status["usado"] = used
        status["restante"] = max(0, int(self._daily_quota) - used)
        return status

    # -- operacion ----------------------------------------------------- #
    def dispatch(
        self,
        *,
        order_id: str,
        uid: str,
        region: str,
        amount: int,
        now: dt.datetime | None = None,
    ) -> ExternalResult:
        reason = self.closed_reason()
        if reason:
            return ExternalResult("cerrado", motivo=reason)

        moment = now or dt.datetime.now(dt.timezone.utc)
        stamp = int(moment.timestamp())
        day = moment.strftime("%Y%m%d")
        allowed, _ = self._quota(f"ext:{self.name}:{day}", self._daily_quota, now=stamp)
        if not allowed:
            return ExternalResult("cerrado", motivo="cuota_dia")
        if self._uid_quota > 0:
            allowed, _ = self._quota(
                f"ext:{self.name}:uid:{uid}:{day}", self._uid_quota, now=stamp
            )
            if not allowed:
                return ExternalResult("cerrado", motivo="cuota_uid")

        import httpx

        url = self._base_url.rstrip("/") + "/likes"
        payload = {
            "order_id": str(order_id),
            "uid": str(uid),
            "region": str(region),
            "amount": int(amount),
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(url, json=payload, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError):
            return ExternalResult("incierto", motivo="transporte")
        if response.status_code in (401, 403):
            return ExternalResult(
                "rechazado", motivo="credenciales_api", http_status=response.status_code
            )
        if response.status_code == 429:
            return ExternalResult(
                "rechazado", motivo="limite_proveedor", http_status=429
            )
        if response.status_code >= 500:
            return ExternalResult("incierto", motivo="servidor", http_status=response.status_code)
        if response.status_code >= 400:
            return ExternalResult(
                "rechazado", motivo="rechazo_proveedor", http_status=response.status_code
            )
        data = {}
        try:
            parsed = response.json()
            data = parsed if isinstance(parsed, dict) else {}
        except ValueError:
            data = {}
        provider_id = str(
            data.get("transaction_id") or data.get("id") or data.get("order_id") or ""
        )
        return ExternalResult("aceptado", motivo="", provider_id=provider_id, http_status=200)


__all__ = ["ExternalLikesProvider", "ExternalResult"]
