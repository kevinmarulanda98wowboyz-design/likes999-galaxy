"""Proveedor Tier B likeff con el contrato Supabase observado.

El sitio solo confirma que aceptó la solicitud. El veredicto de entrega lo da
Garena con ``GetPlayerPersonalShow`` antes y después; sin delta no hay ``ok``.
"""

from __future__ import annotations

import os
import uuid
from typing import Any, Awaitable, Callable

import httpx

from .contract_endpoints import surface_origin
from .likesff import SendResult

BASE_URL = surface_origin("likeff")
ANON_ENV = "LIKESFF_LIKEOFF_ANON"

PostJsonFn = Callable[
    [str, dict[str, Any], dict[str, str]], Awaitable[tuple[int, dict[str, Any]]]
]
MeasureFn = Callable[[str, str], int | None]


async def _default_post(
    url: str, payload: dict[str, Any], headers: dict[str, str]
) -> tuple[int, dict[str, Any]]:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, json=payload, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data


def _int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class LikeFFProvider:
    name = "likeff"

    def __init__(
        self,
        anon_key: str | None,
        *,
        post_fn: PostJsonFn = _default_post,
        device_id: str | None = None,
    ) -> None:
        self.anon_key = str(anon_key or "").strip()
        configured = str(os.environ.get("LIKESFF_LIKEOFF_DEVICE_ID") or "").strip()
        self.device_id = str(device_id or configured or uuid.uuid4())
        self._post = post_fn
        self.base_url = BASE_URL

    def is_ready(self) -> bool:
        return bool(self.anon_key and self.base_url)

    async def send(
        self,
        uid: str,
        region: str = "US",
        *,
        baseline: int | None = None,
        measure: MeasureFn | None = None,
    ) -> SendResult:
        if not self.is_ready():
            return SendResult("rejected", "sin anon key")

        before = baseline
        if before is None and measure is not None:
            try:
                before = measure(uid, region)
            except Exception:
                before = None
        if before is None:
            return SendResult("sin_baseline", "medidor sin baseline")

        status, data = await self._post(
            f"{self.base_url}/functions/v1/free-likes-claim",
            {"player_id": uid, "device_id": self.device_id},
            {
                "apikey": self.anon_key,
                "Authorization": f"Bearer {self.anon_key}",
            },
        )
        if status != 200:
            return SendResult("rejected", f"http {status}", likes_before=before)

        body = str(data)
        if data.get("status") == "failed" or "disabled" in body.lower():
            return SendResult("rejected", "free_disabled", likes_before=before)

        reported = _int(data.get("likes") or data.get("amount"))
        after = None
        if measure is not None:
            try:
                after = measure(uid, region)
            except Exception:
                after = None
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
            "sin delta medido",
            likes_before=before,
            likes_after=after,
            reported=reported,
        )


__all__ = ["LikeFFProvider", "BASE_URL", "ANON_ENV"]
