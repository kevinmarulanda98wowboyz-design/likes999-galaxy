"""Resuelve y cachea ID tokens de Firebase a partir del refresh token del usuario."""

from __future__ import annotations

import time
from typing import Awaitable, Callable

import httpx

_CACHE: dict[tuple[str, str], tuple[str, float]] = {}
TokenPostFn = Callable[[str, dict[str, str]], Awaitable[dict]]


async def _default_post(url: str, data: dict[str, str]) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(url, data=data)
        resp.raise_for_status()
        return resp.json()


async def get_id_token(
    refresh_token: str,
    web_key: str,
    ttl_seconds: int = 3000,
    post_fn: TokenPostFn = _default_post,
    clock: Callable[[], float] = time.monotonic,
) -> str:
    if not refresh_token or not web_key:
        raise ValueError("Falta refresh_token o web_key")

    now = clock()
    cache_key = (refresh_token, web_key)
    cached = _CACHE.get(cache_key)
    if cached and cached[1] > now:
        return cached[0]

    url = f"https://securetoken.googleapis.com/v1/token?key={web_key}"
    payload = await post_fn(
        url, {"grant_type": "refresh_token", "refresh_token": refresh_token}
    )
    token = str(payload.get("id_token") or "").strip()
    if not token:
        raise ValueError("Firebase no devolvio id_token")
    _CACHE[cache_key] = (token, now + ttl_seconds)
    return token


def clear_token_cache() -> None:
    _CACHE.clear()
