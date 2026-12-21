from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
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

    def __init__(
        self,
        message: str,
        status: int | None = None,
        body: bytes = b"",
    ) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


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
    *,
    include_platform_marker: bool = True,
) -> bytes:
    """Wire de MajorLogin: 22/23/29/99 y, en variantes viejas, 77."""
    platform = str(platform_type or PLATFORM_VALUE)
    fields = [
        _field_bytes(22, open_id),
        _field_bytes(23, open_id_type),
        _field_bytes(29, login_token),
    ]
    if include_platform_marker:
        fields.append(_field_bytes(77, platform))
    fields.append(_field_bytes(99, platform))
    return b"".join(fields)


#: Claves del cliente de juego (ffapis settings.json). No son las del like.
LOGIN_KEY = b"4>!?DMF*4U+:T$.4"
LOGIN_IV = b"tru1*eN!tIC.b}j~"
CLASSIC_RELEASES = ("OB56",)

OB56_RELEASE = "OB56"
OB56_UA = "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"
OB56_VERSION = "1.135.5"
OB56_VERSION_CODE = "2019121489"
OB56_UNITY = "2018.4.12f1"
OB56_HOST = "https://loginbp.ppmainecoonghj.com"
OB56_HOSTS = {
    "SAC": "https://loginbp.ppmainecoonghj.com",
    "BR": "https://loginbp.ppmainecoonghj.com",
    "US": "https://loginbp.ppmainecoonghj.com",
    "NA": "https://loginbp.ppmainecoonghj.com",
    "IND": "https://loginbp.ppmainecoonghj.com",
    "BD": "https://loginbp.ppmainecoonghj.com",
    "ME": "https://loginbp.ppmainecoonghj.com",
    "PK": "https://loginbp.ppmainecoonghj.com",
    "SG": "https://loginbp.ppmainecoonghj.com",
    "ID": "https://loginbp.ppmainecoonghj.com",
}
OB56_VERSION_URL = "https://version.common.redflamenco.com/live/ver.php"
OB56_SIGNS = {
    "US": "1.9346773058e02f4a",
    "NA": "1.9346773058e02f4a",
    "SAC": "1.d0f201b305dd516a",
    "BR": "1.d0f201b305dd516a",
    "IND": "1.763c4ba554933976",
    "BD": "1.ca0297f5195a4bdf",
    "ME": "1.414b928132d7753c",
    "PK": "1.414b928132d7753c",
    "SG": "1.f03abb0051baf3c6",
    "ID": "1.f03abb0051baf3c6",
}
#: Fallback previo al contrato ``ver.php``. Se mantiene solo para no romper
#: llamadas sin red; el camino normal calcula el campo 106 con BuildRaw.
LEGACY_OB56_RAW = (
    "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|"
    "https://core-bs.ggpolarbear.com/live/ABHotUpdates/|"
    "a4332cb1c1a84e51dd77441e4856ed5a"
)
#: Blobs del payload completo de OB56 (campo 94, 102 y 108). Sin el 108 el
#: MajorLogin moderno responde 500/65 B aunque las cabeceras sean correctas.
OB56_FIELD_94 = 'KqsHTxjjxJTS9ml08fKQDCGGZf06jWKVH1l3NSHmJs/hAlpvCF1xU14o24ppqR9YzJfjZqI36HE8GhDOFaLWBF/dSc0='
OB56_FIELD_102 = bytes.fromhex('44504c4e040f5e0332')
OB56_FIELD_108 = bytes.fromhex('47475245010101006a020000938d95b3b9f60ae3573c4ef2b96a54166a5d')
#: IPs públicas de cada región. El servidor usa el campo 20 para geolocalizar
#: la sesión; enviar la IP del VPS con una cuenta SAC/BD hace saltar la
#: protección de MajorLogin.
OB56_REGIONAL_IPS = {
    "US": ("8.8.8.8", "1.1.1.1"),
    "NA": ("8.8.8.8", "1.1.1.1"),
    "SAC": ("177.54.144.10", "189.84.0.1", "200.147.0.1"),
    "BR": ("177.54.144.10", "189.84.0.1", "200.147.0.1"),
    "BD": ("103.145.210.140", "103.191.178.178", "103.205.180.12"),
    "IND": ("103.212.144.10", "49.36.128.45", "106.51.72.18"),
    "ME": ("178.130.120.15", "82.167.12.33", "212.100.220.14"),
    "PK": ("110.37.224.15", "182.185.120.25"),
    "SG": ("103.252.112.5", "118.189.15.22", "165.225.112.44"),
    "ID": ("103.10.66.12", "180.252.88.19", "114.124.200.55"),
}


def ob56_host(region: str) -> str:
    return OB56_HOSTS.get(str(region or "US").upper(), OB56_HOST)


