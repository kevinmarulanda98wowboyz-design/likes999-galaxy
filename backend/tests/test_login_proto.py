"""MajorLogin: el wire-format fija los números de campo y el deletreo canónico."""

from __future__ import annotations

from app.guests import login  # noqa: F401  (import del módulo bajo prueba)
from app.guests.proto import login_pb2


def test_field_numbers():
    req = login_pb2.LoginReq(
        open_id="1", open_id_type="4", login_token="t", orign_platform_type="4"
    )
    numbers = {field.number for field, _ in req.ListFields()}
    assert numbers == {22, 23, 29, 99}


def test_attr_is_canonical():
    assert hasattr(login_pb2.LoginReq(), "orign_platform_type")
    assert not hasattr(login_pb2.LoginReq(), "origin_platform_type")


def test_payload_incluye_campos_77_y_99():
    raw = login.encode_login_payload("1", "t")
    assert b"\xea\x04\x01\x34" in raw  # campo 77 = "4"
    assert b"\x9a\x06\x01\x34" in raw  # campo 99 = "4"


def test_payload_permite_probar_open_id_type():
    raw = login.encode_login_payload("1", "t", open_id_type="1")
    assert b"\xba\x01\x01\x31" in raw  # campo 23 = "1"
