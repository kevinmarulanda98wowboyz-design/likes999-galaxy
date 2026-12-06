"""T-28 — la guía de captura dice qué provocar y qué mirar, sin capturar nada."""

from __future__ import annotations

import importlib.util
import re
import sys
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
TOOL = ROOT / "tools" / "capture_guide.py"


def _load_tool():
    sys.path.insert(0, str(ROOT / "tools"))
    if "capture_guide" in sys.modules:
        return sys.modules["capture_guide"]
    spec = importlib.util.spec_from_file_location("capture_guide", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["capture_guide"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def guide():
    return _load_tool()


@pytest.fixture(scope="module")
def text(guide):
    return guide.guide_text()


def test_it_names_the_endpoints_in_the_v2_order(guide, text):
    # T-46: primero el refresco (decide si el backup sirve), luego dos likes
    # idénticos (para saber si el cifrado lleva nonce) y al final el perfil.
    assert [step["endpoint"] for step in guide.STEPS] == [
        "refresh",
        "like",
        "like",
        "profile",
    ]
    for name in ("refresh", "like", "profile"):
        assert f". {name}" in text


def test_it_requires_distinct_host_and_path_for_like_and_profile(text):
    lowered = text.lower()
    assert "host y ruta" in lowered
    assert "distintos" in lowered


def test_it_requires_likes_in_the_profile_response(guide, text):
    assert guide.REQUIRED_RESPONSE_FIELDS["profile"] == ("likes",)
    assert "profile: likes" in text


def test_it_requires_a_transaction_id_or_acceptance_code_for_like(guide, text):
    assert "transaction_id" in guide.REQUIRED_RESPONSE_FIELDS["like"]
    assert "transaction_id" in text
    for alternative in ("code", "status", "success"):
        assert alternative in guide.ACCEPTANCE_ALTERNATIVES


def test_it_requires_access_token_in_the_refresh_response(guide, text):
    assert guide.REQUIRED_RESPONSE_FIELDS["refresh"] == ("access_token",)
    assert "refresh: access_token" in text


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def test_it_warns_that_the_profile_must_carry_region_and_numeric_uid(text):
    plain = _plain(text)
    assert "region" in plain and "uid numerico" in plain
    assert "t-27" in plain


def test_it_captures_nothing_and_prints_no_tokens(guide):
    source = TOOL.read_text(encoding="utf-8")
    imports = " ".join(
        line for line in source.splitlines() if re.match(r"\s*(import|from)\s", line)
    )
    for banned in ("httpx", "requests", "urllib.request", "socket"):
        assert banned not in imports
    rendered = guide.guide_text()
    assert "Bearer " not in rendered
    assert len(rendered) > 400
