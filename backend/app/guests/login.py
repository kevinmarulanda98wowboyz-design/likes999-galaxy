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

    payload = (
        f"open_id={open_id}|open_id_type={open_id_type}|"
        f"login_token={login_token}|{PLATFORM_MARKER}={platform_type or PLATFORM_VALUE}"
    ).encode("utf-8")

    try:
        from app.guests.proto import login_pb2

        req = login_pb2.LoginReq(
            open_id=str(open_id),
            open_id_type=str(open_id_type),
            login_token=str(login_token),
            orign_platform_type=str(platform_type or PLATFORM_VALUE),
        )
        raw = req.SerializeToString()
        if raw:
            payload = raw
    except Exception:
        pass

    # ``cuerpo: cifrado``: protobuf -> PKCS7 -> AES-CBC, igual que el like.
    return cipher.encrypt_cbc(payload, key, iv)


def parse_login_response(raw: bytes) -> LoginSession:
    if not raw:
        raise LoginAuthError("Respuesta vacía de MajorLogin")
    if raw[:9] == b"SignError":
        raise LoginSignError(raw.decode("ascii", "replace"))
    try:
        from app.guests.proto import login_pb2

        res = login_pb2.LoginRes()
        res.ParseFromString(raw)
        token = getattr(res, "token", "") or getattr(res, "access_token", "")
        server_url = getattr(res, "server_url", "") or getattr(res, "base_url", "")
        if token:
            return LoginSession(token=str(token), server_url=str(server_url))
    except Exception:
        pass

    text = raw.decode("utf-8", errors="ignore").strip()
    if not text:
        raise LoginAuthError("Token ausente en respuesta de MajorLogin")
    return LoginSession(token=text, server_url="")
