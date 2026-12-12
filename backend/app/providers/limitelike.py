"""Proveedor Tier B limitelike con code de un solo uso y validación estricta de delta."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Awaitable, Any
import httpx

from app.providers.likesff import SendResult

BASE_URL = "https://limitelike.app"
DEFAULT_HEADERS = {
    "Content-Type": "application/json",
    "X-Requested-With": "LimiteLike",
}

PostJsonFn = Callable[[str, dict[str, Any], dict[str, str]], Awaitable[tuple[int, dict[str, Any]]]]
GetJsonFn = Callable[[str, dict[str, Any], dict[str, str]], Awaitable[tuple[int, dict[str, Any]]]]


async def _default_post(url: str, payload: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    async with httpx.AsyncClient(timeout=40) as client:
        resp = await client.post(url, json=payload, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data


async def _default_get(url: str, params: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data


class LimiteLikeProvider:
    name = "limitelike"

    def __init__(
        self,
        get_code: Callable[[], str | None],
        post_fn: PostJsonFn = _default_post,
        get_fn: GetJsonFn = _default_get,
    ) -> None:
        self._get_code = get_code
        self._post = post_fn
        self._get = get_fn

    def is_ready(self) -> bool:
        return bool(self._get_code())

    async def send(self, uid: str, independent_after: int | None = None) -> SendResult:
        code = self._get_code()
        if not code:
            return SendResult("sin_baseline", "sin code")

        v_status, _ = await self._post(
            f"{BASE_URL}/api/verificar",
            {"code": code, "ref": "", "device": "api"},
            DEFAULT_HEADERS,
        )
        if v_status != 200:
            return SendResult("rejected", f"verificar {v_status}")

        j_status, j_data = await self._post(
            f"{BASE_URL}/api/enviar",
            {"target_uid": uid},
            DEFAULT_HEADERS,
        )
        if j_status != 200 or not j_data.get("job"):
            return SendResult("rejected", f"enviar {j_status}")

        _, s_data = await self._get(
            f"{BASE_URL}/api/enviar/job",
            {"id": j_data["job"]},
            DEFAULT_HEADERS,
        )
        before = int(s_data.get("likes_antes") or 0)
        reported_after = int(s_data.get("likes_despues") or 0)
        effective_after = independent_after if independent_after is not None else reported_after

        if effective_after > before:
            return SendResult("ok", "", likes_before=before, likes_after=effective_after)

        return SendResult("no_confirmado", "job sin delta", likes_before=before, likes_after=effective_after)
