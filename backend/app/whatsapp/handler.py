"""M66 — Recepcion y validacion del webhook de WhatsApp.

Contiene la logica **pura** de verificacion y despacho de eventos. Las rutas de
FastAPI (en :mod:`app.main`) solo hacen de adaptador HTTP: leen el cuerpo crudo,
delegan aqui y traducen el resultado.

Dos controles **distintos**:

* **GET** (``hub.verify_token``): confirma que quien configura el webhook conoce
  el secreto. No autentica los POST.
* **POST** (``X-Hub-Signature-256``): firma HMAC-SHA256 del cuerpo crudo. Es el
  control real de autenticidad de cada evento.

Nada de esto habilita el envio de mensajes ni cambia ``webhooks_enabled``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from ..config import settings
from .signing import verify_signature

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VerifyResult:
    """Resultado de la verificacion GET."""

    ok: bool
    challenge: str = ""
    reason: str = ""


def verify_subscription(
    mode: str | None,
    token: str | None,
    challenge: str | None,
    *,
    expected_token: str | None = None,
) -> VerifyResult:
    """Valida la suscripcion GET del webhook estilo Meta.

    Devuelve ``ok=True`` con el challenge solo si el modo es ``subscribe`` y el
    token coincide con el secreto configurado. Sin secreto configurado **falla de
    forma segura**: no hay modo abierto. Nunca revela el token esperado.
    """
    secret = settings.whatsapp_verify_token if expected_token is None else expected_token
    if not secret:
        return VerifyResult(False, reason="verify_token_no_configurado")
    if (mode or "").strip().lower() != "subscribe":
        return VerifyResult(False, reason="modo_invalido")
    if not token:
        return VerifyResult(False, reason="token_ausente")
    # Comparacion en tiempo constante para no filtrar el secreto por timing.
    import hmac

    if not hmac.compare_digest(str(token), str(secret)):
        return VerifyResult(False, reason="token_invalido")
    if challenge is None or challenge == "":
        return VerifyResult(False, reason="challenge_ausente")
    return VerifyResult(True, challenge=str(challenge))


def verify_post_signature(body: bytes, signature: str | None, *, secret: str | None = None) -> bool:
    """Verifica la firma del POST sobre el cuerpo **crudo**.

    Sin secreto o sin firma devuelve ``False``. No registra la firma.
    """
    app_secret = settings.whatsapp_app_secret if secret is None else secret
    return verify_signature(app_secret, body, signature)


def body_too_large(body: bytes) -> bool:
    """True si el cuerpo supera ``whatsapp_max_body_bytes``."""
    return len(body) > max(1, int(settings.whatsapp_max_body_bytes))


def content_type_ok(content_type: str | None) -> bool:
    """Acepta solo ``application/json`` (con parametros opcionales)."""
    if not content_type:
        return False
    return content_type.split(";", 1)[0].strip().lower() == "application/json"


__all__ = [
    "VerifyResult",
    "body_too_large",
    "content_type_ok",
    "verify_post_signature",
    "verify_subscription",
]
