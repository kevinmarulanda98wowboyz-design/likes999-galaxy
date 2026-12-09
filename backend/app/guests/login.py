"""MajorLogin: canjea un token OAuth por un JWT de sesión."""
from __future__ import annotations

import os
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app.guests.proto import login_pb2

BLOCK = 16
KEY_ENV = "GARENA_MAIN_KEY"
IV_ENV = "GARENA_MAIN_IV"


class LoginError(RuntimeError):
    """Error base de MajorLogin."""


class LoginConfigError(LoginError):
    """Falta configuración local (claves, endpoint o parámetros)."""


class LoginTransientError(LoginError):
    """Fallo temporal: red, 5xx o respuesta ilegible."""


class LoginAuthError(LoginError):
    """El servidor rechazó el token o no devolvió JWT."""


@dataclass(frozen=True)
class LoginResult:
    token: str
    lock_region: str
    server_url: str


def _pkcs7_pad(data: bytes) -> bytes:
    pad_len = BLOCK - (len(data) % BLOCK)
    return data + bytes([pad_len]) * pad_len


def _pkcs7_unpad(data: bytes) -> bytes:
    if not data:
        raise ValueError("cuerpo vacío")
    pad_len = data[-1]
    if not 1 <= pad_len <= BLOCK or len(data) < pad_len:
        raise ValueError("relleno PKCS7 inválido")
    if any(b != pad_len for b in data[-pad_len:]):
        raise ValueError("bytes de relleno PKCS7 inconsistentes")
    return data[:-pad_len]


def _keys() -> tuple[bytes, bytes]:
    key = os.environ.get(KEY_ENV, "").strip()
    iv = os.environ.get(IV_ENV, "").strip()
    if len(key) != 32 or len(iv) != 32:
        raise LoginConfigError(
            f"{KEY_ENV}/{IV_ENV} deben tener 32 hex (16 bytes); "
            f"recibido key={len(key)} iv={len(iv)}"
        )
    try:
        return bytes.fromhex(key), bytes.fromhex(iv)
    except ValueError as exc:
        raise LoginConfigError(f"{KEY_ENV}/{IV_ENV} con formato hex inválido") from exc


def encrypt(data: bytes) -> bytes:
    key, iv = _keys()
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return enc.update(_pkcs7_pad(data)) + enc.finalize()


def decrypt(data: bytes) -> bytes:
    key, iv = _keys()
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    return _pkcs7_unpad(dec.update(data) + dec.finalize())


def build_login_request(
    *,
    open_id: str,
    login_token: str,
    open_id_type: str = "4",
    platform_type: str = "4",
) -> bytes:
    """Serializa LoginReq y cifra con AES-128-CBC + PKCS7."""
    oid = str(open_id or "").strip()
    tok = str(login_token or "").strip()
    if not oid or not tok:
        raise LoginConfigError("open_id y login_token son obligatorios")
    req = login_pb2.LoginReq()
    req.open_id = oid
    req.open_id_type = str(open_id_type or "4").strip()
    req.login_token = tok
    req.orign_platform_type = str(platform_type or "4").strip()
    return encrypt(req.SerializeToString())


def parse_login_response(raw: bytes) -> LoginResult:
    """Descifra y decodifica LoginRes."""
    if not raw:
        raise LoginTransientError("MajorLogin devolvió cuerpo vacío")
    try:
        plain = decrypt(raw)
    except LoginConfigError:
        raise
    except Exception as exc:
        raise LoginTransientError(f"respuesta MajorLogin no descifrable: {exc}") from exc

    res = login_pb2.LoginRes()
    try:
        res.ParseFromString(plain)
    except Exception as exc:
        raise LoginTransientError(f"protobuf LoginRes inválido: {exc}") from exc

    token = (res.token or "").strip()
    if not token:
        raise LoginAuthError("MajorLogin respondió sin token JWT")
    return LoginResult(
        token=token,
        lock_region=(res.lock_region or "").strip(),
        server_url=(res.server_url or "").strip().rstrip("/"),
    )
