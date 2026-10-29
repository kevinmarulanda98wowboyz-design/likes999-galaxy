"""Template adapter for a future, *legitimate* provider.

This module is a working skeleton, not a promise. It exists so that when a
verifiable, authorized provider finally appears, integration is a matter of
filling in three things — and *only* those three things — instead of
redesigning the pipeline:

1. ``_read_counter_http``: how to read the like counter over HTTP.
2. ``_dispatch_http``: how to request an increase over HTTP.
3. the class attributes ``base_url``, ``authorized`` and
   ``authorization_reference``.

Everything else (validation, limits, dedup, before/after verification, audit,
redaction, role checks) already lives in the pipeline and must **not** be
duplicated here.

Hard rules this skeleton encodes
--------------------------------
* **No invented endpoints.** The paths below are empty on purpose. There is no
  default URL, no guessed route, no hard-coded host. Until a real provider is
  documented, the adapter cannot make a single request.
* **No player passwords.** ``requires_player_password`` is ``False`` and the
  registry rejects any adapter that flips it to ``True``. This adapter sends
  only a UID and a region.
* **Fail closed.** ``authorized`` is ``False``, so even if the paths were
  filled in, ``dispatch_allowed`` would refuse a real dispatch. Flipping it
  requires also naming the authorization in ``authorization_reference``.
* **No secrets in the repo.** The API key is injected from the environment by
  the caller; this class never reads a file or a constant for it.
* **Dry-run is honoured unconditionally.** In dry-run the adapter performs no
  network call at all and returns ``SIMULADO``.
"""

from __future__ import annotations

import json
import time
from typing import Any

from ..domain import ProviderOutcome
from .base import CounterReading, DispatchResult, LikeProvider, ProviderError


#: Transport failures and the code the gateway maps them to. Every one of
#: these is classified as ``ErrorClass.INCIERTO`` by
#: :mod:`app.providers.gateway`: the request may or may not have reached the
#: provider, so the outcome is unknown and must never be retried
#: automatically, reported as success, or reported as a confirmed rejection.
_TRANSPORT_ERROR_CODES: dict[str, str] = {
    "TimeoutException": "timeout",
    "ConnectTimeout": "timeout",
    "ReadTimeout": "timeout",
    "WriteTimeout": "timeout",
    "PoolTimeout": "timeout",
    "ConnectError": "conexion_interrumpida",
    "ReadError": "conexion_interrumpida",
    "WriteError": "conexion_interrumpida",
    "RemoteProtocolError": "conexion_interrumpida",
    "TransportError": "conexion_interrumpida",
}


def classify_transport_error(exc: BaseException) -> str:
    """Map a transport exception to the provider error code for it.

    Matching is by class *name* walked up the MRO, so the adapter keeps working
    whether or not ``httpx`` is importable and does not pin a version. Anything
    unrecognised becomes ``conexion_interrumpida`` — also uncertain — because an
    unknown transport failure is never safe to treat as a clean no-op.
    """
    for cls in type(exc).__mro__:
        code = _TRANSPORT_ERROR_CODES.get(cls.__name__)
        if code is not None:
            return code
    return "conexion_interrumpida"


def classify_error_body(payload: dict) -> tuple[str, str] | None:
    """Detect a provider *error* body served with a 2xx status.

    A 2xx only means the transport succeeded. Providers in this ecosystem
    (Free Fire like/quota services among them) answer some failures with ``200``
    and a body like ``{"success": false, "error": "AUTH_001"}`` or
    ``{"ok": false, "error": "Key requerida"}``. Treating such a body as an
    accepted dispatch would record a confirmed-looking outcome for an operation
    the provider actually refused — exactly the failure mode this project
    forbids. This turns it into an explicit rejection instead.

    Returns ``(error_code, message)`` when the body is an error envelope, or
    ``None`` when it looks like a genuine success payload.

    Kept as a module function (not a method) so it can be unit-tested directly
    and reused by any adapter that speaks this family of contracts.
    """
    # Explicit success flags win: some payloads carry both a flag and an
    # informational "error": "" field. A true flag is not an error envelope.
    if payload.get("success") is True or payload.get("ok") is True:
        return None
    if payload.get("status") == "success":
        return None

    flagged_false = payload.get("success") is False or payload.get("ok") is False
    has_error_field = "error" in payload
    if not flagged_false and not has_error_field:
        return None

    raw_code = str(
        payload.get("code") or payload.get("error") or payload.get("error_code") or ""
    ).upper()
    if "AUTH" in raw_code or "401" in raw_code or "403" in raw_code or "KEY" in raw_code:
        code = "no_autorizado"
    elif "429" in raw_code or "LIMIT" in raw_code or "RATE" in raw_code or "QUOTA" in raw_code:
        code = "cuota_excedida"
    elif "NOT_FOUND" in raw_code or "404" in raw_code or "INVALID" in raw_code:
        code = "uid_invalido"
    else:
        code = "proveedor_error"

    message = str(
        payload.get("message")
        or payload.get("error")
        or "El proveedor respondio con un error en el cuerpo."
    )
    return code, message[:300]


