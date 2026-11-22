"""Mission 18 tests: the self-contained Termux kit (scripts, package, manifest).

Mission 17 proved the runner works. Mission 18 packages it so an operator can
install, run, verify and clean up the portal on a Redmi using only Termux and
the phone's browser.

These tests check the *kit*:

* every script referenced by the README exists and is valid shell,
* the functional self-test script passes against a real running server,
* the packager ships exactly the files it claims, with no secrets and no
  forbidden artefacts, and the in-package manifest matches the shipped bytes,
* the extracted package runs autonomously from a clean directory.

Nothing is mocked: the server is a real subprocess driven over real HTTP.
"""

from __future__ import annotations

import hashlib
import http.client
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
RUNNER = BACKEND / "scripts" / "portal_server.py"
SELFTEST = BACKEND / "scripts" / "portal_selftest.py"
PACKAGER = ROOT / "scripts" / "build-termux-package.py"
PACKAGE = ROOT / "dist" / "LIKES999-termux-portal.zip"
TERMUX_DIR = ROOT / "packaging" / "termux"

SCRIPTS = ["install.sh", "start.sh", "status.sh", "selftest.sh", "stop.sh",
           "cleanup.sh"]


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _http(port: int, method: str, path: str, form: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        body = None
        headers = {}
        if form is not None:
            body = urllib.parse.urlencode(form)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", "replace")
    finally:
        conn.close()


def _run_server(tmp: Path, port: int):
    db = os.path.join(tmp, "portal.db")
    env = {k: v for k, v in os.environ.items() if not k.startswith("LIKES999_")}
    log = open(os.path.join(tmp, "server.log"), "w")
    proc = subprocess.Popen(
        [sys.executable, str(RUNNER), "--port", str(port), "--db", db],
        cwd=str(BACKEND), env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    for _ in range(40):
        try:
            status, _ = _http(port, "GET", "/health")
            if status == 200:
                return proc
        except OSError:
            pass
        time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("server did not start")


@pytest.fixture()
def running_portal():
    tmp = Path(tempfile.mkdtemp(prefix="likes999-m18-"))
    port = _free_port()
    proc = _run_server(tmp, port)
    try:
        yield port
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------------------- #
# 1. The kit files exist and are well-formed
# --------------------------------------------------------------------------- #
class TestKitFiles:
    def test_all_termux_scripts_exist(self):
        for name in SCRIPTS:
            assert (TERMUX_DIR / name).is_file(), f"falta {name}"

    def test_readme_exists_and_is_spanish(self):
        text = (TERMUX_DIR / "README.txt").read_text(encoding="utf-8")
        assert "GRIID.online" in text
        assert "127.0.0.1:8000" in text
        assert "no se envia ningun like real" in text.lower()

    def test_readme_documents_every_script(self):
        text = (TERMUX_DIR / "README.txt").read_text(encoding="utf-8")
        for name in SCRIPTS:
            assert name in text, f"el README no menciona {name}"

    def test_scripts_have_no_windows_line_endings(self):
        for name in SCRIPTS:
            data = (TERMUX_DIR / name).read_bytes()
            assert b"\r\n" not in data, f"{name} tiene finales de linea CRLF"

    def test_scripts_are_syntactically_valid_bash(self):
        for name in SCRIPTS:
            proc = subprocess.run(
                ["bash", "-n", str(TERMUX_DIR / name)],
                capture_output=True, text=True,
            )
            assert proc.returncode == 0, f"{name}: {proc.stderr}"

    def test_install_does_not_install_native_deps(self):
        text = (TERMUX_DIR / "install.sh").read_text(encoding="utf-8")
        # Only the real install commands matter; the script mentions these names
        # in a comment explaining that it does *not* install them.
        install_lines = [
            line for line in text.splitlines()
            if line.strip().startswith(("pip install", "pkg install"))
        ]
        joined = " ".join(install_lines).lower()
        for forbidden in ("fastapi", "pydantic", "uvloop", "httptools"):
            assert forbidden not in joined, (
                f"install.sh no debe instalar {forbidden}"
            )
        # And it must pin SQLAlchemy to a pure wheel.
        assert "--only-binary :all:" in joined
        assert "sqlalchemy" in joined

    def test_stop_uses_specific_pattern_not_generic_python(self):
        text = (TERMUX_DIR / "stop.sh").read_text(encoding="utf-8")
        assert "portal_server.py" in text
        assert 'pkill -f "python"' not in text
        assert "pkill -f python" not in text


# --------------------------------------------------------------------------- #
# 2. The functional self-test script really works
# --------------------------------------------------------------------------- #
class TestSelftestScript:
    def test_selftest_has_no_third_party_imports(self):
        text = SELFTEST.read_text(encoding="utf-8")
        for mod in ("import requests", "import httpx", "import pytest"):
            assert mod not in text, f"portal_selftest.py no debe usar {mod}"

    def test_selftest_passes_against_running_server(self, running_portal):
        proc = subprocess.run(
            [sys.executable, str(SELFTEST),
             "--base-url", f"http://127.0.0.1:{running_portal}"],
            capture_output=True, text=True, timeout=60,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "0 fallos" in proc.stdout

    def test_selftest_reports_failure_when_server_absent(self):
        port = _free_port()
        proc = subprocess.run(
            [sys.executable, str(SELFTEST), "--base-url", f"http://127.0.0.1:{port}"],
            capture_output=True, text=True, timeout=60,
        )
        assert proc.returncode == 1
        # A clear line, not a traceback wall, on a phone screen.
        assert "No se puede conectar" in proc.stdout
        assert "Traceback" not in proc.stdout + proc.stderr


# --------------------------------------------------------------------------- #
# 3. The package: contents, secrets, manifest
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def package():
    if not PACKAGE.is_file():
        subprocess.run([sys.executable, str(PACKAGER)], check=True,
                       cwd=str(ROOT), capture_output=True)
    assert PACKAGE.is_file(), "el paquete no se genero"
    return PACKAGE


class TestPackageContents:
    def test_package_has_runner_and_selftest(self, package):
        names = zipfile.ZipFile(package).namelist()
        assert any(n.endswith("/portal_server.py") for n in names)
        assert any(n.endswith("/portal_selftest.py") for n in names)

    def test_package_has_all_termux_scripts(self, package):
        names = zipfile.ZipFile(package).namelist()
        for name in SCRIPTS:
            assert any(n.endswith("/" + name) for n in names), f"falta {name}"

    def test_package_has_manifest(self, package):
        names = zipfile.ZipFile(package).namelist()
        assert any(n.endswith("/MANIFEST.txt") for n in names)

    def test_shell_scripts_are_executable_in_zip(self, package):
        for info in zipfile.ZipFile(package).infolist():
            if info.filename.endswith(".sh"):
                mode = info.external_attr >> 16
                assert mode & 0o111, f"{info.filename} no es ejecutable"

    def test_package_excludes_forbidden_files(self, package):
        for info in zipfile.ZipFile(package).infolist():
            name = info.filename
            assert "__pycache__" not in name
            assert not name.endswith((".pyc", ".db", ".env", ".jks", ".keystore",
                                      ".pem", ".key"))

    def test_package_has_no_secrets(self, package):
        z = zipfile.ZipFile(package)
        patterns = {
            "clave privada": re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
            "clave asignada": re.compile(
                rb"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*"
                rb"['\"][A-Za-z0-9_\-]{16,}['\"]"),
            "AWS": re.compile(rb"AKIA[0-9A-Z]{16}"),
        }
        for name in z.namelist():
            data = z.read(name)
            for label, pat in patterns.items():
                assert not pat.search(data), f"{label} en {name}"

    def test_package_has_no_wildcard_bind(self, package):
        # The mission forbids 0.0.0.0 anywhere in the mobile kit.
        z = zipfile.ZipFile(package)
        for name in z.namelist():
            assert b"0.0.0.0" not in z.read(name), f"0.0.0.0 en {name}"

    def test_manifest_matches_shipped_bytes(self, package):
        z = zipfile.ZipFile(package)
        manifest_name = next(n for n in z.namelist() if n.endswith("/MANIFEST.txt"))
        prefix = manifest_name[: -len("MANIFEST.txt")]
        text = z.read(manifest_name).decode("utf-8")
        listed: dict[str, str] = {}
        for line in text.splitlines():
            if not line or line.startswith("#"):
                continue
            digest, _, rel = line.partition("  ")
            listed[rel] = digest
        for name in z.namelist():
            if name.endswith("/MANIFEST.txt"):
                continue
            rel = name[len(prefix):]
            assert rel in listed, f"{rel} no aparece en el manifiesto"
            actual = hashlib.sha256(z.read(name)).hexdigest()
            assert actual == listed[rel], f"hash del manifiesto no coincide: {rel}"


# --------------------------------------------------------------------------- #
# 4. The extracted package runs autonomously
# --------------------------------------------------------------------------- #
class TestExtractedPackage:
    def test_extracted_package_serves_public_only(self, package, tmp_path):
        dest = tmp_path / "extract"
        with zipfile.ZipFile(package) as z:
            z.extractall(dest)
        root = dest / "likes999-termux-portal"
        assert root.is_dir()

        port = _free_port()
        env = {k: v for k, v in os.environ.items() if not k.startswith("LIKES999_")}
        log = open(tmp_path / "pkg.log", "w")
        proc = subprocess.Popen(
            [sys.executable, str(root / "portal_server.py"),
             "--port", str(port), "--db", str(tmp_path / "pkg.db")],
            cwd=str(root), env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(40):
                try:
                    if _http(port, "GET", "/health")[0] == 200:
                        break
                except OSError:
                    time.sleep(0.25)
            else:
                raise AssertionError("el paquete extraido no arranco")

            for path in ("/", "/portal", "/privacidad", "/health"):
                assert _http(port, "GET", path)[0] == 200, path
            for path in ("/admin", "/api/requests", "/docs", "/openapi.json"):
                assert _http(port, "GET", path)[0] == 404, path

            status, body = _http(port, "POST", "/portal/solicitud",
                                 {"uid": "999000077", "region": "SAC",
                                  "consent": "true"})
            assert status == 200
            token = re.search(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])", body).group(0)
            assert _http(port, "POST", "/portal/consulta", {"token": token})[0] == 200
            assert _http(port, "POST", "/portal/retirar", {"token": token})[0] == 200
            assert _http(port, "POST", "/portal/consulta", {"token": token})[0] == 404
        finally:
            proc.terminate()
            proc.wait(timeout=10)
