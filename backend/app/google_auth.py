"""Google Sign-In: verificacion de ID tokens sin dependencias nuevas (M101).

Que hace y que no
-----------------
Verifica un *ID token* de Google (un JWT firmado con RS256) y devuelve sus
claims si y solo si la firma y los reclamos son validos. No pide el
``access_token``, no llama a ninguna API de Google en nombre del usuario y no
guarda nada: el flujo de sesion lo decide ``main``.

Por que no se usa una libreria
------------------------------
El proyecto evita sumar dependencias de criptografia para una sola ruta. La
verificacion RS256 se hace con la biblioteca estandar: se lee la clave publica
del JWKS de Google (``n``/``e``) y se comprueba la firma PKCS#1 v1.5 con
``pow(sig, e, n)``, que es exactamente la operacion de verificacion RSA. El
unico cripto propio es el DigestInfo de SHA-256, que es un prefijo constante.

Reglas fail-closed
------------------
* Sin clave que corresponda al ``kid`` del token, se rechaza. Nunca se acepta un
  token sin firma ni uno firmado con ``alg`` distinto de ``RS256`` (asi se
  descarta el ataque clasico ``alg=none``/``HS256`` con la clave publica).
* Se exige ``aud`` igual al client id, ``iss`` de Google y ``exp``/``iat``
  dentro de ventana. Cualquier desviacion es un error, no una advertencia.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import threading
import time
import urllib.error  # noqa: F401 — usado por el except de la descarga
import urllib.parse
import urllib.request
from typing import Any

from .config import settings

logger = logging.getLogger(__name__)

#: Emisores validos de un ID token de Google. Google usa ambas formas.
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")

#: Margen de reloj tolerado, en segundos, al comprobar ``exp``/``iat``.
_CLOCK_SKEW = 120.0

#: Cuanto se reutiliza el JWKS descargado antes de volver a pedirlo.
_JWKS_TTL_SECONDS = 3600.0

#: Prefijo DER de ``DigestInfo`` para SHA-256, usado en la verificacion PKCS#1.
_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")

_jwks_lock = threading.Lock()
_jwks_cache: dict[str, Any] = {"keys": {}, "fetched_at": 0.0}


class GoogleAuthError(Exception):
    """Un token no verificable. ``code`` es estable; ``message`` es para la UI."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


# --------------------------------------------------------------------------- #
# base64url y conversion de enteros
# --------------------------------------------------------------------------- #
def _b64url_decode(segment: str) -> bytes:
    """Decodifica un segmento base64url sin relleno (como manda el JWT)."""
    pad = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(segment + pad)
    except (ValueError, TypeError) as exc:
        raise GoogleAuthError("token_malformado", "El token de Google no es valido.") from exc


def _b64url_uint(segment: str) -> int:
    """Convierte un segmento base64url en entero (los campos ``n`` y ``e``)."""
    raw = _b64url_decode(segment)
    return int.from_bytes(raw, "big")


