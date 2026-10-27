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
        payload = self._read_counter_http(uid, region)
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
        self, uid: str, region: str, amount: int, *, dry_run: bool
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
        response = self._dispatch_http(uid, region, amount)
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

        # A 2xx means the provider *accepted* the operation. It is not proof
        # that likes were added; the pipeline's before/after step decides that.
        return DispatchResult(
            outcome=ProviderOutcome.ACEPTADO,
            http_status=status,
            latency_ms=latency,
            raw_response={"provider": self.key, "accepted": True, **payload},
            requested_amount=amount,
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
