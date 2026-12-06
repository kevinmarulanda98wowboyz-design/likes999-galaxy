"""T-46 — protocolo de captura v2 y politica de envios (a)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def guide():
    return _load("capture_guide", ROOT / "tools" / "capture_guide.py")


@pytest.fixture(scope="module")
def analyze():
    return _load("capture_analyze", ROOT / "tools" / "capture_analyze.py")


def _har(tmp_path, requests):
    entries = []
    for url, body, mime in requests:
        entry = {"request": {"url": url, "method": "POST", "headers": []}}
        if body is not None:
            entry["request"]["postData"] = {"mimeType": mime, "text": body}
        entries.append(entry)
    path = tmp_path / "captura.har"
    path.write_text(json.dumps({"log": {"entries": entries}}), encoding="utf-8")
    return path


def _labels(tmp_path, text):
    path = tmp_path / "etiquetas.txt"
    path.write_text(text, encoding="utf-8")
    return path


BLOB = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8gISIjJCUmJygpKissLS4v"
OTHER = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8gISIjJCUmJygpKissLS4w"


class TestGuideV2:
    def test_the_order_is_refresh_then_two_likes_then_profile(self, guide):
        assert [step["endpoint"] for step in guide.STEPS] == [
            "refresh",
            "like",
            "like",
            "profile",
        ]
        assert guide.guide_dict()["order"] == ["refresh", "like", "like", "profile"]

    def test_the_screen_explains_why_refresh_goes_first(self, guide):
        text = guide.guide_text()
        assert "Frida" in text
        assert "backup" in text
        assert "refresh primero" in text


class TestAnalyzeV2:
    def test_two_identical_opaque_bodies_are_cifrado_estatico(
        self, tmp_path, analyze, capsys
    ):
        har = _har(tmp_path, [("https://x/LikeProfile", BLOB, "application/octet-stream")] * 2)
        labels = _labels(tmp_path, "like=/LikeProfile\n")
        assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["endpoints"]["like"]["veredicto"] == "cifrado_estatico"
        assert out["endpoints"]["like"]["nonce_detectado"] == "no"

    def test_two_different_opaque_bodies_are_cifrado_dinamico(
        self, tmp_path, analyze, capsys
    ):
        har = _har(
            tmp_path,
            [
                ("https://x/LikeProfile", BLOB, "application/octet-stream"),
                ("https://x/LikeProfile", OTHER, "application/octet-stream"),
            ],
        )
        labels = _labels(tmp_path, "like=/LikeProfile\n")
        assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 1
        out = json.loads(capsys.readouterr().out)
        assert out["endpoints"]["like"]["veredicto"] == "cifrado_dinamico"
        assert out["necesita_t40"] == ["like"]

    def test_refresh_with_a_password_field_fails_the_capture(
        self, tmp_path, analyze, capsys
    ):
        body = '{"uid":"abc","password":"secreta"}'
        har = _har(tmp_path, [("https://x/RefreshToken", body, "application/json")])
        labels = _labels(tmp_path, "refresh=/RefreshToken\n")
        assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 1
        out = json.loads(capsys.readouterr().out)
        assert out["endpoints"]["refresh"]["veredicto"] == "refresh_pide_password"
        assert out["endpoints"]["refresh"]["campos_credencial"] == ["password"]
        assert "secreta" not in capsys.readouterr().out

    def test_refresh_with_a_password_in_the_query_is_flagged(
        self, tmp_path, analyze, capsys
    ):
        har = _har(
            tmp_path,
            [("https://x/RefreshToken?uid=abc&passwd=nope", "{}", "application/json")],
        )
        labels = _labels(tmp_path, "refresh=/RefreshToken\n")
        assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 1
        out = json.loads(capsys.readouterr().out)
        assert out["endpoints"]["refresh"]["veredicto"] == "refresh_pide_password"
        assert out["endpoints"]["refresh"]["campos_credencial"] == ["passwd"]

    def test_the_like_body_is_exported_as_a_binary_fixture(
        self, tmp_path, analyze, capsys
    ):
        har = _har(
            tmp_path,
            [("https://x/LikeProfile", BLOB, "application/octet-stream")] * 2,
        )
        labels = _labels(tmp_path, "like=/LikeProfile\n")
        fixture = tmp_path / "like_body.bin"
        assert (
            analyze.main(
                ["--har", str(har), "--labels", str(labels), "--fixture-out", str(fixture)]
            )
            == 0
        )
        out = json.loads(capsys.readouterr().out)
        assert out["fixture"]["bytes"] == len(fixture.read_bytes())
        assert fixture.read_bytes() == analyze.decode_body(BLOB)
        assert len(fixture.read_bytes()) == 48


class TestSendPolicy:
    def test_the_default_send_is_thirty_likes(self, monkeypatch):
        from app.config import Settings

        monkeypatch.delenv("LIKES999_SEND_LIKES", raising=False)
        assert Settings().send_likes == 30

    def test_the_validator_warns_above_the_garena_cap(self):
        from app import config

        original_likes = config.settings.send_likes
        original_cap = config.settings.max_sends_per_day
        try:
            object.__setattr__(config.settings, "send_likes", 80)
            object.__setattr__(config.settings, "max_sends_per_day", 3)
            warnings = config.settings.limit_warnings()
            assert warnings and "240" in warnings[0]
            assert "100" in warnings[0]
        finally:
            object.__setattr__(config.settings, "send_likes", original_likes)
            object.__setattr__(config.settings, "max_sends_per_day", original_cap)

    def test_the_default_policy_fits_under_the_cap(self):
        from app import config

        original_likes = config.settings.send_likes
        original_cap = config.settings.max_sends_per_day
        try:
            object.__setattr__(config.settings, "send_likes", 30)
            object.__setattr__(config.settings, "max_sends_per_day", 3)
            assert config.settings.limit_warnings() == []
        finally:
            object.__setattr__(config.settings, "send_likes", original_likes)
            object.__setattr__(config.settings, "max_sends_per_day", original_cap)
