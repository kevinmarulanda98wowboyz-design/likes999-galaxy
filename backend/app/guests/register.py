"""MajorRegister: crea la cuenta de juego de un guest OAuth (wire OB55)."""

from __future__ import annotations

from . import version
from .device_blob import OB55_DEVICE_BLOB_HEX, randomize

#: Stream de XOR que el cliente aplica al open_id en el campo 14.
_XOR_STREAM = bytes(
    [
        0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37, 0x30, 0x30, 0x30, 0x30,
        0x30, 0x32, 0x30, 0x31, 0x37, 0x30, 0x30, 0x30, 0x30, 0x30, 0x32,
        0x30, 0x31, 0x37, 0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30,
    ]
)

REGISTER_USER_AGENT = version.UA_REGISTER


def xor_open_id(open_id: str) -> bytes:
    source = open_id.encode("utf-8")
    return bytes(b ^ _XOR_STREAM[i % len(_XOR_STREAM)] for i, b in enumerate(source))


def _varint(value: int) -> bytes:
    value = int(value)
    out = bytearray()
    while value > 0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _read_varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = result = 0
    while i < len(buf):
        byte = buf[i]
        i += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, i
        shift += 7
        if shift > 63:
            raise ValueError("varint demasiado largo")
    raise ValueError("varint truncado")


def decode_fields(buf: bytes) -> dict[int, list[int | bytes]]:
    fields: dict[int, list[int | bytes]] = {}
    i = 0
    while i < len(buf):
        tag, i = _read_varint(buf, i)
        field, wire = tag >> 3, tag & 7
        if field == 0:
            raise ValueError("campo 0 invalido")
        if wire == 0:
            value, i = _read_varint(buf, i)
        elif wire == 2:
            length, i = _read_varint(buf, i)
            if i + length > len(buf):
                raise ValueError("campo truncado")
            value = buf[i : i + length]
            i += length
        elif wire == 5:
            value = buf[i : i + 4]
            i += 4
        elif wire == 1:
            value = buf[i : i + 8]
            i += 8
        else:
            raise ValueError(f"wire type no soportado: {wire}")
        fields.setdefault(field, []).append(value)
    return fields


def decode_likes(raw: bytes) -> int | None:
    """Extrae ``likes`` del perfil: campo 21 de la info basica (campo 1)."""
    if not raw:
        return None
    for offset in range(0, min(len(raw), 160)):
        try:
            fields = decode_fields(raw[offset:])
        except ValueError:
            continue
        basic = fields.get(1)
        if not basic or not isinstance(basic[0], (bytes, bytearray)):
            continue
        try:
            inner = decode_fields(bytes(basic[0]))
        except ValueError:
            continue
        likes = inner.get(21)
        if likes and isinstance(likes[0], int):
            return int(likes[0])
    return None


def _basic_info(raw: bytes) -> dict[int, list[int | bytes]] | None:
    if not raw:
        return None
    for offset in range(0, min(len(raw), 160)):
        try:
            fields = decode_fields(raw[offset:])
        except ValueError:
            continue
        basic = fields.get(1)
        if not basic or not isinstance(basic[0], (bytes, bytearray)):
            continue
        try:
            return decode_fields(bytes(basic[0]))
        except ValueError:
            continue
    return None


def decode_level(raw: bytes) -> int | None:
    """Nivel de la cuenta: campo 6 de la info basica (campo 1)."""
    inner = _basic_info(raw)
    level = inner.get(6) if inner else None
    if level and isinstance(level[0], int):
        return int(level[0])
    return None


def decode_region(raw: bytes) -> str:
    """Region declarada en el perfil: campo 5 de la info basica."""
    inner = _basic_info(raw)
    region = inner.get(5) if inner else None
    if region and isinstance(region[0], (bytes, bytearray)):
        return bytes(region[0]).decode("utf-8", "ignore").upper()
    return ""


def encode_fields(fields: dict[int, list[int | bytes]]) -> bytes:
    out = bytearray()
    for field in sorted(fields):
        for value in fields[field]:
            if isinstance(value, int):
                out += _varint((field << 3) | 0)
                out += _varint(value)
            else:
                data = value.encode("utf-8") if isinstance(value, str) else value
                out += _varint((field << 3) | 2)
                out += _varint(len(data))
                out += data
    return bytes(out)


def build_register_payload(
    *,
    open_id: str,
    access_token: str,
    nickname: str,
    region: str,
    ip: str = "",
    seed: str | None = None,
    device_blob_hex: str = OB55_DEVICE_BLOB_HEX,
) -> bytes:
    """Payload de MajorRegister: huella OB55 + overrides del guest."""
    fields = decode_fields(bytes.fromhex(device_blob_hex))
    randomize(fields, seed)
    fields[1] = [nickname.encode("utf-8")]
    fields[2] = [access_token.encode("utf-8")]
    fields[3] = [open_id.encode("utf-8")]
    fields[5] = [102000007]
    fields[6] = [4]
    fields[7] = [1]
    fields[13] = [1]
    fields[14] = [xor_open_id(open_id)]
    fields[15] = [region.encode("utf-8")]
    fields[16] = [1]
    fields[20] = [ip.encode("utf-8")]
    fields[22] = [open_id.encode("utf-8")]
    fields[23] = [b"4"]
    fields[29] = [access_token.encode("utf-8")]
    fields[99] = [b"4"]
    return encode_fields(fields)
