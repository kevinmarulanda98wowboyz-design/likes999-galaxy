"""T-19 — la captura del dueño se convierte en configuración sin secretos."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
TOOL = ROOT / "tools" / "capture_to_yaml.py"

ACCESS = "at-9f8e7d6c5b4a39281706f5e4d3c2b1a0"
REFRESH = "rt-00112233445566778899aabbccddeeff"


def _load_tool():
    """Carga el script como módulo real: ``dataclasses`` lo busca en sys.modules."""
    sys.path.insert(0, str(ROOT))
    if "capture_to_yaml" in sys.modules:
        return sys.modules["capture_to_yaml"]
    spec = importlib.util.spec_from_file_location("capture_to_yaml", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["capture_to_yaml"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def tool():
    return _load_tool()


def _entry(method: str, url: str, headers: dict, body: dict | None, response: dict):
    return {
        "request": {
            "method": method,
            "url": url,
            "headers": [{"name": k, "value": v} for k, v in headers.items()],
            "postData": {"text": json.dumps(body)} if body is not None else {},
        },
        "response": {"content": {"text": json.dumps(response)}},
    }


def _har(tmp_path: Path, *, profile_url: str = "https://profile.example.net/v1/counter") -> Path:
    payload = {
        "log": {
            "entries": [
                _entry(
                    "POST",
                    "https://auth.example.net/oauth/refresh",
                    {"Content-Type": "application/json"},
                    {"refresh_token": REFRESH, "grant": "guest"},
                    {"access_token": ACCESS, "expires_in": 3600},
                ),
                _entry(
                    "POST",
                    "https://send.example.net/api/like",
                    {
                        "Authorization": f"Bearer {ACCESS}",
                        "Content-Type": "application/json",
                        "X-Device-Id": "device-0123456789abcdef0123",
                    },
                    {"uid": "123456789", "region": "BR"},
                    {"transaction_id": "tx-1", "code": 0},
                ),
                _entry(
                    "GET",
                    profile_url,
                    {"Authorization": f"Bearer {ACCESS}"},
                    None,
                    {"uid": "123456789", "likes": 4321},
                ),
            ]
        }
    }
    path = tmp_path / "captura.har"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _labels(tmp_path: Path, *, profile: str = "GET https://profile.example.net/v1/counter") -> Path:
    path = tmp_path / "etiquetas.txt"
    path.write_text(
        "# etiqueta: refresh\n"
        "POST https://auth.example.net/oauth/refresh\n"
        "# etiqueta: like\n"
        "POST https://send.example.net/api/like\n"
        "# etiqueta: profile\n"
        f"{profile}\n",
        encoding="utf-8",
    )
    return path


def _run(tmp_path: Path, argv: list[str], capsys):
    code = _load_tool().main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


class TestHappyPath:
    def test_three_endpoints_become_a_loadable_config(self, tmp_path, capsys):
        out_yaml = tmp_path / "garena.yaml"
        out_secrets = tmp_path / "garena.secrets.yaml"
        code, stdout, _ = _run(
            tmp_path,
            [
                "--har", str(_har(tmp_path)),
                "--labels", str(_labels(tmp_path)),
                "--out", str(out_yaml),
                "--secrets", str(out_secrets),
            ],
            capsys,
        )
        assert code == 0, stdout

        from app.guests import garena

        status = garena.endpoints_status(out_yaml)
        for role in ("refresh", "like", "profile"):
            assert status[role]["estado"] == "capturado", status[role]
            assert status[role]["missing"] == []

        text = out_yaml.read_text(encoding="utf-8")
        assert ACCESS not in text
        assert REFRESH not in text
        assert "{access_token}" in text
        assert "{refresh_token}" in text
        assert "{target_uid}" in text
        assert "device-0123456789abcdef0123" not in text

        secrets_text = out_secrets.read_text(encoding="utf-8")
        assert ACCESS in secrets_text
        assert REFRESH in secrets_text
        assert out_secrets.stat().st_mode & 0o777 == 0o600

    def test_nothing_secret_is_printed(self, tmp_path, capsys):
        code, stdout, stderr = _run(
            tmp_path,
            [
                "--har", str(_har(tmp_path)),
                "--labels", str(_labels(tmp_path)),
                "--out", str(tmp_path / "g.yaml"),
                "--secrets", str(tmp_path / "g.secrets.yaml"),
            ],
            capsys,
        )
        assert code == 0
        combined = stdout + stderr
        assert ACCESS not in combined
        assert REFRESH not in combined

    def test_dry_run_writes_nothing(self, tmp_path, capsys):
        out_yaml = tmp_path / "g.yaml"
        code, stdout, _ = _run(
            tmp_path,
            [
                "--har", str(_har(tmp_path)),
                "--labels", str(_labels(tmp_path)),
                "--out", str(out_yaml),
                "--secrets", str(tmp_path / "s.yaml"),
                "--dry-run",
            ],
            capsys,
        )
        assert code == 0
        assert "version: 1" in stdout
        assert not out_yaml.exists()

    def test_a_curl_capture_is_accepted(self, tmp_path, capsys):
        curl = tmp_path / "captura.sh"
        curl.write_text(
            "# etiqueta: refresh\n"
            f"curl -X POST 'https://auth.example.net/oauth/refresh' -H 'Content-Type: application/json' "
            f"-d '{{\"refresh_token\": \"{REFRESH}\"}}'\n"
            "# etiqueta: like\n"
            f"curl -X POST 'https://send.example.net/api/like' -H 'Authorization: Bearer {ACCESS}' "
            "-d '{\"uid\": \"123456789\", \"region\": \"BR\"}'\n"
            "# etiqueta: profile\n"
            f"curl 'https://profile.example.net/v1/counter?uid=123456789' -H 'Authorization: Bearer {ACCESS}'\n",
            encoding="utf-8",
        )
        out_yaml = tmp_path / "g.yaml"
        code, stdout, stderr = _run(
            tmp_path,
            ["--curl", str(curl), "--out", str(out_yaml), "--secrets", str(tmp_path / "s.yaml")],
            capsys,
        )
        # Sin respuesta no hay response_fields: se escribe y se avisa con exit 1.
        assert code == 1
        assert "response_fields" in stderr
        text = out_yaml.read_text(encoding="utf-8")
        assert ACCESS not in text
        assert "{access_token}" in text


class TestValidation:
    def test_like_and_profile_on_the_same_route_are_refused(self, tmp_path, capsys):
        out_yaml = tmp_path / "g.yaml"
        code, _, stderr = _run(
            tmp_path,
            [
                "--har", str(_har(tmp_path, profile_url="https://send.example.net/api/like")),
                "--labels", str(_labels(tmp_path, profile="GET https://send.example.net/api/like")),
                "--out", str(out_yaml),
                "--secrets", str(tmp_path / "s.yaml"),
            ],
            capsys,
        )
        assert code == 1
        assert "independiente" in stderr
        # Aun asi se escribe el YAML para que el dueño vea lo capturado.
        assert out_yaml.exists()

    def test_a_missing_acceptance_field_is_reported(self, tmp_path, capsys):
        har = _har(tmp_path)
        payload = json.loads(har.read_text(encoding="utf-8"))
        payload["log"]["entries"][1]["response"]["content"]["text"] = json.dumps({"unused": 1})
        har.write_text(json.dumps(payload), encoding="utf-8")

        code, _, stderr = _run(
            tmp_path,
            [
                "--har", str(har),
                "--labels", str(_labels(tmp_path)),
                "--out", str(tmp_path / "g.yaml"),
                "--secrets", str(tmp_path / "s.yaml"),
            ],
            capsys,
        )
        assert code == 1
        assert "transaction_id" in stderr

    def test_a_missing_label_is_reported(self, tmp_path, capsys):
        code, _, stderr = _run(
            tmp_path,
            [
                "--har", str(_har(tmp_path)),
                "--labels", str(_labels(tmp_path)),
                "--out", str(tmp_path / "g.yaml"),
                "--secrets", str(tmp_path / "s.yaml"),
            ],
            capsys,
        )
        assert code == 0
        # quitar la etiqueta de profile
        labels = tmp_path / "etiquetas.txt"
        labels.write_text(
            "# etiqueta: refresh\nPOST https://auth.example.net/oauth/refresh\n"
            "# etiqueta: like\nPOST https://send.example.net/api/like\n",
            encoding="utf-8",
        )
        code, _, stderr = _run(
            tmp_path,
            [
                "--har", str(_har(tmp_path)),
                "--labels", str(labels),
                "--out", str(tmp_path / "g2.yaml"),
                "--secrets", str(tmp_path / "s.yaml"),
            ],
            capsys,
        )
        assert code == 1
        assert "profile" in stderr

    def test_an_unknown_label_is_a_clear_error(self, tool):
        with pytest.raises(ValueError, match="etiqueta desconocida"):
            tool.parse_labels("# etiqueta: register\nGET https://x/y\n")

    def test_a_plain_http_host_is_refused(self, tmp_path, capsys):
        har = _har(tmp_path)
        payload = json.loads(har.read_text(encoding="utf-8"))
        payload["log"]["entries"][2]["request"]["url"] = "http://profile.example.net/v1/counter"
        har.write_text(json.dumps(payload), encoding="utf-8")
        code, _, stderr = _run(
            tmp_path,
            [
                "--har", str(har),
                "--labels", str(_labels(tmp_path, profile="GET http://profile.example.net/v1/counter")),
                "--out", str(tmp_path / "g.yaml"),
                "--secrets", str(tmp_path / "s.yaml"),
            ],
            capsys,
        )
        assert code == 1
        assert "https" in stderr


class TestTemplating:
    def test_header_markers_follow_the_client_allow_list(self, tool):
        assert tool.MARKER_BY_HEADER["authorization"] == "{access_token}"
        from app.guests import garena

        assert "access_token" in garena.ALLOWED_MARKERS
        assert "refresh_token" in garena.ALLOWED_MARKERS

    def test_a_short_header_is_not_mistaken_for_a_token(self, tool):
        assert tool._marker_for_header("X-Trace", "abc") is None
        assert tool._marker_for_header("X-Api-Key", "k" * 32) == "{access_token}"
