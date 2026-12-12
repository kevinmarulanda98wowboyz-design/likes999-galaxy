"""Proveedor Tier B likesff con verificación de baseline y delta real."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Awaitable, Any
import httpx

from app.providers.firebase_token import get_id_token

BASE_URL = "https://likesff.app"


@dataclass
class SendResult:
    status: str
    reason: str = ""
    likes_before: int | None = None
    likes_after: int | None = None


HttpGetFn = Callable[[str, dict[str, Any], dict[str, str]], Awaitable[tuple[int, dict[str, Any]]]]


async def _default_get(url: str, params: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json() if resp.content else {}
        return resp.status_code, data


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

    def is_ready(self) -> bool:
        return bool(self.refresh_token and self.web_key)

    async def send(self, uid: str, region: str = "US", measured_after: int | None = None) -> SendResult:
        if not self.is_ready():
            return SendResult("sin_baseline", "falta credencial o web_key")

        status_info, info_data = await self._get(f"{BASE_URL}/api/INFO", {"id": uid, "region": region}, {})
        if status_info != 200:
            return SendResult("sin_baseline", f"info http {status_info}")

        before = int(info_data.get("likes") or 0)
        token = await get_id_token(self.refresh_token or "", self.web_key or "")

        status_send, send_data = await self._get(
            f"{BASE_URL}/api/LIKE-SITE",
            {"id": uid, "region": region},
            {
                "x-firebase-token": token,
                "Origin": BASE_URL,
                "X-Requested-With": "likesff",
            },
        )
        if status_send != 200:
            return SendResult("rejected", f"http {status_send}", likes_before=before)

        if str(send_data.get("message", "")).upper() == "NOT_VIP":
            return SendResult("rejected", "NOT_VIP", likes_before=before)

        after = measured_after if measured_after is not None else int(send_data.get("likes_after") or 0)
        if after > before:
            return SendResult("ok", "", likes_before=before, likes_after=after)

        return SendResult("no_confirmado", "sin delta medido", likes_before=before, likes_after=after)
