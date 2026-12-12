"""Adaptadores Tier B para el router wire.

``likesff``, ``limitelike`` y ``likeff`` son async; el router existente es
síncrono. Este módulo los envuelve sin ocultar el resultado: solo ``ok`` cuando
Garena mide baseline y delta. El proveedor reporta; Garena dicta.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from typing import Callable

from ...providers.likeff import LikeFFProvider
from ...providers.likesff import LikesFFProvider
from ...providers.limitelike import LimiteLikeProvider
from ..router import AdapterResult

MeasureFn = Callable[[str, str], int | None]


def _run(coro):
    return asyncio.run(coro)


def _measured(before: int | None, after: int | None) -> int | None:
    if before is None or after is None:
        return None
    return after - before


def _retryable_reason(reason: str) -> bool:
    text = str(reason or "")
    return any(code in text for code in ("http 408", "http 425", "http 429", "http 5"))


class LikesFFAdapter:
    name = "likesff"
    cost = 2
    regions: tuple[str, ...] = ("BR", "US", "NA", "SAC")
    limite_dia = 1
    tier = "B"
    authorized = True
    performs_real_side_effects = True

    def __init__(
        self,
        refresh_token: str,
        web_key: str,
        measure: MeasureFn | None,
        *,
        authorization_reference: str = "",
    ) -> None:
        self._provider = LikesFFProvider(refresh_token, web_key)
        self._measure = measure
        self.authorization_reference = authorization_reference

    def health(self) -> bool:
        # La credencial decide si el adaptador existe; el medidor se exige al
        # enviar. Así el registro no confunde "falta token" con "falta Garena".
        return self._provider.is_ready()

    def send(self, uid: str, region: str, *, operation_id: str = "") -> AdapterResult:
        if self._measure is None:
            return AdapterResult(status="rejected", error_code="sin_medidor")
        result = _run(self._provider.send(uid, region, measure=self._measure))
        measured = _measured(result.likes_before, result.likes_after)
        return AdapterResult(
            reported=result.reported,
            measured=measured,
            evidence_ref=operation_id,
            status=result.status,
            error_code="" if result.status == "ok" else result.reason,
            retryable=result.status == "rejected" and _retryable_reason(result.reason),
        )


class LimiteLikeAdapter:
    name = "limitelike"
    cost = 3
    regions: tuple[str, ...] = ("BR", "US", "NA", "SAC")
    limite_dia = 1
    tier = "B"
    authorized = True
    performs_real_side_effects = True

    def __init__(
        self,
        get_code: Callable[[], str | None],
        measure: MeasureFn | None,
        *,
        authorization_reference: str = "",
        poll_attempts: int = 12,
        poll_interval: float = 5.0,
    ) -> None:
        self._provider = LimiteLikeProvider(
            get_code, poll_attempts=poll_attempts, poll_interval=poll_interval
        )
        self._measure = measure
        self.authorization_reference = authorization_reference

    def health(self) -> bool:
        # La credencial decide si el adaptador existe; el medidor se exige al
        # enviar. Así el registro no confunde "falta token" con "falta Garena".
        return self._provider.is_ready()

    def send(self, uid: str, region: str, *, operation_id: str = "") -> AdapterResult:
        if self._measure is None:
            return AdapterResult(status="rejected", error_code="sin_medidor")
        result = _run(self._provider.send(uid, region, measure=self._measure))
        measured = _measured(result.likes_before, result.likes_after)
        return AdapterResult(
            reported=result.reported,
            measured=measured,
            evidence_ref=operation_id,
            status=result.status,
            error_code="" if result.status == "ok" else result.reason,
            retryable=result.status == "rejected" and _retryable_reason(result.reason),
        )


class LikeFFAdapter:
    name = "likeff"
    cost = 1
    regions: tuple[str, ...] = ("BR", "US", "NA", "SAC")
    limite_dia = 1
    tier = "B"
    authorized = True
    performs_real_side_effects = True

    def __init__(
        self,
        anon_key: str,
        measure: MeasureFn | None,
        *,
        authorization_reference: str = "",
        device_id: str = "",
        vault: object | None = None,
        rotate_device_id: bool = False,
    ) -> None:
        persisted = ""
        if vault is not None:
            try:
                persisted = str(vault.get_device_id("likeff") or "")  # type: ignore[attr-defined]
            except Exception:
                persisted = ""
        current = str(device_id or persisted or "").strip()
        if rotate_device_id or not current:
            current = uuid.uuid4().hex
            if vault is not None:
                with contextlib.suppress(Exception):
                    vault.put_device_id("likeff", current)  # type: ignore[attr-defined]
        self._provider = LikeFFProvider(anon_key, device_id=current or None)
        self._measure = measure
        self.authorization_reference = authorization_reference

    def health(self) -> bool:
        return self._provider.is_ready()

    def send(self, uid: str, region: str, *, operation_id: str = "") -> AdapterResult:
        if self._measure is None:
            return AdapterResult(status="rejected", error_code="sin_medidor")
        result = _run(self._provider.send(uid, region, measure=self._measure))
        measured = _measured(result.likes_before, result.likes_after)
        return AdapterResult(
            reported=result.reported,
            measured=measured,
            evidence_ref=operation_id,
            status=result.status,
            error_code="" if result.status == "ok" else result.reason,
            retryable=result.status == "rejected" and _retryable_reason(result.reason),
        )


__all__ = ["LikeFFAdapter", "LikesFFAdapter", "LimiteLikeAdapter"]
