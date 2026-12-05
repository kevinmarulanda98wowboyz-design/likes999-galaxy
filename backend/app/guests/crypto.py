"""Cifrado de tokens de invitado (AES-256-GCM).

La clave vive **solo** en el entorno (``GUEST_TOKEN_KEY``): base64 o hex de 32
bytes. Sin clave no se importa ni se descifra nada — fail-closed. El blob
guardado es ``v<key_version>:<b64(nonce|ct|tag)>``; la version va tambien en su
columna para poder rotar la clave sin adivinar con cual se cifro cada fila.
"""

from __future__ import annotations

import base64
import binascii
import os
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

AAD = b"griid-guest-token-v1"
NONCE_BYTES = 12
KEY_BYTES = 32


class MissingKeyError(RuntimeError):
    """No hay ``GUEST_TOKEN_KEY`` valida: no se puede cifrar ni descifrar."""


class DecryptError(RuntimeError):
    """El blob no se descifra con la clave/version indicadas."""


def _try_decode(decoder, raw: str) -> bytes | None:
    try:
        return decoder(raw)
    except Exception:
        return None


def _decode_key(raw: str) -> bytes:
    raw = raw.strip()
    decoders = (lambda value: base64.b64decode(value, validate=True), binascii.unhexlify)
    for decoder in decoders:
        candidate = _try_decode(decoder, raw)
        if candidate is not None and len(candidate) == KEY_BYTES:
            return candidate
    raise MissingKeyError(
        "GUEST_TOKEN_KEY debe ser base64 o hex de 32 bytes (AES-256)"
    )


def key() -> bytes:
    raw = os.environ.get("GUEST_TOKEN_KEY", "")
    if not raw.strip():
        raise MissingKeyError("GUEST_TOKEN_KEY no esta definida")
    return _decode_key(raw)


def key_version() -> str:
    return (os.environ.get("GUEST_TOKEN_KEY_VERSION", "1").strip() or "1")[:16]


def encrypt(token: str, *, version: str | None = None) -> tuple[str, str]:
    """Devuelve ``(blob, key_version)``. Un token vacio no se cifra."""
    if not token:
        raise ValueError("token vacio")
    secret = key()
    nonce = secrets.token_bytes(NONCE_BYTES)
    ct = AESGCM(secret).encrypt(nonce, token.encode("utf-8"), AAD)
    ver = version or key_version()
    blob = base64.b64encode(nonce + ct).decode("ascii")
    return f"v{ver}:{blob}", ver


def decrypt(blob: str, *, version: str | None = None) -> str:
    if not blob or ":" not in blob:
        raise DecryptError("blob sin version")
    stored_version, encoded = blob.split(":", 1)
    if version is not None and stored_version != f"v{version}":
        raise DecryptError("key_version no coincide")
    try:
        raw = base64.b64decode(encoded, validate=True)
        nonce, ct = raw[:NONCE_BYTES], raw[NONCE_BYTES:]
        return AESGCM(key()).decrypt(nonce, ct, AAD).decode("utf-8")
    except (InvalidTag, ValueError, binascii.Error) as exc:
        raise DecryptError("no se pudo descifrar con esta clave") from exc


__all__ = [
    "DecryptError",
    "MissingKeyError",
    "decrypt",
    "encrypt",
    "key",
    "key_version",
]