class TemplateLikeProvider(LikeProvider):
    """A real-shape adapter that stays inert until explicitly configured.

    It is intentionally *not* registered in the default registry: a template
    with empty endpoints has nothing useful to offer and must never appear as
    an available provider. Tests register an instance explicitly.
    """

    key = "template"
    display_name = "Plantilla de proveedor (sin endpoints, deshabilitada)"
    version = "0.1.0"

    #: It can read and dispatch *in shape*; the gate decides whether it may.
    supports_reading = True
    supports_dispatch = True
    regions: tuple[str, ...] = ()

    #: This adapter would perform a real side effect if it were enabled.
    performs_real_side_effects = True

    #: Inert by default. See the module docstring.
    authorized = False
    authorization_reference = ""

    #: The project forbids player passwords; keep this False forever.
    requires_player_password = False

    #: Empty on purpose — never invent an endpoint. See the module docstring.
    read_path = ""
    dispatch_path = ""

    def __init__(
        self,
        *,
        base_url: str = "",
        api_key: str = "",
        read_path: str = "",
        dispatch_path: str = "",
        regions: tuple[str, ...] = (),
        authorized: bool = False,
        authorization_reference: str = "",
        client: Any = None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        #: Never logged, never returned; the pipeline redacts anyway.
        self._api_key = api_key or ""
        self.read_path = read_path or self.read_path
        self.dispatch_path = dispatch_path or self.dispatch_path
        self.regions = regions or self.regions
        self.authorized = authorized
        self.authorization_reference = authorization_reference
        self._client = client
        self._timeout = timeout

    @property
    def configured(self) -> bool:
        """True only when a base URL, a key and both paths are present."""
        return bool(
            self.base_url
            and self._api_key
            and self.read_path
            and self.dispatch_path
        )

    # ------------------------------------------------------------------ #
    # Reading
    # ------------------------------------------------------------------ #
    def read_counter(self, uid: str, region: str) -> CounterReading:
        if not self.configured:
            raise ProviderError(
                "proveedor_no_configurado",
                "La plantilla de proveedor no tiene URL, clave ni rutas "
                "definidas; no hay ningun endpoint documentado que consultar.",
            )
        try:
            payload = self._read_counter_http(uid, region)
        except ProviderError:
            raise
        except Exception as exc:  # transport failure on a read: nothing was changed
            raise ProviderError(
                classify_transport_error(exc),
                "El transporte fallo durante la lectura del contador; no se "
                "modifico nada y no se pudo obtener el valor.",
            ) from exc
        likes = payload.get("likes")
        if not isinstance(likes, int):
            raise ProviderError(
                "contador_ilegible",
                "El proveedor no devolvio un contador entero utilizable.",
            )
        return CounterReading(
            uid=uid,
            region=region,
            likes=likes,
            source=f"{self.key}:{self.version}",
            raw={"provider": self.key, "likes": likes},
        )

    def _read_counter_http(self, uid: str, region: str) -> dict:
        """Perform the read request. Replace with the real contract.

        Kept as a separate method so the HTTP shape is testable against a local
        mock without any real network access.
        """
        response = self._get(self.read_path, params={"uid": uid, "region": region})
        return self._parse_json(response)

    # ------------------------------------------------------------------ #
    # Dispatch
    # ------------------------------------------------------------------ #
    def request_likes(
        self,
        uid: str,
        region: str,
        amount: int,
        *,
        dry_run: bool,
        operation_id: str = "",
    ) -> DispatchResult:
        # Dry-run never touches the network, whatever the configuration.
        if dry_run:
            return DispatchResult(
                outcome=ProviderOutcome.SIMULADO,
                latency_ms=0,
                raw_response={
                    "provider": self.key,
                    "dry_run": True,
                    "uid": uid,
                    "region": region,
                    "requested_amount": amount,
                },
                requested_amount=amount,
            )

        if not self.configured:
            raise ProviderError(
                "proveedor_no_configurado",
                "La plantilla de proveedor no esta configurada; no se puede "
                "enviar nada.",
            )

        start = time.perf_counter()
        try:
            response = self._dispatch_http(uid, region, amount)
        except ProviderError:
            raise
        except Exception as exc:  # transport failure: outcome is unknown
            latency = int((time.perf_counter() - start) * 1000)
            code = classify_transport_error(exc)
            return DispatchResult(
                outcome=ProviderOutcome.ERROR,
                http_status=None,
                latency_ms=latency,
                error_code=code,
                error_message=(
                    "El transporte fallo durante el envio; el resultado es "
                    "incierto (la operacion pudo o no haber llegado al "
                    "proveedor). No se reintenta automaticamente."
                ),
                raw_response={"provider": self.key, "transport_error": code},
                requested_amount=amount,
            )
        latency = int((time.perf_counter() - start) * 1000)
        status = getattr(response, "status_code", 0)
        payload = self._parse_json(response, tolerate_errors=True)

        if status in (401, 403):
            return DispatchResult(
                outcome=ProviderOutcome.ERROR,
                http_status=status,
                latency_ms=latency,
                error_code="no_autorizado",
                error_message="El proveedor rechazo la credencial.",
                raw_response={"provider": self.key},
                requested_amount=amount,
            )
        if status == 429:
            return DispatchResult(
                outcome=ProviderOutcome.RECHAZADO,
                http_status=status,
                latency_ms=latency,
                error_code="cuota_excedida",
                error_message="El proveedor aplico un limite de uso.",
                raw_response={"provider": self.key},
                requested_amount=amount,
            )
        if status >= 400:
            return DispatchResult(
                outcome=ProviderOutcome.ERROR,
                http_status=status,
                latency_ms=latency,
                error_code="proveedor_error",
                error_message=f"El proveedor respondio HTTP {status}.",
                raw_response={"provider": self.key},
                requested_amount=amount,
            )

        # A 2xx only means the transport succeeded. Some providers in this
        # ecosystem answer a *failure* with 200 and an error body
        # (``{"success": false, "error": "AUTH_001"}``). Parsing that as an
        # accepted dispatch would record a confirmed-looking outcome for an
        # operation the provider refused, so an error envelope is surfaced as an
        # explicit rejection here, before anything is treated as accepted.
        envelope = classify_error_body(payload)
        if envelope is not None:
            code, message = envelope
            return DispatchResult(
                outcome=ProviderOutcome.RECHAZADO,
                http_status=status,
                latency_ms=latency,
                error_code=code,
                error_message=message,
                raw_response={"provider": self.key, "error_body": True},
                requested_amount=amount,
            )

        # A genuine 2xx means the provider *accepted* the operation. It is not
        # proof that likes were added; the pipeline's before/after step decides
        # that. We surface the provider's own request id and its *claim*
        # separately, so the claim can never be mistaken for a measurement.
        request_id = str(
            payload.get("request_id")
            or payload.get("id")
            or payload.get("requestId")
            or ""
        )
        reported = payload.get("likes_enviados")
        if reported is None:
            reported = payload.get("likes_sent")
        if not isinstance(reported, int):
            reported = None
        return DispatchResult(
            outcome=ProviderOutcome.ACEPTADO,
            http_status=status,
            latency_ms=latency,
            raw_response={"provider": self.key, "accepted": True, **payload},
            requested_amount=amount,
            provider_request_id=request_id,
            reported_likes=reported,
        )

    def _dispatch_http(self, uid: str, region: str, amount: int):
        """Perform the dispatch request. Replace with the real contract."""
        return self._post(
            self.dispatch_path, json_body={"uid": uid, "region": region, "amount": amount}
        )

    # ------------------------------------------------------------------ #
    # Transport helpers (injectable for tests)
    # ------------------------------------------------------------------ #
    def _get(self, path: str, *, params: dict):
        url = f"{self.base_url}{path}"
        if self._client is not None:
            return self._client.get(
                url, headers=self._headers(), params=params, timeout=self._timeout
            )
        import httpx  # lazy import: no hard dependency for the simulated path

        with httpx.Client(timeout=self._timeout) as client:
            return client.get(url, headers=self._headers(), params=params)

    def _post(self, path: str, *, json_body: dict):
        url = f"{self.base_url}{path}"
        if self._client is not None:
            return self._client.post(
                url, headers=self._headers(), json=json_body, timeout=self._timeout
            )
        import httpx

        with httpx.Client(timeout=self._timeout) as client:
            return client.post(url, headers=self._headers(), json=json_body)

    def _headers(self) -> dict:
        return {
            "x-api-key": self._api_key,
            "User-Agent": "LIKES999/0.4 (+https://example.invalid/likes999)",
        }

    @staticmethod
    def _parse_json(response, *, tolerate_errors: bool = False) -> dict:
        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError):
            if tolerate_errors:
                return {}
            raise ProviderError(
                "respuesta_no_interpretable",
                "El proveedor no devolvio JSON utilizable.",
            )
        return payload if isinstance(payload, dict) else {}
