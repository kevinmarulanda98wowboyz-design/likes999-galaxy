"""Guest-protocol wire-format analysis (M56).

A **pure-stdlib** reader for the protobuf wire format used by the public guest
repositories audited in M56. It exists to *independently* parse and re-encode the
observed schemas without importing the third-party ``protobuf`` package or the
audited projects' generated ``_pb2`` modules.

It is analysis only. It contains **no** network code, **no** credentials, and it
cannot perform a like: it never opens a socket and never contacts Free Fire,
Garena or any provider. Encoding a request here proves nothing about a server
accepting it — that distinction is the whole point of the M56 report.

Schemas observed from the audited repositories (field numbers, types), decoded
locally from their ``FileDescriptorProto``:

* ``uid_generator`` — field 1 ``saturn_`` (int64), field 2 ``garena`` (int64).
* ``like``          — field 1 ``uid`` (int64), field 2 ``region`` (string).
* ``BasicInfo``     — field 1 ``UID`` (int64), field 3 ``PlayerNickname`` (string),
  field 21 ``Likes`` (int64).
* ``Info``          — field 1 ``AccountInfo`` (message ``BasicInfo``).

Wire types used: 0 = varint, 2 = length-delimited.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Wire type constants (protobuf).
WIRE_VARINT = 0
WIRE_LENGTH_DELIMITED = 2

#: Observed schemas: ``name -> {field_number: (field_name, wire_type)}``.
UID_GENERATOR_SCHEMA: dict[int, tuple[str, int]] = {
    1: ("saturn_", WIRE_VARINT),
    2: ("garena", WIRE_VARINT),
}
LIKE_SCHEMA: dict[int, tuple[str, int]] = {
    1: ("uid", WIRE_VARINT),
    2: ("region", WIRE_LENGTH_DELIMITED),
}
BASIC_INFO_SCHEMA: dict[int, tuple[str, int]] = {
    1: ("UID", WIRE_VARINT),
    3: ("PlayerNickname", WIRE_LENGTH_DELIMITED),
    21: ("Likes", WIRE_VARINT),
}
INFO_SCHEMA: dict[int, tuple[str, int]] = {
    1: ("AccountInfo", WIRE_LENGTH_DELIMITED),
}


class ProtocolError(ValueError):
    """A wire-format violation: truncated varint, bad wire type, etc."""


def encode_varint(value: int) -> bytes:
    """Encode a non-negative integer as a protobuf varint."""
    if value < 0:
        raise ProtocolError("los varints negativos no se admiten aqui")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def decode_varint(data: bytes, offset: int = 0) -> tuple[int, int]:
    """Decode a varint; return ``(value, next_offset)``."""
    result = 0
    shift = 0
    pos = offset
    while True:
        if pos >= len(data):
            raise ProtocolError("varint truncado")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise ProtocolError("varint demasiado largo")


def encode_message(schema: dict[int, tuple[str, int]], values: dict[str, object]) -> bytes:
    """Encode ``values`` (keyed by field *name*) against a schema.

    Fields absent from ``values`` are omitted, which matches proto3 semantics for
    zero-valued fields. Raises :class:`ProtocolError` on an unknown field name or
    a value that does not match its declared wire type.
    """
    by_name = {name: (num, wt) for num, (name, wt) in schema.items()}
    out = bytearray()
    for name, value in values.items():
        if name not in by_name:
            raise ProtocolError(f"campo desconocido: {name!r}")
        number, wire = by_name[name]
        # proto3 semantics: a zero-valued scalar is not emitted on the wire.
        if wire == WIRE_VARINT and value == 0:
            continue
        if wire == WIRE_LENGTH_DELIMITED and value in ("", b""):
            continue
        out += encode_varint((number << 3) | wire)
        if wire == WIRE_VARINT:
            if not isinstance(value, int) or isinstance(value, bool):
                raise ProtocolError(f"{name}: se esperaba un entero")
            out += encode_varint(value)
        elif wire == WIRE_LENGTH_DELIMITED:
            if not isinstance(value, (str, bytes)):
                raise ProtocolError(f"{name}: se esperaba texto o bytes")
            raw = value.encode("utf-8") if isinstance(value, str) else value
            out += encode_varint(len(raw)) + raw
        else:  # pragma: no cover - schemas only use 0 and 2
            raise ProtocolError(f"{name}: wire type no soportado {wire}")
    return bytes(out)


@dataclass
class DecodedMessage:
    """A decoded message: raw field number -> value (or list of values)."""

    fields: dict[int, object] = field(default_factory=dict)
    #: Field numbers present on the wire but absent from the schema.
    unknown_fields: list[int] = field(default_factory=list)

    def get(self, name: str, schema: dict[int, tuple[str, int]], default: object = None):
        for num, (fname, _) in schema.items():
            if fname == name:
                return self.fields.get(num, default)
        return default


def decode_message(data: bytes, schema: dict[int, tuple[str, int]]) -> DecodedMessage:
    """Decode a message against a schema, keeping unknown fields as raw bytes."""
    decoded = DecodedMessage()
    pos = 0
    while pos < len(data):
        key, pos = decode_varint(data, pos)
        number, wire = key >> 3, key & 0x07
        if wire == WIRE_VARINT:
            value, pos = decode_varint(data, pos)
        elif wire == WIRE_LENGTH_DELIMITED:
            length, pos = decode_varint(data, pos)
            if pos + length > len(data):
                raise ProtocolError("campo de longitud truncado")
            value = data[pos : pos + length]
            pos += length
        else:
            raise ProtocolError(f"wire type no soportado: {wire}")

        if number in schema:
            _, expected = schema[number]
            if expected != wire:
                raise ProtocolError(
                    f"campo {number}: wire type {wire} != esperado {expected}"
                )
            decoded.fields[number] = value
        else:
            decoded.unknown_fields.append(number)
            decoded.fields[number] = value
    return decoded


def _text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return "" if value is None else str(value)


# --------------------------------------------------------------------------- #
# Named helpers for the observed messages
# --------------------------------------------------------------------------- #
def parse_uid_generator(data: bytes) -> dict:
    m = decode_message(data, UID_GENERATOR_SCHEMA)
    return {"saturn_": m.fields.get(1), "garena": m.fields.get(2)}


def parse_like(data: bytes) -> dict:
    m = decode_message(data, LIKE_SCHEMA)
    return {"uid": m.fields.get(1), "region": _text(m.fields.get(2))}


def parse_basic_info(data: bytes) -> dict:
    m = decode_message(data, BASIC_INFO_SCHEMA)
    return {
        "UID": m.fields.get(1),
        "PlayerNickname": _text(m.fields.get(3)),
        "Likes": m.fields.get(21),
        "unknown_fields": m.unknown_fields,
    }


def parse_info(data: bytes) -> dict:
    """Parse the outer ``Info`` message and its nested ``BasicInfo``."""
    outer = decode_message(data, INFO_SCHEMA)
    inner = outer.fields.get(1)
    if not isinstance(inner, (bytes, bytearray)):
        return {"AccountInfo": None, "unknown_fields": outer.unknown_fields}
    return {
        "AccountInfo": parse_basic_info(bytes(inner)),
        "unknown_fields": outer.unknown_fields,
    }


__all__ = [
    "ProtocolError",
    "encode_varint",
    "decode_varint",
    "encode_message",
    "decode_message",
    "DecodedMessage",
    "parse_uid_generator",
    "parse_like",
    "parse_basic_info",
    "parse_info",
    "UID_GENERATOR_SCHEMA",
    "LIKE_SCHEMA",
    "BASIC_INFO_SCHEMA",
    "INFO_SCHEMA",
]