def ob56_client_ip(region: str, attempt: int = 0) -> str:
    """IP de la región de la cuenta, no la del host que ejecuta el backend."""
    region = str(region or "US").upper()
    override = os.environ.get(f"LIKES999_GARENA_CLIENT_IP_{region}", "").strip()
    if not override:
        global_override = os.environ.get("LIKES999_GARENA_CLIENT_IP", "").strip()
        if global_override and region in ("US", "NA"):
            override = global_override
    if override:
        return override
    pool = OB56_REGIONAL_IPS.get(region) or OB56_REGIONAL_IPS["US"]
    return pool[attempt % len(pool)]


#: ``VerInfoIntegrity.BuildRaw`` (libil2cpp 0x87132A8) concatena estos cinco
#: valores sin separador. El quinto es ``Md5Hex(s_GameVar)``; ``Md5Hex`` usa
#: MD5 sobre UTF-8 y devuelve cada byte como ``x2`` en minúsculas.
def build_vercfg_field(cdn_url: str, abhotupdate_cdn_url: str, gamevar: str) -> str:
    """Campo 106 que usa el cliente: ``cdn|ABHotUpdates|md5(gamevar)``."""
    gamevar_md5 = hashlib.md5(str(gamevar or "").encode("utf-8")).hexdigest()
    return f"{cdn_url or ''}|{abhotupdate_cdn_url or ''}|{gamevar_md5}"


def build_vercfg_raw(
    cdn_url: str,
    abhotupdate_cdn_url: str,
    gamevar: str,
    vercfg_sign: str,
) -> str:
    """Cadena de ``VerInfoIntegrity.BuildRaw`` (sólo diagnóstico)."""
    gamevar = str(gamevar or "")
    gamevar_md5 = hashlib.md5(gamevar.encode("utf-8")).hexdigest()
    return "".join(
        (
            str(cdn_url or ""),
            str(abhotupdate_cdn_url or ""),
            gamevar,
            str(vercfg_sign or ""),
            gamevar_md5,
        )
    )


_VERCFG_CACHE: dict[str, tuple[float, dict]] = {}
_VERCFG_TTL = 300.0


