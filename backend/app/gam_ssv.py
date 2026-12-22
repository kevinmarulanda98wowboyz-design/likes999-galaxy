"""Google Ad Manager rewarded-web SSV: verify first, credit once.

This module implements the server half of the Google SSV contract described by
Google Ad Manager. ``app.rewarded_ads`` wires it only when the operator sets a
public key and key id; otherwise the callback returns 503:

* Google sends a GET callback after a rewarded interaction completes.
* The last two query parameters are ``signature`` and ``key_id``.
* The signed content is the raw query string before ``&signature=``.
* The signature is ECDSA/SHA-256 over that content, verified with the public
  key selected by ``key_id`` from Google's key server.

The web callback must also identify the GRIID account. GAM's rewarded-web page
does not document ``user_id``/``custom_data`` for GPT, so this module refuses to
credit without a server-issued ad token echoed in ``custom_data``. If Google
confirms another correlation mechanism, adapt ``claim_gam_ssv_reward`` rather
than trusting a client-supplied identifier.
"""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import hashlib
import hmac
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import credits, sessions
from .config import settings
from .db import AdClaim, CreditLedger, User, begin_immediate

#: Official Google SSV key server used by the AdMob/GAM mobile SSV guides.
#: Google's rewarded-web page says to use SSV but does not print the key URL;
#: confirm it with the Ad Manager account before enabling a network fetcher.
GOOGLE_SSV_KEY_SERVER = "https://www.gstatic.com/admob/reward/verifier-keys.json"

_TRANSACTION_RE = re.compile(r"^[0-9a-fA-F]{16,64}$")


