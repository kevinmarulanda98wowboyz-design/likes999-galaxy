"""MajorLogin: el marcador canónico está permitido y el endpoint existe."""

from __future__ import annotations

from app.guests import garena, login


def test_marcadores_de_login_permitidos():
    assert login.PLATFORM_MARKER in garena.ALLOWED_MARKERS
    assert "origin_platform_type" in garena.ALLOWED_MARKERS
    assert "login_token" in garena.ALLOWED_MARKERS


def test_login_esta_en_los_endpoints():
    assert "login" in garena.GARENA_ENDPOINTS
