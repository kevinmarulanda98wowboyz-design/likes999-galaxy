from __future__ import annotations

from dataclasses import dataclass

KEY_ENV = "GARENA_MAIN_KEY"
IV_ENV = "GARENA_MAIN_IV"
PLATFORM_MARKER = "orign_platform_type"
PLATFORM_VALUE = "4"


class LoginError(Exception):
    """Error base del flujo MajorLogin."""


class LoginConfigError(LoginError):
    """Configuración o endpoint faltante/pendiente."""


class LoginAuthError(LoginError):
    """Credenciales o autenticación rechazadas."""


class LoginTransientError(LoginError):
    """Error transitorio de red o servidor."""


class LoginSignError(LoginTransientError):
    """Error de firma o versión (host-wide); no debe quemar la cuenta guest."""


@dataclass
class LoginSession:
    token: str
    server_url: str = ""
    account_id: str = ""
    lock_region: str = ""


def _varint(value: int) -> bytes:
    value = int(value)
    out = bytearray()
    while value > 0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _field_bytes(field: int, value: str) -> bytes:
    data = str(value).encode("utf-8")
    return _varint((field << 3) | 2) + _varint(len(data)) + data


def encode_login_payload(
    open_id: str,
    login_token: str,
    open_id_type: str = PLATFORM_VALUE,
    platform_type: str | None = None,
) -> bytes:
    """Wire exacto de MajorLogin: campos 22, 23, 29, 77 y 99."""
    platform = str(platform_type or PLATFORM_VALUE)
    return b"".join(
        [
            _field_bytes(22, open_id),
            _field_bytes(23, open_id_type),
            _field_bytes(29, login_token),
            _field_bytes(77, platform),
            _field_bytes(99, platform),
        ]
    )


def build_login_request(
    open_id: str,
    login_token: str,
    open_id_type: str = PLATFORM_VALUE,
    platform_type: str | None = None,
) -> bytes:
    from . import cipher

    key = cipher.main_key()
    iv = cipher.main_iv()
    if key is None or iv is None:
        raise LoginConfigError(
            f"Faltan {KEY_ENV}/{IV_ENV} o tienen longitud invalida"
        )
    payload = encode_login_payload(open_id, login_token, open_id_type, platform_type)
    # ``cuerpo: cifrado``: protobuf -> PKCS7 -> AES-CBC, igual que el like.
    return cipher.encrypt_cbc(payload, key, iv)


def _is_jwt(value: str) -> bool:
    return bool(value) and len(value) > 40 and value[:3] == "eyJ"


def parse_login_response(raw: bytes) -> LoginSession:
    if not raw:
        raise LoginAuthError("Respuesta vacía de MajorLogin")
    if raw[:9] == b"SignError":
        raise LoginSignError(raw.decode("ascii", "replace"))

    from app.guests.proto import login_pb2

    # La respuesta real llega enmarcada: se prueba el mensaje directo y
    # desplazamientos pequeños hasta hallar el JWT (campo 8, prefijo ``eyJ``).
    for offset in range(0, min(len(raw), 512) + 1):
        res = login_pb2.LoginRes()
        try:
            res.ParseFromString(raw[offset:])
        except Exception:
            continue
        if _is_jwt(res.token):
            account_id = ""
            try:
                from app.guests.register import decode_fields

                ids = decode_fields(raw[offset:]).get(1)
                if ids and isinstance(ids[0], int):
                    account_id = str(ids[0])
            except Exception:
                account_id = ""
            return LoginSession(
                token=str(res.token),
                server_url=str(res.server_url),
                account_id=account_id,
                lock_region=str(res.lock_region),
            )

    text = raw.decode("utf-8", errors="ignore").strip()
    raise LoginAuthError(f"Respuesta sin JWT de MajorLogin: {text[:60]}")
