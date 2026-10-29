"""M66 — Firma del webhook (HMAC-SHA256) e idempotencia de eventos.

Firma
-----
Meta firma el cuerpo **crudo** con ``X-Hub-Signature-256: sha256=<hex>`` usando
el secreto de la aplicacion. La verificacion debe hacerse sobre los bytes
originales, sin reserializar el JSON: reserializar cambia el orden o el espaciado
y rompe la firma (o, peor, permite que dos representaciones distintas del mismo
objeto pasen la comprobacion). Se compara con ``hmac.compare_digest``.

Sin secreto configurado, **toda** firma se rechaza: no hay modo "abierto".
"""

from __future__ import annotations

import hashlib
import hmac

#: Nombre de la cabecera de firma de Meta.
SIGNATURE_HEADER = "x-hub-signature-256"


def compute_signature(secret: str, body: bytes) -> str:
    """Devuelve ``sha256=<hex>`` para ``body`` con ``secret``."""
    mac = hmac.new(secret.encode("utf-8"), body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def verify_signature(secret: str, body: bytes, signature: str | None) -> bool:
    """True si ``signature`` es valida para ``body`` y ``secret``.

    Falla de forma segura: sin secreto o sin firma devuelve ``False``. La
    comparacion es en tiempo constante y nunca registra la firma recibida.
    """
    if not secret or not signature:
        return False
    expected = compute_signature(secret, body)
    return hmac.compare_digest(expected, signature.strip())


__all__ = ["SIGNATURE_HEADER", "compute_signature", "verify_signature"]
