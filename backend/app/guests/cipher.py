"""T-40 — cifrado del like: protobuf → PKCS7 → AES-CBC.

El like de Free Fire no es JSON: se arma un mensaje protobuf
(``CSLikeProfileReq``), se le aplica relleno PKCS7 y se cifra en AES-CBC.
Enviar una plantilla JSON solo consigue un 4xx que quema al invitado.

* El perfil (``GetPlayerPersonalShow``) sigue usando ``GARENA_MAIN_KEY`` /
  ``GARENA_MAIN_IV``. Desde 1.135.5 (OB56) ``LikeProfile`` usa la clave del
  cliente de login (``4>!?DMF*4U+:T$.4`` / ``tru1*eN!tIC.b}j~``); con la clave
  anterior el servidor responde 500.
* ``GARENA_LIKE_KEY`` / ``GARENA_LIKE_IV`` (hex) permiten sobrescribirla sin
  tocar código; una sobrescritura inválida falla cerrado con
  :class:`CipherNotConfigured`.
* El mensaje verificado sólo lleva ``target_id`` (int64, campo 1) y
  ``target_region`` (string, campo 2). Los campos extra (``count``,
  ``timestamp``) hacen que el servidor devuelva 200 sin acreditar el like.
"""

from __future__ import annotations

import datetime as dt
import os

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .proto.like_profile_pb2 import LikeProfile

BLOCK_SIZE = 16
KEY_ENV = "GARENA_MAIN_KEY"
IV_ENV = "GARENA_MAIN_IV"
LIKE_KEY_ENV = "GARENA_LIKE_KEY"
LIKE_IV_ENV = "GARENA_LIKE_IV"
VALID_KEY_SIZES = (16, 24, 32)
#: Clave/IV del cliente de login, usadas por LikeProfile desde 1.135.5.
DEFAULT_LIKE_KEY = b"4>!?DMF*4U+:T$.4"
DEFAULT_LIKE_IV = b"tru1*eN!tIC.b}j~"


class CipherNotConfigured(RuntimeError):
    """Falta la clave/IV o no tiene la longitud correcta."""

    code = "cipher_sin_clave"

    def __init__(self, message: str = "cipher_sin_clave"):
        super().__init__(message)
        self.message = message


def _read_hex(name: str) -> bytes | None:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        return bytes.fromhex(raw)
    except ValueError:
        return None


def main_key() -> bytes | None:
    key = _read_hex(KEY_ENV)
    if key is None or len(key) not in VALID_KEY_SIZES:
        return None
    return key


def main_iv() -> bytes | None:
    iv = _read_hex(IV_ENV)
    if iv is None or len(iv) != BLOCK_SIZE:
        return None
    return iv


def like_key() -> bytes | None:
    """Clave de LikeProfile: override hex o la del cliente de login."""
    override = os.environ.get(LIKE_KEY_ENV, "").strip()
    if override:
        key = _read_hex(LIKE_KEY_ENV)
        return key if key is not None and len(key) in VALID_KEY_SIZES else None
    return DEFAULT_LIKE_KEY


def like_iv() -> bytes | None:
    override = os.environ.get(LIKE_IV_ENV, "").strip()
    if override:
        iv = _read_hex(LIKE_IV_ENV)
        return iv if iv is not None and len(iv) == BLOCK_SIZE else None
    return DEFAULT_LIKE_IV


def configured() -> bool:
    return main_key() is not None and main_iv() is not None


def like_configured() -> bool:
    return like_key() is not None and like_iv() is not None


def pkcs7_pad(data: bytes, block_size: int = BLOCK_SIZE) -> bytes:
    missing = block_size - (len(data) % block_size)
    return data + bytes([missing]) * missing


def pkcs7_unpad(data: bytes, block_size: int = BLOCK_SIZE) -> bytes:
    if not data or len(data) % block_size:
        raise ValueError("bloque invalido")
    missing = data[-1]
    if not 1 <= missing <= block_size or data[-missing:] != bytes([missing]) * missing:
        raise ValueError("relleno PKCS7 invalido")
    return data[:-missing]


def _check(key: bytes, iv: bytes) -> None:
    if len(key) not in VALID_KEY_SIZES:
        raise CipherNotConfigured("cipher_sin_clave: longitud de MAIN_KEY")
    if len(iv) != BLOCK_SIZE:
        raise CipherNotConfigured("cipher_sin_clave: longitud de MAIN_IV")


def encrypt_cbc(plaintext: bytes, key: bytes, iv: bytes) -> bytes:
    _check(key, iv)
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    return encryptor.update(pkcs7_pad(plaintext)) + encryptor.finalize()


def decrypt_cbc(ciphertext: bytes, key: bytes, iv: bytes) -> bytes:
    _check(key, iv)
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    return pkcs7_unpad(decryptor.update(ciphertext) + decryptor.finalize())


def encrypt(plaintext: bytes) -> bytes:
    """Cifra con la clave/IV del entorno (falla cerrado si faltan)."""
    key, iv = main_key(), main_iv()
    if key is None or iv is None:
        raise CipherNotConfigured()
    return encrypt_cbc(plaintext, key, iv)


def build_message(
    target_uid: str,
    region: str,
    *,
    count: int = 1,
    now: dt.datetime | None = None,
) -> bytes:
    """Mensaje ``CSLikeProfileReq`` con sólo ``target_id`` y ``target_region``.

    ``count`` y ``now`` se aceptan por compatibilidad de la API pero no se
    serializan: el servidor 1.135.5 devuelve 200 e ignora el like si el mensaje
    lleva campos extra.
    """
    uid = str(target_uid or "").strip()
    reg = str(region or "").strip().upper()
    if not uid or not reg:
        raise ValueError("uid y region son obligatorios")
    if int(count) < 1:
        raise ValueError("count debe ser >= 1")
    return LikeProfile(uid=int(uid), region=reg).SerializeToString()


def like_payload(
    target_uid: str,
    region: str,
    *,
    count: int = 1,
    now: dt.datetime | None = None,
    key: bytes | None = None,
    iv: bytes | None = None,
) -> bytes:
    """Bytes cifrados listos para el cuerpo de ``like``. Fail-closed."""
    use_key = key if key is not None else like_key()
    use_iv = iv if iv is not None else like_iv()
    if use_key is None or use_iv is None:
        raise CipherNotConfigured()
    plaintext = build_message(target_uid, region, count=count, now=now)
    return encrypt_cbc(plaintext, use_key, use_iv)


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def profile_payload(
    uid: str,
    *,
    key: bytes | None = None,
    iv: bytes | None = None,
) -> bytes:
    """Bytes cifrados para ``GetPlayerPersonalShow`` (1=uid, 2=7, 3=1)."""
    use_key = key if key is not None else main_key()
    use_iv = iv if iv is not None else main_iv()
    if use_key is None or use_iv is None:
        raise CipherNotConfigured()
    target = int(str(uid).strip())
    plaintext = b"".join(
        (
            _varint((1 << 3) | 0) + _varint(target),
            _varint((2 << 3) | 0) + _varint(7),
            _varint((3 << 3) | 0) + _varint(1),
        )
    )
    return encrypt_cbc(plaintext, use_key, use_iv)


__all__ = [
    "CipherNotConfigured",
    "build_message",
    "configured",
    "decrypt_cbc",
    "encrypt_cbc",
    "like_configured",
    "like_iv",
    "like_key",
    "like_payload",
    "main_iv",
    "main_key",
    "pkcs7_pad",
    "pkcs7_unpad",
    "profile_payload",
]
