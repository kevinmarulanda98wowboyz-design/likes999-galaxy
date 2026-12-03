"""FASE 14: fachada fail-closed de anuncios de vídeo recompensados.

Los verificadores reales viven en ``app.gam_ssv`` (ECDSA/SHA-256 de Google Ad
Manager) y ``app.ad_rewards`` (HMAC de un intermediario autorizado). Este módulo
solo los selecciona, expone el estado real del proveedor y reutiliza el token de
anuncio y el ledger de Wallet 2.0. No hay una segunda economía.

Ningún callback del navegador acredita monedas: el crédito ocurre después de
verificar una firma de proveedor y de consumir una sola vez la transacción.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ad_rewards, credits, gam_ssv, sessions
from .config import settings
from .db import AdClaim, CreditLedger, User

PROVIDER_GAM = "gam"
PROVIDER_ADSTERRA = "adsterra"
_VALID_PROVIDERS = {PROVIDER_GAM, PROVIDER_ADSTERRA}


class RewardedAdsError(Exception):
    """Estado de anuncio recompensado que no se puede completar."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _configured(provider: str) -> bool:
    if provider == PROVIDER_GAM:
        return bool(
            settings.rewarded_ads_enabled
            and settings.gam_ssv_public_key_pem
            and settings.gam_ssv_key_id
        )
    if provider == PROVIDER_ADSTERRA:
        return bool(
            settings.rewarded_ads_enabled and settings.adsterra_reward_secret
        )
    return False


def _selected_provider() -> str:
    if not settings.rewarded_ads_enabled:
        return "off"
    requested = str(settings.rewarded_ads_provider or "off").strip().lower()
    if requested in _VALID_PROVIDERS:
        return requested
    if requested == "auto":
        for candidate in (PROVIDER_GAM, PROVIDER_ADSTERRA):
            if _configured(candidate):
                return candidate
    return "off"


def provider_status() -> dict:
    """Estado que la UI puede mostrar sin prometer una recompensa inexistente."""
    provider = _selected_provider()
    configured = _configured(provider) if provider in _VALID_PROVIDERS else False
    missing: list[str] = []
    if not settings.rewarded_ads_enabled:
        missing.append("LIKES999_REWARDED_ADS_ENABLED")
    if provider == PROVIDER_GAM:
        if not settings.gam_ssv_public_key_pem:
            missing.append("LIKES999_GAM_SSV_PUBLIC_KEY_PEM")
        if not settings.gam_ssv_key_id:
            missing.append("LIKES999_GAM_SSV_KEY_ID")
    elif provider == PROVIDER_ADSTERRA:
        if not settings.adsterra_reward_secret:
            missing.append("LIKES999_ADSTERRA_REWARD_SECRET")
    elif settings.rewarded_ads_enabled:
        missing.append("LIKES999_REWARDED_ADS_PROVIDER")
    return {
        "available": bool(configured),
        "configured": bool(configured),
        "provider": provider if provider in _VALID_PROVIDERS else "none",
        "mode": "external" if configured else "disabled",
        "missing": missing,
        "reward_credits": max(0, int(settings.ad_reward_credits)),
        "max_per_day": max(0, int(settings.ad_max_per_day)),
        "min_watch_seconds": max(1, int(settings.ad_min_watch_seconds)),
        "ssv_callback_path": "/api/v2/ads/rewarded/ssv",
        "callback_path": "/api/v2/ads/rewarded/callback",
    }


def _user_from_token(session: Session, token: str) -> User:
    payload = sessions.verify_payload(token)
    if not payload:
        raise RewardedAdsError(
            "session_invalida", "La sesión del anuncio no es válida.", 401
        )
    parts = payload.split(":")
    if len(parts) != 3 or parts[0] != credits.AD_PAYLOAD_TAG:
        raise RewardedAdsError(
            "session_invalida", "La sesión del anuncio no es válida.", 401
        )
    try:
        user_id = int(parts[1])
    except ValueError as exc:
        raise RewardedAdsError(
            "session_invalida", "La sesión del anuncio no es válida.", 401
        ) from exc
    user = session.get(User, user_id)
    if user is None:
        raise RewardedAdsError(
            "session_invalida", "La sesión del anuncio no es válida.", 401
        )
    return user


def issue_session(session: Session, user: User) -> dict:
    """Emite el token que el cliente debe repetir en ``custom_data``."""
    status = provider_status()
    if not status["configured"]:
        raise RewardedAdsError(
            "proveedor_no_configurado",
            "No hay un proveedor de vídeo recompensado configurado.",
            503,
        )
    token = credits.issue_ad_token(user)
    return {
        "provider": status["provider"],
        "token": token,
        "expires_in_seconds": credits.AD_TOKEN_TTL_SECONDS,
        "min_watch_seconds": status["min_watch_seconds"],
        "reward_credits": status["reward_credits"],
        "max_per_day": status["max_per_day"],
        "ssv_callback_path": status["ssv_callback_path"],
        "callback_path": status["callback_path"],
    }


def _digest(provider: str, transaction_id: str) -> str:
    if provider == PROVIDER_GAM:
        return hashlib.sha256(f"gam_ssv:{transaction_id}".encode("utf-8")).hexdigest()
    return hashlib.sha256(
        f"{ad_rewards.PROVIDER_EVENT_TAG}:{provider}:{transaction_id}".encode("utf-8")
    ).hexdigest()