def fetch_vercfg(
    region: str,
    version: str | None = None,
    *,
    timeout: float = 10.0,
) -> dict | None:
    """GET libre a ``ver.php``; devuelve el contrato que consume MajorLogin.

    Un fallo de red no cambia el flujo: el llamador conserva el fallback. La
    respuesta se cachea por región y versión para no repetir el GET.
    """
    region = str(region or "US").upper()
    version = str(version or OB56_VERSION)
    cache_key = f"{region}:{version}"
    now = time.monotonic()
    cached = _VERCFG_CACHE.get(cache_key)
    if cached and now - cached[0] < _VERCFG_TTL:
        return dict(cached[1])

    query = urllib.parse.urlencode(
        {
            "version": version,
            "lang": "en",
            "device": "android",
            "channel": "android",
            "appstore": "googleplay",
            "region": region,
            "app_id": "100067",
        }
    )
    request = urllib.request.Request(
        f"{OB56_VERSION_URL}?{query}",
        headers={"Accept": "application/json", "User-Agent": "UnityPlayer"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    if not isinstance(data, dict):
        return None
    required = ("cdn_url", "abhotupdate_cdn_url", "gamevar", "vercfg_sign")
    if any(not data.get(key) for key in required):
        return None
    vercfg = {
        "cdn_url": str(data["cdn_url"]),
        "abhotupdate_cdn_url": str(data["abhotupdate_cdn_url"]),
        "gamevar": str(data["gamevar"]),
        "vercfg_sign": str(data["vercfg_sign"]),
        "server_url": str(data.get("server_url") or ""),
        "remote_version": str(data.get("remote_version") or ""),
        "release_version": str(data.get("latest_release_version") or ""),
    }
    _VERCFG_CACHE[cache_key] = (now, vercfg)
    return dict(vercfg)


def _read_varint(data: bytes, index: int) -> tuple[int, int]:
    value = shift = 0
    while index < len(data):
        byte = data[index]
        index += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, index
        shift += 7
    raise ValueError("varint truncado")


def _protobuf_text(raw: bytes) -> str:
    """Extrae un mensaje legible de un protobuf de error (campo LEN)."""
    index = 0
    found: list[str] = []
    try:
        while index < len(raw):
            tag, index = _read_varint(raw, index)
            field, wire = tag >> 3, tag & 7
            if wire == 0:
                _, index = _read_varint(raw, index)
            elif wire == 2:
                length, index = _read_varint(raw, index)
                value = raw[index:index + length]
                index += length
                text = value.decode("utf-8", "replace").strip()
                if field in (1, 2) and len(text) >= 4 and text.isprintable():
                    found.append(text)
            elif wire == 1:
                index += 8
            elif wire == 5:
                index += 4
            else:
                break
    except (IndexError, ValueError):
        return ""
    return found[0][:300] if found else ""


def decrypt_error_body(raw: bytes) -> str:
    """Texto del error de MajorLogin: protobuf plano o AES-CBC del cliente."""
    from . import cipher

    data = bytes(raw or b"").rstrip(b"\r\n")
    if not data:
        return ""
    plain = _protobuf_text(data)
    if plain:
        return plain
    # OB55+ puede devolver 64 bytes opacos antes de un protobuf; no se asume
    # que sea un marco ni que sea AES hasta verificarlo.
    if len(data) > 64:
        framed = _protobuf_text(data[64:])
        if framed:
            return framed
    keys: list[tuple[bytes, bytes]] = [(LOGIN_KEY, LOGIN_IV)]
    main_key, main_iv = cipher.main_key(), cipher.main_iv()
    if main_key and main_iv:
        keys.append((main_key, main_iv))
    variants: list[tuple[bytes, bytes, bytes]] = []
    for key, iv in keys:
        variants.extend(
            [
                (data, key, iv),
                (data, key[::-1], iv[::-1]),
                (data, iv, key) if len(iv) in cipher.VALID_KEY_SIZES else (data, key, iv),
            ]
        )
        if len(data) >= 32:
            variants.append((data[16:], key, data[:16]))
    for payload, use_key, use_iv in variants:
        if len(payload) % cipher.BLOCK_SIZE:
            continue
        try:
            decrypted = cipher.decrypt_cbc(payload, use_key, use_iv)
        except Exception:
            continue
        plain = _protobuf_text(decrypted)
        if plain:
            return plain
        text = decrypted.decode("utf-8", "replace")
        text = "".join(ch if ch.isprintable() else "." for ch in text).strip()
        if len(text) >= 4 and sum(ch.isalpha() for ch in text) >= 3:
            return text[:300]
    return ""


def describe_error_frame(raw: bytes) -> dict[str, str]:
    """Hex/ASCII del cuerpo de error sin descartar ni quitar padding.

    ``MajorLogin`` devuelve 64 bytes + ``\\n``. Si esos 64 bytes fueran
    AES-CBC, esta función lo muestra tal cual; no convierte bytes aleatorios
    en texto ni oculta el padding.
    """
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    data = bytes(raw or b"")[:64]
    out = {"cipher_hex": data.hex(), "plain_hex": "", "plain_ascii": ""}
    if len(data) != 64:
        return out
    try:
        decryptor = Cipher(algorithms.AES(LOGIN_KEY), modes.CBC(LOGIN_IV)).decryptor()
        plain = decryptor.update(data) + decryptor.finalize()
    except Exception:
        return out
    out["plain_hex"] = plain.hex()
    out["plain_ascii"] = "".join(chr(b) if 32 <= b < 127 else "." for b in plain)
    return out


def _field_varint(field: int, value: int) -> bytes:
    return _varint(field << 3) + _varint(int(value))


def _field_bytes_raw(field: int, value: bytes) -> bytes:
    return _varint((field << 3) | 2) + _varint(len(value)) + value


def encode_login_payload_ob56(
    open_id: str,
    login_token: str,
    open_id_type: str | None = None,
    platform_type: str | None = None,
    region: str = "US",
    client_ip: str = "",
    device_id: str = "",
    sign: str | None = None,
    vercfg_raw: str | None = None,
    vercfg_sign: str | None = None,
    client_version: str | None = None,
    client_version_code: str | None = None,
    client_using: str | None = None,
) -> bytes:
    """MajorLogin OB56: el payload mínimo ya no pasa el gate de versión.

    ``vercfg_raw``/``vercfg_sign`` salen de :func:`build_vercfg_raw` y de
    ``ver.php``. ``sign`` se conserva como alias del campo 107.
    """
    platform = str(platform_type or PLATFORM_VALUE)
    platform_int = int(platform) if platform.isdigit() else 4
    open_id_type = str(open_id_type or platform)
    client_version = str(client_version or OB56_VERSION)
    client_version_code = str(client_version_code or OB56_VERSION_CODE)
    area = (region or "US").strip().upper() or "US"
    device = device_id or f"Google|{uuid.uuid4()}"
    ip = client_ip or ob56_client_ip(area)
    # Facebook/Google llevan su plataforma en 5/23/57/88. El invitado usa el
    # hash del cliente que ya está validado contra MajorLogin.
    client_using = str(client_using or "").strip()
    if not (len(client_using) == 32 and all(c in "0123456789abcdef" for c in client_using.lower())):
        client_using = hashlib.md5(device.encode("utf-8")).hexdigest()
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    lib_path = (
        "/data/app/com.dts.freefireth-cXks8_q21Wm61sLpm1Mwkw==/lib/arm64"
    )
    lib_token = (
        "b8e0cd5e295eee42f5860d3c86e483dd|"
        "/data/app/com.dts.freefireth-cXks8_q21Wm61sLpm1Mwkw==/base.apk"
    )
    fields = [
        _field_bytes(3, now),
        _field_bytes(4, "free fire"),
        _field_varint(5, platform_int),
        _field_bytes(7, client_version),
        _field_bytes(8, "Android OS 10 / API-29 (QQ3A.200805.001/135998ea76)"),
        _field_bytes(9, "Handheld"),
        _field_bytes(11, "WIFI"),
        _field_varint(12, 1666),
        _field_varint(13, 750),
        _field_bytes(14, "400"),
        _field_bytes(15, "ARM64 FP ASIMD AES | 2304 | 8"),
        _field_varint(16, 5602),
        _field_bytes(17, "Adreno (TM) 618"),
        _field_bytes(
            18,
            "OpenGL ES 3.2 V@415.0 (GIT@29668c6, I386ada412e, 1599643163) "
            "(Date:09/09/20)",
        ),
        _field_bytes(19, device),
        _field_bytes(20, ip),
        _field_bytes(21, "en"),
        _field_bytes(22, open_id),
        _field_bytes(23, open_id_type),
        _field_bytes(24, "Handheld"),
        _field_bytes(25, "Xiaomi POCO X3"),
        _field_bytes(26, area),
        _field_bytes(29, login_token),
        _field_varint(30, 1),
        _field_bytes(42, "WIFI"),
        _field_bytes(57, client_using),
        _field_varint(60, 107339),
        _field_varint(61, 98183),
        _field_varint(62, 2477),
        _field_varint(63, 673),
        _field_varint(64, 98311),
        _field_varint(65, 107339),
        _field_varint(66, 98311),
        _field_varint(67, 107339),
        _field_varint(70, platform_int),
        _field_varint(73, 2),
        _field_bytes(74, lib_path),
        _field_varint(76, 1),
        _field_bytes(77, lib_token),
        _field_varint(78, 3),
        _field_varint(79, 2),
        _field_bytes(81, "64"),
        _field_bytes(83, client_version_code),
        _field_varint(85, 3),
        _field_bytes(86, "OpenGLES2"),
        _field_varint(87, 4095),
        _field_varint(88, platform_int),
        _field_bytes(90, "Mymensingh"),
        _field_bytes(91, "H"),
        _field_varint(92, 5000),
        _field_bytes(93, "android"),
        _field_varint(95, 111207),
        _field_bytes(94, OB56_FIELD_94),
        _field_bytes(96, '{"cur_rate":[50,30,60,90,120],"support_etc2":false}'),
        _field_varint(97, 1),
        _field_varint(98, 0),
        _field_bytes(99, platform),
        _field_bytes(100, platform),
        _field_varint(104, 25589),
        _field_varint(105, 1),
        _field_bytes(106, vercfg_raw or LEGACY_OB56_RAW),
        _field_bytes(
            107,
            vercfg_sign or sign or OB56_SIGNS.get(area, OB56_SIGNS["US"]),
        ),
    ]
    fields.append(_field_bytes_raw(102, OB56_FIELD_102))
    fields.append(_field_bytes_raw(108, OB56_FIELD_108))
    return b"".join(fields)


def build_login_request(
    open_id: str,
    login_token: str,
    open_id_type: str = PLATFORM_VALUE,
    platform_type: str | None = None,
    *,
    key: bytes | None = None,
    iv: bytes | None = None,
    include_platform_marker: bool = True,
) -> bytes:
    from . import cipher

    key = key or LOGIN_KEY
    iv = iv or LOGIN_IV
    payload = encode_login_payload(
        open_id,
        login_token,
        open_id_type,
        platform_type,
        include_platform_marker=include_platform_marker,
    )
    return cipher.encrypt_cbc(payload, key, iv)


def build_login_request_ob56(
    open_id: str,
    login_token: str,
    open_id_type: str | None = None,
    platform_type: str | None = None,
    region: str = "US",
    client_ip: str = "",
    device_id: str = "",
    sign: str | None = None,
    vercfg_raw: str | None = None,
    vercfg_sign: str | None = None,
    client_version: str | None = None,
    client_version_code: str | None = None,
    client_using: str | None = None,
) -> bytes:
    from . import cipher

    key = LOGIN_KEY
    iv = LOGIN_IV
    payload = encode_login_payload_ob56(
        open_id,
        login_token,
        open_id_type,
        platform_type,
        region=region,
        client_ip=client_ip,
        device_id=device_id,
        sign=sign,
        vercfg_raw=vercfg_raw,
        vercfg_sign=vercfg_sign,
        client_version=client_version,
        client_version_code=client_version_code,
        client_using=client_using,
    )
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
