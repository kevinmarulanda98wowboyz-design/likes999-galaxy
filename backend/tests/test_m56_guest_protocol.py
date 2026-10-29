"""M56 — guest-protocol wire-format analysis tests.

These pin down the stdlib parser against **real** bytes produced by the audited
repositories' protobuf library, plus the error handling and the no-network
property. Encoding a request is explicitly *not* evidence of server acceptance;
the tests assert only wire-format correctness.
"""

from __future__ import annotations

import pytest

from app.guest_protocol import (
    BASIC_INFO_SCHEMA,
    INFO_SCHEMA,
    LIKE_SCHEMA,
    UID_GENERATOR_SCHEMA,
    ProtocolError,
    decode_message,
    decode_varint,
    encode_message,
    encode_varint,
    parse_basic_info,
    parse_info,
    parse_like,
    parse_uid_generator,
)

# Bytes captured from the audited projects' protobuf library during M56.
REAL_UIDGEN = bytes.fromhex("08d285d8cc041001")   # saturn_=1234567890, garena=1
REAL_LIKE = bytes.fromhex("08d285d8cc0412024252")  # uid=1234567890, region="BR"


# --------------------------------------------------------------------------- #
# Varint
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value", [0, 1, 127, 128, 300, 1234567890, 2**63 - 1])
def test_varint_round_trip(value):
    raw = encode_varint(value)
    decoded, pos = decode_varint(raw)
    assert decoded == value and pos == len(raw)


def test_varint_negative_is_rejected():
    with pytest.raises(ProtocolError):
        encode_varint(-1)


def test_varint_truncated_is_rejected():
    with pytest.raises(ProtocolError):
        decode_varint(b"\x80\x80")


# --------------------------------------------------------------------------- #
# Encoder matches the real protobuf library byte-for-byte
# --------------------------------------------------------------------------- #
def test_encoder_reproduces_real_uid_generator_bytes():
    assert encode_message(UID_GENERATOR_SCHEMA, {"saturn_": 1234567890, "garena": 1}) == REAL_UIDGEN


def test_encoder_reproduces_real_like_bytes():
    assert encode_message(LIKE_SCHEMA, {"uid": 1234567890, "region": "BR"}) == REAL_LIKE


def test_zero_valued_fields_are_omitted_like_proto3():
    # saturn_=0, garena=0 -> nothing on the wire (proto3 default semantics).
    assert encode_message(UID_GENERATOR_SCHEMA, {"saturn_": 0, "garena": 0}) == b""


def test_unknown_field_is_rejected():
    with pytest.raises(ProtocolError):
        encode_message(UID_GENERATOR_SCHEMA, {"nope": 1})


def test_wrong_type_is_rejected():
    with pytest.raises(ProtocolError):
        encode_message(LIKE_SCHEMA, {"uid": "not-an-int"})


# --------------------------------------------------------------------------- #
# Decoder
# --------------------------------------------------------------------------- #
def test_decoder_reads_real_uid_generator():
    assert parse_uid_generator(REAL_UIDGEN) == {"saturn_": 1234567890, "garena": 1}


def test_decoder_reads_real_like():
    assert parse_like(REAL_LIKE) == {"uid": 1234567890, "region": "BR"}


def test_round_trip_basic_info_and_info():
    inner = encode_message(
        BASIC_INFO_SCHEMA, {"UID": 1234567890, "PlayerNickname": "Kevin999", "Likes": 23791}
    )
    outer = encode_message(INFO_SCHEMA, {"AccountInfo": inner})
    parsed = parse_info(outer)
    assert parsed["AccountInfo"]["UID"] == 1234567890
    assert parsed["AccountInfo"]["PlayerNickname"] == "Kevin999"
    assert parsed["AccountInfo"]["Likes"] == 23791


def test_unknown_fields_are_kept_not_dropped():
    # Field 99 is not in the schema; it must be surfaced, not silently lost.
    raw = encode_varint((99 << 3) | 0) + encode_varint(7)
    parsed = parse_basic_info(raw)
    assert 99 in parsed["unknown_fields"]


def test_bad_wire_type_is_rejected():
    with pytest.raises(ProtocolError):
        parse_like(b"\x0d\x00\x00\x00\x00")  # field 1 as fixed32 (wire type 5)


def test_truncated_length_delimited_is_rejected():
    with pytest.raises(ProtocolError):
        decode_message(b"\x12\x05ab", LIKE_SCHEMA)  # says 5 bytes, only 2 present


def test_wrong_wire_type_for_known_field_is_rejected():
    # field 2 (region) declared length-delimited; send it as varint.
    with pytest.raises(ProtocolError):
        decode_message(b"\x10\x01", LIKE_SCHEMA)


# --------------------------------------------------------------------------- #
# The analysis module cannot perform a like
# --------------------------------------------------------------------------- #
def test_module_has_no_network_capability():
    import ast
    import inspect

    import app.guest_protocol as gp

    tree = ast.parse(inspect.getsource(gp))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    banned = {"socket", "requests", "httpx", "urllib", "http", "aiohttp"}
    assert not (imported & banned), f"imports de red prohibidos: {imported & banned}"


def test_module_contains_no_credentials_or_endpoints():
    import inspect

    import app.guest_protocol as gp

    src = inspect.getsource(gp)
    assert "freefiremobile" not in src
    assert "password" not in src
    assert "Bearer" not in src