class SsvError(Exception):
    """A callback that must not credit anything."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class SsvReward:
    transaction_id: str
    ad_network: str
    ad_unit: str
    reward_amount: int
    reward_item: str
    timestamp_ms: int
    key_id: str
    signature: str
    custom_data: str | None = None
    user_id: str | None = None


def _decode_signature(value: str) -> bytes:
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, binascii.Error, UnicodeEncodeError) as exc:
        raise SsvError("ssv_firma_invalida", "Firma SSV invalida.") from exc


def _parse_required(params: dict[str, str], name: str) -> str:
    value = str(params.get(name, "")).strip()
    if not value:
        raise SsvError("ssv_incompleto", f"Falta el parametro SSV {name}.")
    return value


def parse_and_verify(
    raw_query: str,
    public_key_pem: str | bytes,
    *,
    now_ms: int | None = None,
    max_age_seconds: int = 300,
) -> SsvReward:
    """Verify one Google SSV callback and return its typed reward event.

    ``raw_query`` must be the query string exactly as received, without the
    leading ``?``. Re-serialising the parameters would invalidate the signature.
    """
    raw = str(raw_query or "").lstrip("?")
    if "&signature=" not in raw:
        raise SsvError("ssv_firma_ausente", "La llamada SSV no trae firma.")
    content, _, tail = raw.partition("&signature=")
    signature, sep, key_id = tail.partition("&key_id=")
    if not sep or not signature or not key_id or "&" in key_id:
        raise SsvError(
            "ssv_firma_ausente",
            "La firma y key_id deben ser los dos ultimos parametros.",
        )

    params = dict(parse_qsl(content, keep_blank_values=True))
    transaction_id = _parse_required(params, "transaction_id")
    if not _TRANSACTION_RE.fullmatch(transaction_id):
        raise SsvError("ssv_transaccion_invalida", "transaction_id invalido.")
    try:
        reward_amount = int(_parse_required(params, "reward_amount"))
        timestamp_ms = int(_parse_required(params, "timestamp"))
    except ValueError as exc:
        raise SsvError("ssv_incompleto", "Recompensa o timestamp invalido.") from exc
    if reward_amount < 1:
        raise SsvError("ssv_recompensa_invalida", "reward_amount invalido.")

    moment = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000) if now_ms is None else int(now_ms)
    age_ms = moment - timestamp_ms
    if age_ms > max(0, int(max_age_seconds)) * 1000:
        raise SsvError("ssv_caducado", "La llamada SSV ha caducado.", 401)
    if age_ms < -60_000:
        raise SsvError("ssv_futuro", "La llamada SSV tiene un timestamp futuro.", 401)

    try:
        pem = (
            public_key_pem.replace("\\n", "\n")
            if isinstance(public_key_pem, str)
            else public_key_pem
        )
        key = serialization.load_pem_public_key(
            pem.encode("utf-8") if isinstance(pem, str) else pem
        )
        if not isinstance(key, ec.EllipticCurvePublicKey):
            raise SsvError("ssv_clave_invalida", "La clave SSV no es ECDSA.")
        key.verify(
            _decode_signature(signature),
            content.encode("utf-8"),
            ec.ECDSA(hashes.SHA256()),
        )
    except SsvError:
        raise
    except (ValueError, TypeError, InvalidSignature) as exc:
        raise SsvError("ssv_firma_invalida", "Firma SSV invalida.", 401) from exc

    return SsvReward(
        transaction_id=transaction_id.lower(),
        ad_network=str(params.get("ad_network", "")),
        ad_unit=_parse_required(params, "ad_unit"),
        reward_amount=reward_amount,
        reward_item=_parse_required(params, "reward_item"),
        timestamp_ms=timestamp_ms,
        key_id=str(key_id),
        signature=signature,
        custom_data=(str(params["custom_data"]) if params.get("custom_data") else None),
        user_id=(str(params["user_id"]) if params.get("user_id") else None),
    )


def _token_user(token: str, user: User) -> None:
    payload = sessions.verify_payload(token)
    if not payload:
        raise SsvError("ssv_sesion_invalida", "La sesion del anuncio no es valida.", 401)
    parts = payload.split(":")
    if len(parts) != 3 or parts[0] != credits.AD_PAYLOAD_TAG:
        raise SsvError("ssv_sesion_invalida", "La sesion del anuncio no es valida.", 401)
    try:
        token_user_id = int(parts[1])
        issued = int(parts[2])
    except ValueError as exc:
        raise SsvError("ssv_sesion_invalida", "La sesion del anuncio no es valida.", 401) from exc
    if token_user_id != int(user.id):
        raise SsvError("ssv_sesion_invalida", "La sesion pertenece a otra cuenta.", 401)
    elapsed = int(dt.datetime.now(dt.timezone.utc).timestamp()) - issued
    if elapsed < max(0, int(settings.ad_min_watch_seconds)):
        raise SsvError("ssv_incompleto", "El anuncio aun no se ha completado.", 400)


def claim_gam_ssv_reward(
    session: Session,
    user: User,
    reward: SsvReward,
    *,
    token: str,
    reward_credits: int | None = None,
) -> int:
    """Credit a verified GAM SSV event exactly once.

    The token must be the server-issued ad token echoed as ``custom_data``.
    ``user_id`` is parsed for diagnostics only: GAM's rewarded-web correlation is
    not documented, and that field is not the GRIID account identifier.
    """
    if not reward.custom_data:
        raise SsvError(
            "ssv_usuario_no_identificado",
            "La llamada SSV no trae custom_data con la sesion de GRIID.",
            401,
        )
    if not hmac.compare_digest(str(reward.custom_data), str(token)):
        raise SsvError("ssv_sesion_invalida", "custom_data no coincide con la sesion.", 401)
    _token_user(token, user)

    digest = hashlib.sha256(f"gam_ssv:{reward.transaction_id}".encode("utf-8")).hexdigest()
    amount = max(0, int(settings.ad_reward_credits if reward_credits is None else reward_credits))
    cap = max(0, int(settings.ad_max_per_day))
    begin_immediate(session)
    try:
        if session.get(AdClaim, digest) is not None:
            session.rollback()
            raise SsvError("ssv_duplicado", "Esta transaccion SSV ya se cobro.", 409)
        if cap > 0:
            start = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
            claimed = int(
                session.execute(
                    select(func.count())
                    .select_from(AdClaim)
                    .where(AdClaim.user_id == int(user.id), AdClaim.created_at >= start)
                ).scalar_one()
            )
            if claimed >= cap:
                session.rollback()
                raise SsvError(
                    "limite_anuncios",
                    f"Alcanzaste el limite de {cap} anuncios recompensados hoy.",
                    429,
                )
        user.credits_balance = int(user.credits_balance or 0) + amount
        session.add(AdClaim(token_digest=digest, user_id=int(user.id), credits=amount))
        session.add(
            CreditLedger(
                user_id=int(user.id),
                reason="ad_reward",
                amount=amount,
                balance_after=int(user.credits_balance),
                reference=f"gam_ssv:{reward.transaction_id}"[:64],
            )
        )
        session.flush()
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise SsvError("ssv_duplicado", "Esta transaccion SSV ya se cobro.", 409) from exc
    except SsvError:
        raise
    return amount


__all__ = [
    "GOOGLE_SSV_KEY_SERVER",
    "SsvError",
    "SsvReward",
    "claim_gam_ssv_reward",
    "parse_and_verify",
]
