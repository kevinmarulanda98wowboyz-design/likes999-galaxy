"""Mission 17 tests: the minimal Termux/Android public-portal runner.

``scripts/portal_server.py`` serves only the public portal using the standard
library HTTP server and the *real* project modules for validation, consent,
tokens, lookup, withdrawal and provider honesty. It exists because the full
stack needs pydantic-core, which has no Android (Bionic) wheel.

These tests start the runner as a real subprocess (the same way a phone would)
and drive it over real HTTP. Nothing is mocked: the assertions are about the
running process. All UIDs and IPs are synthetic.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
RUNNER = BACKEND / "scripts" / "portal_server.py"

#: 43-char urlsafe token (32 bytes), as produced by the real portal.
TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])")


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
            import urllib.parse

            body = urllib.parse.urlencode(form)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", "replace")
    finally:
        conn.close()


@pytest.fixture()
def portal():
    """Start the runner on a loopback port with a throwaway database."""
    port = _free_port()
    tmp = tempfile.mkdtemp(prefix="likes999-m17-")
    db = os.path.join(tmp, "portal.db")
    env = dict(os.environ)
    # A clean environment: no inherited admin credentials or provider overrides.
    for key in list(env):
        if key.startswith("LIKES999_"):
            env.pop(key)
    log = open(os.path.join(tmp, "server.log"), "w")
    proc = subprocess.Popen(
        [sys.executable, str(RUNNER), "--port", str(port), "--db", db],
        cwd=str(BACKEND), env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(40):
            try:
                status, _ = _http(port, "GET", "/health")
                if status == 200:
                    break
            except Exception:
                time.sleep(0.25)
        else:
            log.flush()
            with open(os.path.join(tmp, "server.log")) as fh:
                raise AssertionError(f"runner did not start:\n{fh.read()}")
        yield port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()


class TestPublicSurfaceReachable:
    def test_public_pages_ok(self, portal):
        for path in ("/", "/portal", "/privacidad", "/portal/consulta", "/health"):
            status, _ = _http(portal, "GET", path)
            assert status == 200, path

    def test_health_is_honest(self, portal):
        _, body = _http(portal, "GET", "/health")
        data = json.loads(body)
        assert data["dry_run"] is True
        assert data["provider"] == "simulated"
        assert data["database"] == "<oculto>"
        assert data["surface"] == "public-portal-only"


class TestPrivilegedRoutesDoNotExist:
    """Not merely blocked: the admin/API/docs routes are not registered at all."""

    @pytest.mark.parametrize(
        "path",
        ["/admin", "/admin/login", "/api/requests", "/api/followers",
         "/docs", "/redoc", "/openapi.json"],
    )
    def test_privileged_paths_404(self, portal, path):
        status, _ = _http(portal, "GET", path)
        assert status == 404, path

    def test_admin_post_404(self, portal):
        status, _ = _http(portal, "POST", "/admin/login",
                          {"username": "admin", "password": "x"})
        assert status == 404


class TestPublicFlowOverHTTP:
    def test_register_lookup_withdraw(self, portal):
        # Register with explicit consent.
        status, body = _http(
            portal, "POST", "/portal/solicitud",
            {"uid": "999000001", "region": "BR", "consent": "true"},
        )
        assert status == 200
        match = TOKEN_RE.search(body)
        assert match, "no token in registration response"
        token = match.group(0)

        # Look it up: visible only through the token.
        status, body = _http(portal, "POST", "/portal/consulta", {"token": token})
        assert status == 200
        assert "999000001" in body

        # Withdraw: data is erased and the token stops working.
        status, body = _http(portal, "POST", "/portal/retirar", {"token": token})
        assert status == 200
        status, _ = _http(portal, "POST", "/portal/consulta", {"token": token})
        assert status == 404

    def test_isolation_between_participants(self, portal):
        _, body_a = _http(portal, "POST", "/portal/solicitud",
                          {"uid": "999000001", "region": "BR", "consent": "true"})
        _, body_b = _http(portal, "POST", "/portal/solicitud",
                          {"uid": "999000002", "region": "US", "consent": "true"})
        token_a = TOKEN_RE.search(body_a).group(0)
        token_b = TOKEN_RE.search(body_b).group(0)
        assert token_a != token_b

        _, page_a = _http(portal, "POST", "/portal/consulta", {"token": token_a})
        _, page_b = _http(portal, "POST", "/portal/consulta", {"token": token_b})
        assert "999000001" in page_a and "999000002" not in page_a
        assert "999000002" in page_b and "999000001" not in page_b

    def test_unknown_token_404(self, portal):
        status, _ = _http(portal, "POST", "/portal/consulta",
                          {"token": "A" * 43})
        assert status == 404

    def test_consent_required(self, portal):
        status, _ = _http(portal, "POST", "/portal/solicitud",
                          {"uid": "999000003", "region": "BR"})
        assert status == 400

    def test_invalid_uid_rejected(self, portal):
        status, _ = _http(portal, "POST", "/portal/solicitud",
                          {"uid": "abc", "region": "BR", "consent": "true"})
        assert status == 400

    def test_no_provider_is_reported_honestly(self, portal):
        # With no authorized provider, a registration is accepted in test mode
        # but the page must not claim a delivery.
        status, body = _http(portal, "POST", "/portal/solicitud",
                             {"uid": "999000004", "region": "BR", "consent": "true"})
        assert status == 200
        assert "Sin confirmacion" in body
        assert "no disponible" in body.lower()


class TestRefusesUnsafeConfiguration:
    def test_forces_dry_run_even_if_env_asks_otherwise(self):
        """The safety is a force, not a default: a hostile shell cannot undo it."""
        env = dict(os.environ)
        for key in list(env):
            if key.startswith("LIKES999_"):
                env.pop(key)
        env["LIKES999_DRY_RUN"] = "false"
        env["LIKES999_PROVIDER"] = "real-provider"
        port = _free_port()
        tmp = tempfile.mkdtemp(prefix="likes999-m17-force-")
        log = open(os.path.join(tmp, "server.log"), "w")
        proc = subprocess.Popen(
            [sys.executable, str(RUNNER), "--port", str(port),
             "--db", os.path.join(tmp, "p.db")],
            cwd=str(BACKEND), env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(40):
                try:
                    status, body = _http(port, "GET", "/health")
                    if status == 200:
                        break
                except Exception:
                    time.sleep(0.25)
            else:
                raise AssertionError("runner did not start")
            data = json.loads(body)
            assert data["dry_run"] is True
            assert data["provider"] == "simulated"
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            log.close()

    def test_refuses_non_loopback_host(self):
        env = dict(os.environ)
        for key in list(env):
            if key.startswith("LIKES999_"):
                env.pop(key)
        proc = subprocess.run(
            [sys.executable, str(RUNNER), "--host", "192.168.1.10", "--port",
             str(_free_port())],
            cwd=str(BACKEND), env=env, capture_output=True, text=True, timeout=30,
        )
        assert proc.returncode != 0
        assert "loopback" in (proc.stderr + proc.stdout).lower()


class TestPackageContents:
    """The shipped package must contain the portal and nothing privileged."""

    def test_package_excludes_admin_and_secrets(self):
        import importlib.util

        builder = BACKEND.parent / "scripts" / "build-termux-package.py"
        spec = importlib.util.spec_from_file_location("m17_builder", builder)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        out, manifest = module.build()
        names = [arc for arc, _ in manifest]

        # The privileged modules are absent by construction.
        forbidden = {"app/main.py", "app/security.py", "app/panel.py", "app/api.py"}
        assert not any(Path(n).name in {Path(f).name for f in forbidden} for n in names)
        # The entry point and the portal modules are present.
        assert any(n.endswith("portal_server.py") for n in names)
        assert any(n.endswith("app/public_portal.py") for n in names)
        # No databases, no env files, no compiled artifacts.
        for n in names:
            assert not n.endswith((".db", ".env", ".pyc", ".key", ".pem", ".jks"))
            assert "__pycache__" not in n
