"""T-20 — ``tools/go_live.sh``: guardas en orden y pedido real solo con --yes."""

from __future__ import annotations

import base64
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "tools" / "go_live.sh"
FAKE = ROOT / "tools" / "fake_garena.py"
IMPORTER = ROOT / "tools" / "import_guests.py"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_http(port: int, timeout: float = 10.0) -> None:
    import urllib.request

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=0.5).read()
            return
        except Exception:
            time.sleep(0.05)
    raise RuntimeError(f"el Garena falso no respondio en {port}")


@pytest.fixture()
def fake_garena(tmp_path):
    send_port, profile_port = _free_port(), _free_port()
    log = (tmp_path / "fake.log").open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, str(FAKE), "--puerto", str(send_port), "--puerto-profile", str(profile_port)],
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        _wait_http(send_port)
        config = tmp_path / "garena.yaml"
        template = (ROOT / "config" / "garena.local.yaml").read_text(encoding="utf-8")
        template = template.replace("8801", str(send_port)).replace("8802", str(profile_port))
        config.write_text(template, encoding="utf-8")
        yield config
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        finally:
            log.close()


def _env(tmp_path: Path, config: Path, *, key: bool = True, db: Path | None = None) -> dict:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHON": sys.executable,
        "PYTHONPATH": str(ROOT / "backend"),
        "LIKES999_GARENA_CONFIG": str(config),
        "LIKES999_GUESTS_DB": str(db or tmp_path / "guests.db"),
        "LIKES999_STATE_HOME": str(tmp_path / "state"),
        "LIKES999_GUEST_REGIONS": "BR",
        "GUEST_TOKEN_KEY_VERSION": "1",
    }
    if key:
        env["GUEST_TOKEN_KEY"] = base64.b64encode(b"k" * 32).decode()
    return env


def _import_guests(tmp_path: Path, env: dict, count: int = 4) -> None:
    csv = tmp_path / "guests.csv"
    lines = ["uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota"]
    for index in range(1, count + 1):
        lines.append(
            f"90000000{index},BR,A{index},R{index},H{index},emu,2026-03-01T00:00:00+00:00,t20,"
        )
    csv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(IMPORTER), "--csv", str(csv), "--lote", "t20", "--cooldown-horas", "0"],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _run(env: dict, *args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


class TestGuards:
    def test_a_pending_capture_stops_at_step_one(self, tmp_path):
        pending = tmp_path / "pendiente.yaml"
        pending.write_text(
            "version: 1\nendpoints:\n  refresh:\n    estado: pendiente\n",
            encoding="utf-8",
        )
        env = _env(tmp_path, pending)
        result = _run(env, "--uid", "777000111")
        assert result.returncode == 1
        assert "DETENIDO en 1/7" in result.stderr
        assert "captura" in result.stderr

    def test_the_repo_config_passes_step_one_and_stops_without_key(self, tmp_path):
        env = _env(tmp_path, ROOT / "config" / "garena.yaml")
        result = _run(env, "--uid", "777000111")
        assert result.returncode == 1
        assert "DETENIDO en 3/7" in result.stderr
        assert "guests reclamables" in result.stderr

    def test_without_the_token_key_it_stops_at_step_two(self, tmp_path, fake_garena):
        env = _env(tmp_path, fake_garena, key=False)
        result = _run(env, "--uid", "777000111")
        assert result.returncode == 1
        assert "DETENIDO en 2/7" in result.stderr
        assert "GUEST_TOKEN_KEY" in result.stderr

    def test_an_empty_pool_stops_at_step_three(self, tmp_path, fake_garena):
        env = _env(tmp_path, fake_garena)
        result = _run(env, "--uid", "777000111", "--canary-uid", "777000999")
        assert result.returncode == 1
        assert "DETENIDO en 3/7" in result.stderr
        assert "3 guests" in result.stderr

    def test_without_a_canary_uid_it_does_not_guess(self, tmp_path, fake_garena):
        env = _env(tmp_path, fake_garena)
        _import_guests(tmp_path, env)
        result = _run(env, "--uid", "777000111")
        assert result.returncode == 1
        assert "DETENIDO en 4/7" in result.stderr
        assert "canary-uid" in result.stderr


class TestOrder:
    def test_without_yes_it_skips_the_real_order(self, tmp_path, fake_garena):
        env = _env(tmp_path, fake_garena)
        _import_guests(tmp_path, env)
        report = tmp_path / "report.json"
        result = _run(
            env,
            "--uid", "777000111",
            "--canary-uid", "777000999",
            "--canary-wait", "0",
            "--report", str(report),
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "paso 6 omitido" in result.stdout
        assert not report.exists()

    def test_with_yes_the_report_carries_the_counter_delta(self, tmp_path, fake_garena):
        env = _env(tmp_path, fake_garena)
        _import_guests(tmp_path, env)
        report = tmp_path / "report.json"
        result = _run(
            env,
            "--uid", "777000111",
            "--canary-uid", "777000999",
            "--canary-wait", "0",
            "--report", str(report),
            "--yes",
        )
        assert result.returncode == 0, result.stdout + result.stderr
        payload = json.loads(report.read_text(encoding="utf-8"))
        assert payload["solicitados"] == 3
        assert payload["entregados"] == 3
        assert payload["delta"] == 3
        assert payload["confirmado_por_contador"] is True
        assert "entregados 3/3" in result.stdout

    def test_no_token_is_printed(self, tmp_path, fake_garena):
        env = _env(tmp_path, fake_garena)
        _import_guests(tmp_path, env)
        result = _run(
            env,
            "--uid", "777000111",
            "--canary-uid", "777000999",
            "--canary-wait", "0",
            "--report", str(tmp_path / "r.json"),
            "--yes",
        )
        assert "A1" not in result.stdout + result.stderr
        assert env["GUEST_TOKEN_KEY"] not in result.stdout + result.stderr
