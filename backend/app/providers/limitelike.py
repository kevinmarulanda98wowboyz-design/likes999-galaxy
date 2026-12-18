"""Proveedor Tier B limitelike con code de un solo uso y delta medido."""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

import httpx

from .contract_endpoints import surface_origin
from .likesff import MeasureFn, SendResult

BASE_URL = surface_origin("limitelike")
DEFAULT_HEADERS = {
    "Content-Type": "application/json",
    "X-Requested-With": "LimiteLike",
}

PostJsonFn = Callable[
    [str, dict[str, Any], dict[str, str]], Awaitable[tuple[int, dict[str, Any]]]
]
GetJsonFn = Callable[
    [str, dict[str, Any], dict[str, str]], Awaitable[tuple[int, dict[str, Any]]]
]


async def _default_post(
    url: str, payload: dict[str, Any], headers: dict[str, str]
) -> tuple[int, dict[str, Any]]:
    async with httpx.AsyncClient(timeout=40) as client:
        resp = await client.post(url, json=payload, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data


async def _default_get(
    url: str, params: dict[str, Any], headers: dict[str, str]
) -> tuple[int, dict[str, Any]]:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data


def _int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class LimiteLikeProvider:
    name = "limitelike"

    def __init__(
        self,
        get_code: Callable[[], str | None],
        post_fn: PostJsonFn | None = None,
        get_fn: GetJsonFn | None = None,
        *,
        poll_attempts: int = 45,
        poll_interval: float = 2.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._get_code = get_code
        self._client = client or httpx.AsyncClient(timeout=40)
        self._post = post_fn or self._client_post
        self._get = get_fn or self._client_get
        self.base_url = BASE_URL
        self._poll_attempts = max(1, int(poll_attempts))
        self._poll_interval = max(0.0, float(poll_interval))

    async def _client_post(
        self, url: str, payload: dict[str, Any], headers: dict[str, str]
    ) -> tuple[int, dict[str, Any]]:
        resp = await self._client.post(url, json=payload, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data

    async def _client_get(
        self, url: str, params: dict[str, Any], headers: dict[str, str]
    ) -> tuple[int, dict[str, Any]]:
        resp = await self._client.get(url, params=params, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data

    def is_ready(self) -> bool:
        return bool(self._get_code() and self.base_url)

    def _measure(self, uid: str, region: str, measure: MeasureFn | None) -> int | None:
        if measure is None:
            return None
        try:
            return measure(uid, region)
        except Exception:
            return None

    async def send(
        self,
        uid: str,
        region: str = "US",
        *,
        independent_before: int | None = None,
        independent_after: int | None = None,
        measure: MeasureFn | None = None,
        allow_reported: bool = False,
    ) -> SendResult:
        code = self._get_code()
        if not code:
            return SendResult("sin_baseline", "sin code")

        before = independent_before
        if before is None:
            before = self._measure(uid, region, measure)
        if before is None:
            return SendResult("sin_baseline", "sin baseline independiente")

        v_status, v_data = await self._post(
            f"{self.base_url}/api/verificar",
            {"code": code, "ref": "", "device": "api"},
            DEFAULT_HEADERS,
        )
        if v_status != 200 or v_data.get("ok") is False:
            detail = str(v_data.get("error") or f"verificar {v_status}")
            return SendResult("rejected", detail, likes_before=before)

        j_status, j_data = await self._post(
            f"{self.base_url}/api/enviar",
            {"target_uid": uid},
            DEFAULT_HEADERS,
        )
        if j_status != 200 or not j_data.get("job"):
            detail = str(j_data.get("error") or f"enviar {j_status}")
            return SendResult("rejected", detail, likes_before=before)

        reported: int | None = None
        after = independent_after
        for attempt in range(self._poll_attempts):
            if after is not None:
                break
            if attempt:
                await asyncio.sleep(self._poll_interval)
            s_status, s_data = await self._get(
                f"{self.base_url}/api/enviar/job",
                {"id": j_data["job"]},
                DEFAULT_HEADERS,
            )
            if s_status != 200:
                continue
            reported = _int(s_data.get("likes_despues")) or reported
            if s_data.get("listo"):
                after = self._measure(uid, region, measure)
                break
            after = self._measure(uid, region, measure)

        if after is None and allow_reported and reported is not None:
            after = reported
        if after is None:
            return SendResult(
                "no_confirmado",
                "sin veredicto independiente",
                likes_before=before,
                reported=reported,
            )
        if after > before:
            return SendResult(
                "ok", "", likes_before=before, likes_after=after, reported=reported
            )
        return SendResult(
            "no_confirmado",
            "job sin delta",
            likes_before=before,
            likes_after=after,
            reported=reported,
        )


__all__ = ["LimiteLikeProvider", "BASE_URL"]
