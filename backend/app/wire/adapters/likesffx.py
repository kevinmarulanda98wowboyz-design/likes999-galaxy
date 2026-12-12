"""Adaptador likesffx: refresh Supabase, Turnstile y operationId idempotente."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Callable

from ..contracts import load_surface_contracts
from ..idempotency import IdempotencyStore
from ..router import AdapterResult
from ..vault import WireVault

SITEKEY = "0x4AAAAAAGbjJYgLKi_4VJ-W"
# Host publico de autenticacion (no es una credencial). El endpoint de envio
# sigue saliendo del contrato; este valor solo evita exigir el host como si
# fuera un secreto.
SUPABASE_URL_DEFAULT = "https://fuaxlyohbkicivbdillj.supabase.co"


def _repo_root() -> Path:
    module = Path(__file__).resolve()
    for parent in module.parents:
        if (parent / "contracts" / "mirror.surfaces.yaml").exists():
            return parent
    return module.parents[4]


def _contract_send_url(name: str = "likesffx") -> str:
    path = _repo_root() / "contracts" / "mirror.surfaces.yaml"
    try:
        for surface in load_surface_contracts(path):
            if surface.name == name:
                return surface.url
    except Exception:
        return ""
    return ""


SEND_URL = _contract_send_url()
Transport = Callable[[str, str, dict[str, str], dict | None], tuple[int, str]]


def _curl_transport(method: str, url: str, headers: dict[str, str], body: dict | None) -> tuple[int, str]:
    try:
        from curl_cffi import requests as curl_requests
    except ImportError:
        return 0, "curl_cffi_missing"
    session = curl_requests.Session(impersonate="chrome")
    response = session.request(method, url, headers=headers, json=body, timeout=45)
    return int(response.status_code), response.text


def _json(body: str) -> dict:
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _int(value: object) -> int | None:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _classify(status: int, body: str) -> str:
    lowered = (body or "").lower()
    if status == 0:
        return "transport_error"
    if status == 403:
        return "cloudflare_403" if ("cloudflare" in lowered or "challenge" in lowered) else "auth_403"
    if status == 401:
        return "auth_401"
    if status == 429:
        return "rate_limited_429"
    if status >= 500:
        return "server_5xx"
    return f"http_{status}"


class LikesFFXAdapter:
    name = "likesffx"
    cost = 1
    regions: tuple[str, ...] = ("BR", "US", "NA", "SAC")
    limite_dia = 1
    tier = "B"
    authorized = True
    performs_real_side_effects = True
    authorization_reference = ""
    #: El token Turnstile puede venir del navegador del usuario en cada envío.
    #: Cuando se aporta así no se guarda en el vault ni se reutiliza.
    accepts_turnstile = True

    def __init__(
        self,
        *,
        supabase_url: str = SUPABASE_URL_DEFAULT,
        anon_key: str = "",
        refresh_token: str = "",
        transport: Transport | None = None,
        vault: WireVault | None = None,
        sitekey: str = SITEKEY,
        idempotency: IdempotencyStore | None = None,
        measure: Callable[[str, str], int | None] | None = None,
        send_url: str | None = None,
        account: str = "",
        refresh_sink: Callable[[str], None] | None = None,
        vault_key: str = "likesffx",
    ) -> None:
        self.supabase_url = supabase_url.rstrip("/")
        self.anon_key = str(anon_key or "").strip()
        self.refresh_token = str(refresh_token or "").strip()
        #: Identidad de la cuenta para el cupo por cuenta. Vacío conserva el
        #: cupo histórico por superficie.
        self.account = str(account or "").strip()
        #: Destino de la rotación. Las credenciales de usuario viven en su
        #: propia tabla cifrada, no en el vault compartido del operador.
        self.refresh_sink = refresh_sink
        self.vault_key = str(vault_key or "likesffx")
        if not self.refresh_token and vault is not None:
            self.refresh_token = vault.get_refresh_token(self.vault_key)
        self.transport = transport or _curl_transport
        self.vault = vault
        self.sitekey = sitekey
        self.idempotency = idempotency
        self.measure = measure
        self.send_url = str(send_url or SEND_URL).strip()

    def health(self) -> bool:
        return bool(self.anon_key and self.refresh_token and self.supabase_url and self.send_url)

    def _cached(self, operation_id: str) -> AdapterResult | None:
        if self.idempotency is None:
            return None
        cached = self.idempotency.get(operation_id)
        if cached is None:
            return None
        return AdapterResult(
            reported=cached.get("reported"),
            measured=cached.get("measured"),
            evidence_ref=str(cached.get("evidence_ref", "")),
            status=str(cached.get("status", "ok")),
            error_code=str(cached.get("error_code", "")),
            retryable=bool(cached.get("retryable", False)),
            http_status=cached.get("http_status"),
        )

    def _remember(self, operation_id: str, result: AdapterResult) -> None:
        if self.idempotency is not None and not result.retryable:
            self.idempotency.put(operation_id, result.to_dict())

    def _error(self, stage: str, status: int, body: str) -> AdapterResult:
        code = _classify(status, body)
        retryable = status in (401, 403, 408, 425, 429) or status >= 500 or status == 0
        return AdapterResult(
            status="retryable" if retryable else "rejected",
            retryable=retryable,
            error_code=f"{stage}:{code}",
            http_status=status,
        )

    def _measure(self, uid: str, region: str) -> int | None:
        if self.measure is None:
            return None
        try:
            value = self.measure(uid, region)
        except Exception:
            return None
        return value if isinstance(value, int) else None

    def send(
        self,
        uid: str,
        region: str,
        *,
        operation_id: str = "",
        turnstile: str = "",
    ) -> AdapterResult:
        op_id = str(operation_id or "").strip() or f"likesffx-{uuid.uuid4().hex}"
        cached = self._cached(op_id)
        if cached is not None:
            return cached
        if not self.anon_key:
            return AdapterResult(status="rejected", error_code="sin_anon_key")
        if not self.refresh_token:
            return AdapterResult(status="rejected", error_code="sin_refresh_token")
        if not self.supabase_url:
            return AdapterResult(status="rejected", error_code="sin_supabase_url")
        if not self.send_url:
            return AdapterResult(status="rejected", error_code="sin_endpoint_contrato")
        client_token = str(turnstile or "").strip()
        if not client_token and (
            self.vault is None or self.vault.queue_size(self.sitekey) <= 0
        ):
            return AdapterResult(status="retryable", retryable=True, error_code="sin_turnstile")

        status, body = self.transport(
            "POST",
            f"{self.supabase_url}/auth/v1/token?grant_type=refresh_token",
            {"apikey": self.anon_key, "Content-Type": "application/json"},
            {"refresh_token": self.refresh_token},
        )
        if not 200 <= status < 300:
            return self._error("supabase", status, body)
        tokens = _json(body)
        access_token = str(tokens.get("access_token") or "").strip()
        if not access_token:
            return AdapterResult(status="rejected", error_code="sin_access_token", http_status=status)
        new_refresh = str(tokens.get("refresh_token") or "").strip()
        if new_refresh:
            self.refresh_token = new_refresh
            if self.refresh_sink is not None:
                self.refresh_sink(new_refresh)
            elif self.vault is not None:
                self.vault.put_refresh_token(self.vault_key, new_refresh)

        token = client_token
        if not token:
            token = (
                self.vault.pop_turnstile(self.sitekey)
                if self.vault is not None
                else None
            )
        if not token:
            return AdapterResult(status="retryable", retryable=True, error_code="sin_turnstile")

        before = self._measure(uid, region)
        if before is None:
            return AdapterResult(status="rejected", error_code="sin_baseline")
        status, body = self.transport(
            "POST",
            self.send_url,
            {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
            {"uid": uid, "operationId": op_id, "turnstileToken": token},
        )
        after = self._measure(uid, region)
        if after is None:
            result = AdapterResult(
                status="no_confirmado",
                error_code="sin_veredicto",
                evidence_ref=op_id,
                http_status=status,
            )
            self._remember(op_id, result)
            return result
        measured = after - before

        if 200 <= status < 300:
            payload = _json(body)
            reported = _int(
                payload.get("likes")
                or payload.get("amount")
                or payload.get("reported")
                or payload.get("likes_enviados")
            )
            result = AdapterResult(
                reported=reported,
                measured=measured,
                evidence_ref=op_id,
                status="ok" if measured > 0 else "no_confirmado",
                error_code=(
                    "" if measured > 0 else ("sin_delta" if measured == 0 else "delta_negativo")
                ),
                http_status=status,
            )
            self._remember(op_id, result)
            return result
        result = self._error("likesffx", status, body)
        self._remember(op_id, result)
        return result

    @classmethod
    def from_env(
        cls,
        *,
        transport: Transport | None = None,
        vault: WireVault | None = None,
        idempotency: IdempotencyStore | None = None,
        measure: Callable[[str, str], int | None] | None = None,
    ) -> "LikesFFXAdapter":
        anon = os.environ.get("LIKESFFX_SUPABASE_ANON_KEY", "").strip()
        url = os.environ.get("LIKESFFX_SUPABASE_URL", SUPABASE_URL_DEFAULT).strip()
        refresh = os.environ.get("LIKESFFX_REFRESH_TOKEN", "").strip()
        if not refresh and vault is not None:
            refresh = vault.get_refresh_token("likesffx")
        if refresh and vault is not None:
            vault.put_refresh_token("likesffx", refresh)
        return cls(
            supabase_url=url,
            anon_key=anon,
            refresh_token=refresh,
            transport=transport,
            vault=vault,
            idempotency=idempotency,
            measure=measure,
            send_url=os.environ.get("LIKESFFX_SEND_URL", "").strip() or None,
            account=os.environ.get("LIKESFFX_ACCOUNT", "").strip(),
        )


__all__ = ["LikesFFXAdapter", "SEND_URL", "SITEKEY", "SUPABASE_URL_DEFAULT"]