def status_for(
    session: Session, user: User, *, transaction_id: str, provider: str | None = None
) -> dict:
    selected = (provider or provider_status()["provider"] or "").strip().lower()
    if selected not in _VALID_PROVIDERS:
        raise RewardedAdsError("proveedor_no_soportado", "Proveedor no soportado.", 400)
    if not transaction_id or len(transaction_id) > 128:
        raise RewardedAdsError("transaccion_invalida", "Transacción inválida.", 400)
    digest = _digest(selected, transaction_id)
    claim = session.get(AdClaim, digest)
    if claim is None:
        return {
            "transaction_id": transaction_id,
            "provider": selected,
            "status": "pending",
            "credits": 0,
        }
    if int(claim.user_id) != int(user.id):
        # No se confirma ni se niega la existencia de la transacción de otro.
        raise RewardedAdsError("no_encontrada", "Esa transacción no existe.", 404)
    return {
        "transaction_id": transaction_id,
        "provider": selected,
        "status": "confirmed",
        "credits": int(claim.credits or 0),
    }


def history(session: Session, user: User, *, limit: int = 50) -> list[dict]:
    rows = session.execute(
        select(CreditLedger)
        .where(
            CreditLedger.user_id == int(user.id),
            CreditLedger.reason == "ad_reward",
        )
        .order_by(CreditLedger.id.desc())
        .limit(max(1, min(int(limit), 100)))
    ).scalars()
    items = []
    for row in rows:
        reference = str(row.reference or "")
        provider, _, transaction_id = reference.partition(":")
        if provider == "gam_ssv":
            provider = PROVIDER_GAM
        items.append(
            {
                "provider": provider or "unknown",
                "transaction_id": transaction_id or reference,
                "status": "confirmed",
                "credits": int(row.amount or 0),
                "balance_after": int(row.balance_after or 0),
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )
    return items


def claim_gam_callback(session: Session, raw_query: str) -> dict:
    """Verifica y acredita un callback SSV de GAM. Solo el servidor de Google firma."""
    status = provider_status()
    if status["provider"] != PROVIDER_GAM or not status["configured"]:
        raise RewardedAdsError(
            "proveedor_no_configurado", "GAM SSV no está configurado.", 503
        )
    try:
        reward = gam_ssv.parse_and_verify(
            raw_query,
            settings.gam_ssv_public_key_pem,
            max_age_seconds=max(0, int(settings.gam_ssv_max_age_seconds)),
        )
        if settings.gam_ssv_key_id and reward.key_id != settings.gam_ssv_key_id:
            raise gam_ssv.SsvError(
                "ssv_clave_invalida",
                "La clave SSV no es la configurada para esta cuenta.",
                401,
            )
        token = str(reward.custom_data or "")
        if not token:
            raise gam_ssv.SsvError(
                "ssv_usuario_no_identificado",
                "La llamada SSV no trae custom_data con la sesión de GRIID.",
                401,
            )
        user = _user_from_token(session, token)
        amount = gam_ssv.claim_gam_ssv_reward(session, user, reward, token=token)
    except (gam_ssv.SsvError, RewardedAdsError) as exc:
        raise RewardedAdsError(
            getattr(exc, "code", "ssv_rechazado"),
            getattr(exc, "message", str(exc)),
            getattr(exc, "status", getattr(exc, "status_code", 400)),
        ) from exc
    return {
        "ok": True,
        "provider": PROVIDER_GAM,
        "transaction_id": reward.transaction_id,
        "status": "confirmed",
        "credits": amount,
        "balance": int(user.credits_balance or 0),
    }


def claim_hmac_callback(session: Session, event: ad_rewards.AdCompletionEvent) -> dict:
    """Verifica y acredita un evento HMAC del intermediario autorizado."""
    status = provider_status()
    if status["provider"] != PROVIDER_ADSTERRA or not status["configured"]:
        raise RewardedAdsError(
            "proveedor_no_configurado", "El proveedor HMAC no está configurado.", 503
        )
    try:
        user = session.get(User, int(event.user_id))
        if user is None:
            raise RewardedAdsError(
                "usuario_no_encontrado", "El evento no identifica una cuenta.", 404
            )
        amount = ad_rewards.claim_verified_ad_reward(
            session,
            user,
            event,
            secret=settings.adsterra_reward_secret,
            max_age_seconds=max(0, int(settings.adsterra_reward_max_age_seconds)),
        )
    except (ad_rewards.AdEventError, RewardedAdsError) as exc:
        raise RewardedAdsError(
            getattr(exc, "code", "evento_rechazado"),
            getattr(exc, "message", str(exc)),
            getattr(exc, "status_code", 400),
        ) from exc
    return {
        "ok": True,
        "provider": PROVIDER_ADSTERRA,
        "transaction_id": event.event_id,
        "status": "confirmed",
        "credits": amount,
        "balance": int(user.credits_balance or 0),
    }


__all__ = [
    "PROVIDER_ADSTERRA",
    "PROVIDER_GAM",
    "RewardedAdsError",
    "claim_gam_callback",
    "claim_hmac_callback",
    "history",
    "issue_session",
    "provider_status",
    "status_for",
]
