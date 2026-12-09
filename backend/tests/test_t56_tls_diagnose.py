"""T-56 — diagnóstico de una captura (HAR o curl) sin tocar el teléfono."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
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
def diagnose():
    return _load("tls_diagnose", ROOT / "tools" / "tls_diagnose.py")


def _entry(url: str, *, method="POST", status=200, error="", status_text=""):
    return {
        "request": {"url": url, "method": method, "headers": []},
        "response": {"status": status, "statusText": status_text},
        "_error": error,
    }


def _har(tmp_path, entries, name="captura.har"):
    path = tmp_path / name
    path.write_text(
        json.dumps({"log": {"entries": entries}}), encoding="utf-8"
    )
    return path


def _run(diagnose, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = diagnose.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestVerdicts:
    def test_a_har_without_requests_is_routing_roto(self, diagnose, tmp_path):
        path = _har(tmp_path, [])
        code, out, _ = _run(diagnose, ["--har", str(path)])
        assert code == 1
        assert "routing_roto" in out

    def test_only_garena_connect_entries_are_tls_bloqueado(self, diagnose, tmp_path):
        path = _har(
            tmp_path,
            [
                _entry("https://ff.garena.com/", method="CONNECT", status=0),
                _entry("https://clientbp.ggpolarbear.com/", method="CONNECT", status=0),
            ],
        )
        code, out, _ = _run(diagnose, ["--har", str(path)])
        assert code == 1
        assert "tls_bloqueado" in out
        assert "garena.com" in out

    def test_one_complete_garena_request_is_captura_util(self, diagnose, tmp_path):
        path = _har(
            tmp_path,
            [
                _entry("https://ff.garena.com/", method="CONNECT", status=0),
                _entry("https://clientbp.ggpolarbear.com/LikeProfile", status=200),
            ],
        )
        code, out, _ = _run(diagnose, ["--har", str(path)])
        assert code == 0
        assert "captura_util" in out

    def test_other_hosts_complete_and_garena_fails_is_pinning_probable(
        self, diagnose, tmp_path
    ):
        path = _har(
            tmp_path,
            [
                _entry("https://example.com/app.js", method="GET", status=200),
                _entry(
                    "https://clientbp.ggpolarbear.com/LikeProfile",
                    status=0,
                    error="net::ERR_SSL_PROTOCOL_ERROR TLS handshake failed",
                ),
            ],
        )
        code, out, _ = _run(diagnose, ["--har", str(path)])
        assert code == 1
        assert "pinning_probable" in out

    def test_a_har_without_garena_traffic_is_routing_roto(self, diagnose, tmp_path):
        path = _har(
            tmp_path,
            [_entry("https://example.com/app.js", method="GET", status=200)],
        )
        code, out, _ = _run(diagnose, ["--har", str(path)])
        assert code == 1
        assert "routing_roto" in out


class TestSafety:
    def test_an_unreadable_file_exits_2(self, diagnose, tmp_path):
        missing = tmp_path / "no-existe.har"
        code, _, err = _run(diagnose, ["--har", str(missing)])
        assert code == 2
        assert "No se pudo leer" in err

        broken = tmp_path / "roto.har"
        broken.write_text("{no es json", encoding="utf-8")
        code, _, err = _run(diagnose, ["--har", str(broken)])
        assert code == 2
        assert "no utilizable" in err

    def test_tokens_never_reach_the_output(self, diagnose, tmp_path):
        secret = "eyJhbGciOiJIUzI1NiJ9.SECRETO-QUE-NO-DEBE-SALIR"
        entry = _entry(
            f"https://clientbp.ggpolarbear.com/LikeProfile?access_token={secret}",
            status=0,
            error="TLS handshake failed",
        )
        entry["request"]["headers"] = [
            {"name": "Authorization", "value": f"Bearer {secret}"}
        ]
        har = _har(tmp_path, [entry])

        code, out, _ = _run(diagnose, ["--har", str(har)])
        assert code == 1
        assert secret not in out
        assert "authorization" not in out.lower()

        code, out_json, _ = _run(diagnose, ["--har", str(har), "--json"])
        assert secret not in out_json
        payload = json.loads(out_json)
        assert payload["veredicto"] == "tls_bloqueado"

        curl = tmp_path / "intentos.txt"
        curl.write_text(
            f'curl -X POST "https://clientbp.ggpolarbear.com/LikeProfile?t={secret}"\n'
            "curl: (35) TLS handshake failed\n",
            encoding="utf-8",
        )
        code, out_curl, _ = _run(diagnose, ["--curl", str(curl)])
        assert code == 1
        assert secret not in out_curl
        assert "tls_bloqueado" in out_curl
