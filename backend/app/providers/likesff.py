"""Proveedor Tier B likesff con verificación de baseline y delta real."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import httpx

from .contract_endpoints import surface_origin
from .firebase_token import get_id_token

BASE_URL = surface_origin("likesff")


@dataclass
class SendResult:
    status: str
    reason: str = ""
    likes_before: int | None = None
    likes_after: int | None = None
    reported: int | None = None


HttpGetFn = Callable[
    [str, dict[str, Any], dict[str, str]], Awaitable[tuple[int, dict[str, Any]]]
]
MeasureFn = Callable[[str, str], int | None]


async def _default_get(
    url: str, params: dict[str, Any], headers: dict[str, str]
) -> tuple[int, dict[str, Any]]:
    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data


def _likes(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class LikesFFProvider:
    name = "likesff"

    def __init__(
        self,
        refresh_token: str | None,
        web_key: str | None,
        get_fn: HttpGetFn = _default_get,
    ) -> None:
        self.refresh_token = refresh_token
        self.web_key = web_key
        self._get = get_fn
        self.base_url = BASE_URL

    def is_ready(self) -> bool:
        return bool(self.refresh_token and self.web_key and self.base_url)

    async def _baseline(self, uid: str, region: str) -> int | None:
        status, data = await self._get(
            f"{self.base_url}/api/INFO", {"id": uid, "region": region}, {}
        )
        if status != 200:
            return None
        return _likes(data.get("likes"))

    async def send(
        self,
        uid: str,
        region: str = "US",
        *,
        measured_after: int | None = None,
        baseline: int | None = None,
        measure: MeasureFn | None = None,
    ) -> SendResult:
        if not self.is_ready():
            return SendResult("sin_baseline", "falta credencial o web_key")

        before = baseline
        if before is None and measure is not None:
            try:
                before = measure(uid, region)
            except Exception:
                before = None
            if before is None:
                return SendResult("sin_baseline", "medidor sin baseline")
        if before is None:
            before = await self._baseline(uid, region)
        if before is None:
            return SendResult("sin_baseline", "info sin contador")

        try:
            token = await get_id_token(self.refresh_token or "", self.web_key or "")
        except Exception:
            return SendResult("rejected", "firebase sin id_token", likes_before=before)

        status_send, send_data = await self._get(
            f"{self.base_url}/api/LIKE-SITE",
            {"id": uid, "region": region},
            {
                "x-firebase-token": token,
                "Origin": self.base_url,
                "X-Requested-With": "likesff",
            },
        )
        if status_send != 200:
            return SendResult(
                "rejected", f"http {status_send}", likes_before=before
            )

        if str(send_data.get("message", "")).upper() == "NOT_VIP":
            return SendResult("rejected", "NOT_VIP", likes_before=before)

        reported = _likes(send_data.get("likes") or send_data.get("amount"))
        after = measured_after
        if after is None and measure is not None:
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
        if after is None:
            after = _likes(send_data.get("likes_after"))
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


__all__ = ["LikesFFProvider", "SendResult", "BASE_URL"]