def _int_to_bytes(value: int) -> bytes:
    """Entero a bytes big-endian con la longitud minima, sin ceros a la izquierda."""
    if value == 0:
        return b"\x00"
    return value.to_bytes((value.bit_length() + 7) // 8, "big")


# --------------------------------------------------------------------------- #
# Verificacion RSA PKCS#1 v1.5 con SHA-256
# --------------------------------------------------------------------------- #
def _rsa_sha256_verify(*, message: bytes, signature: bytes, n: int, e: int) -> bool:
    """Comprueba una firma RS256 usando solo aritmetica entera.

    ``pow(sig, e, n)`` es la operacion publica de verificacion RSA. Se compara
    el bloque descifrado con la estructura EMSA-PKCS1-v1_5 esperada: relleno
    ``0x00 0x01 0xFF... 0x00`` seguido del ``DigestInfo`` de SHA-256 y el hash.
    """
    k = (n.bit_length() + 7) // 8
    if len(signature) != k:
        return False
    s = int.from_bytes(signature, "big")
    if s >= n:
        return False
    block = _int_to_bytes(pow(s, e, n))
    # ``pow`` puede devolver un bloque mas corto si el byte alto es cero: se
    # rellena a ``k`` por la izquierda, que es como se forma el bloque original.
    if len(block) < k:
        block = b"\x00" * (k - len(block)) + block

    digest = hashlib.sha256(message).digest()
    tail = _SHA256_DIGEST_INFO + digest
    # El bloque es 0x00 || 0x01 || PS(0xFF...) || 0x00 || tail. ``PS`` debe tener
    # al menos 8 bytes, asi que el bloque no puede ser mas corto que esto.
    if len(block) < len(tail) + 11:
        return False
    if block[0] != 0x00 or block[1] != 0x01:
        return False
    sep = len(block) - len(tail) - 1
    if block[sep] != 0x00:
        return False
    if block[2:sep] != b"\xff" * (sep - 2):
        return False
    return block[-len(tail):] == tail


# --------------------------------------------------------------------------- #
# Descarga del JWKS
# --------------------------------------------------------------------------- #
def _fetch_jwks(uri: str, *, force: bool = False) -> dict[str, dict]:
    """Descarga y cachea el JWKS. Devuelve ``{kid: jwk}``.

    Se cachea en proceso con un TTL. Un fallo de red no borra la copia anterior:
    seguir verificando con las claves ya conocidas es mejor que rechazar a todo
    el mundo porque el endpoint tuvo un hipo.
    """
    now = time.monotonic()
    with _jwks_lock:
        fresh = (now - float(_jwks_cache["fetched_at"])) < _JWKS_TTL_SECONDS
        if _jwks_cache["keys"] and fresh and not force:
            return dict(_jwks_cache["keys"])

    request = urllib.request.Request(uri, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # nosec B310
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        with _jwks_lock:
            cached = dict(_jwks_cache["keys"])
        if cached:
            logger.warning("No se pudo refrescar el JWKS de Google: %s", exc)
            return cached
        raise GoogleAuthError(
            "jwks_no_disponible",
            "No se pudo comprobar el acceso con Google en este momento.",
            status_code=503,
        ) from exc

    keys = {
        str(key.get("kid", "")): key
        for key in payload.get("keys", [])
        if key.get("kty") == "RSA" and key.get("kid")
    }
    if keys:
        with _jwks_lock:
            _jwks_cache["keys"] = keys
            _jwks_cache["fetched_at"] = time.monotonic()
    return keys


def reset_jwks_cache() -> None:
    """Vacia la cache del JWKS. Solo para pruebas."""
    with _jwks_lock:
        _jwks_cache["keys"] = {}
        _jwks_cache["fetched_at"] = 0.0


def exchange_code(
    *,
    code: str,
    redirect_uri: str,
    code_verifier: str,
    client_id: str | None = None,
    client_secret: str | None = None,
    token_uri: str | None = None,
    http_post: Any | None = None,
) -> dict[str, Any]:
    """Canjea el ``code`` por un ID token. Devuelve el JSON de Google.

    Es una llamada servidor-a-servidor: el ``client_secret`` y el ``code_verifier``
    nunca viajan al navegador. Se usa PKCE (``code_verifier``), que ata el canje
    al navegador que inicio el flujo y evita que un ``code`` interceptado sirva
    desde otra sesion.

    ``http_post`` permite inyectar un doble en pruebas; en produccion se usa
    ``urllib`` de la biblioteca estandar.
    """
    cid = client_id if client_id is not None else settings.google_client_id
    secret = client_secret if client_secret is not None else settings.google_client_secret
    uri = token_uri or settings.google_token_uri
    if not cid or not secret:
        raise GoogleAuthError(
            "google_deshabilitado",
            "El acceso con Google no esta configurado.",
            status_code=404,
        )
    if not code:
        raise GoogleAuthError("codigo_ausente", "Google no devolvio un codigo de acceso.")

    form = {
        "code": code,
        "client_id": cid,
        "client_secret": secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    body = urllib.parse.urlencode(form).encode("ascii")

    if http_post is not None:
        return http_post(uri, body)

    request = urllib.request.Request(
        uri,
        data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=6) as response:  # nosec B310
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        logger.warning("Google rechazo el canje del codigo: HTTP %s", exc.code)
        raise GoogleAuthError(
            "canje_rechazado",
            "No se pudo completar el acceso con Google.",
        ) from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise GoogleAuthError(
            "canje_no_disponible",
            "No se pudo completar el acceso con Google en este momento.",
            status_code=503,
        ) from exc


# --------------------------------------------------------------------------- #
# Verificacion del ID token
# --------------------------------------------------------------------------- #
def verify_id_token(
    token: str,
    *,
    client_id: str | None = None,
    jwks_uri: str | None = None,
    jwks: dict[str, dict] | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    """Verifica un ID token de Google y devuelve sus claims.

    ``jwks`` permite inyectar un conjunto de claves en pruebas; en produccion se
    omite y se usa el endpoint configurado. Lanza ``GoogleAuthError`` ante
    cualquier duda: no hay camino que devuelva claims de un token no verificado.
    """
    audience = client_id if client_id is not None else settings.google_client_id
    if not audience:
        raise GoogleAuthError(
            "google_deshabilitado",
            "El acceso con Google no esta configurado.",
            status_code=404,
        )
    if not token or not isinstance(token, str):
        raise GoogleAuthError("token_ausente", "Falta el token de Google.")

    parts = token.split(".")
    if len(parts) != 3:
        raise GoogleAuthError("token_malformado", "El token de Google no es valido.")
    header_b64, payload_b64, signature_b64 = parts

    try:
        header = json.loads(_b64url_decode(header_b64))
        payload = json.loads(_b64url_decode(payload_b64))
    except (ValueError, json.JSONDecodeError) as exc:
        raise GoogleAuthError("token_malformado", "El token de Google no es valido.") from exc
    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise GoogleAuthError("token_malformado", "El token de Google no es valido.")

    if str(header.get("alg", "")) != "RS256":
        # Rechazo explicito de ``none`` y de HMAC: es el ataque mas comun.
        raise GoogleAuthError("algoritmo_no_permitido", "El token de Google no es valido.")
    kid = str(header.get("kid", ""))
    if not kid:
        raise GoogleAuthError("token_sin_kid", "El token de Google no es valido.")

    keys = jwks if jwks is not None else _fetch_jwks(jwks_uri or settings.google_jwks_uri)
    jwk = keys.get(kid)
    if jwk is None and jwks is None:
        # El ``kid`` pudo rotar: un unico refresco forzado antes de rendirse.
        keys = _fetch_jwks(jwks_uri or settings.google_jwks_uri, force=True)
        jwk = keys.get(kid)
    if jwk is None:
        raise GoogleAuthError("clave_desconocida", "El token de Google no es valido.")

    try:
        n = _b64url_uint(str(jwk["n"]))
        e = _b64url_uint(str(jwk["e"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise GoogleAuthError("clave_invalida", "El token de Google no es valido.") from exc

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = _b64url_decode(signature_b64)
    if not _rsa_sha256_verify(message=signing_input, signature=signature, n=n, e=e):
        raise GoogleAuthError("firma_invalida", "El token de Google no es valido.")

    current = time.time() if now is None else float(now)
    if str(payload.get("iss", "")) not in GOOGLE_ISSUERS:
        raise GoogleAuthError("emisor_invalido", "El token de Google no es valido.")
    aud = payload.get("aud")
    if isinstance(aud, list):
        if audience not in [str(a) for a in aud]:
            raise GoogleAuthError("audiencia_invalida", "El token de Google no es valido.")
    elif str(aud or "") != audience:
        raise GoogleAuthError("audiencia_invalida", "El token de Google no es valido.")

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or current > float(exp) + _CLOCK_SKEW:
        raise GoogleAuthError("token_caducado", "El acceso con Google ha caducado.")
    iat = payload.get("iat")
    if isinstance(iat, (int, float)) and float(iat) > current + _CLOCK_SKEW:
        raise GoogleAuthError("token_futuro", "El token de Google no es valido.")

    if not str(payload.get("sub", "")):
        raise GoogleAuthError("sin_sujeto", "El token de Google no identifica una cuenta.")
    return payload


def claims_identity(claims: dict[str, Any]) -> dict[str, str]:
    """Extrae lo unico que se guarda del proveedor: ``sub``, email y nombre.

    El email se normaliza a minusculas y solo se acepta si Google lo marca como
    verificado (``email_verified``). Un email no verificado no sirve para
    vincular cuentas: cualquiera podria reclamar la direccion de otro.
    """
    email = str(claims.get("email", "") or "").strip().lower()
    verified = claims.get("email_verified")
    if isinstance(verified, str):
        verified = verified.strip().lower() in {"1", "true", "yes"}
    if email and not verified:
        email = ""
    return {
        "sub": str(claims.get("sub", "") or ""),
        "email": email,
        "name": str(claims.get("name", "") or "").strip(),
        "picture": str(claims.get("picture", "") or "").strip(),
    }


__all__ = [
    "GOOGLE_ISSUERS",
    "GoogleAuthError",
    "claims_identity",
    "exchange_code",
    "reset_jwks_cache",
    "verify_id_token",
]
