"""T-39 — el analizador de HAR decide si la captura basta o hay que cifrar."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location(
        "capture_analyze", ROOT / "tools" / "capture_analyze.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["capture_analyze"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def analyze():
    return _load()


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


def test_a_static_json_like_is_enough(tmp_path, analyze, capsys):
    har = _har(
        tmp_path,
        [("https://x/LikeProfile", '{"uid":"1","n":1}', "application/json")] * 2,
    )
    labels = _labels(tmp_path, "like = /LikeProfile\n")
    assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["endpoints"]["like"]["veredicto"] == "json_estatico"
    assert out["endpoints"]["like"]["nonce_detectado"] == "no"


def test_an_opaque_like_sends_you_to_t40(tmp_path, analyze, capsys):
    blob = "q83vASNFZ4mrze8BI0VniavN7wEjRUaJq83vASNFZ4mrze8="
    har = _har(tmp_path, [("https://x/LikeProfile", blob, "application/octet-stream")])
    labels = _labels(tmp_path, "like=/LikeProfile\n")
    assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["endpoints"]["like"]["veredicto"] == "opaco"
    assert out["necesita_t40"] == ["like"]


def test_two_different_bodies_are_dynamic(tmp_path, analyze, capsys):
    har = _har(
        tmp_path,
        [
            ("https://x/LikeProfile", '{"uid":"1","ts":100}', "application/json"),
            ("https://x/LikeProfile", '{"uid":"1","ts":200}', "application/json"),
        ],
    )
    labels = _labels(tmp_path, "like=/LikeProfile\n")
    assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["endpoints"]["like"]["veredicto"] == "json_dinamico"
    assert out["endpoints"]["like"]["nonce_detectado"] == "si"


def test_a_get_without_body_is_sin_cuerpo(tmp_path, analyze, capsys):
    har = _har(tmp_path, [("https://x/RefreshToken?t=1", None, "")])
    labels = _labels(tmp_path, "refresh=/RefreshToken\n")
    assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["endpoints"]["refresh"]["veredicto"] == "sin_cuerpo"


def test_an_unmatched_label_is_sin_captura_and_fails(tmp_path, analyze, capsys):
    har = _har(tmp_path, [("https://x/Otra", "{}", "application/json")])
    labels = _labels(tmp_path, "like=/LikeProfile\n")
    assert analyze.main(["--har", str(har), "--labels", str(labels)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["endpoints"]["like"]["veredicto"] == "sin_captura"


def test_it_never_prints_tokens(tmp_path, analyze, capsys):
    secret = "ACCESS-TOKEN-QUE-NO-SALE"
    har = _har(
        tmp_path,
        [("https://x/LikeProfile", json.dumps({"token": secret, "uid": "1"}), "application/json")],
    )
    labels = _labels(tmp_path, "like=/LikeProfile\n")
    analyze.main(["--har", str(har), "--labels", str(labels)])
    captured = capsys.readouterr()
    assert secret not in captured.out
    assert secret not in captured.err
    assert json.loads(captured.out)["endpoints"]["like"]["claves"] == ["token", "uid"]
