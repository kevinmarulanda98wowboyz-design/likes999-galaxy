"""Mission 19 regression tests: hardening fixes to the portal runner.

Each test here pins one fix from the Mission 19 audit so a future change cannot
silently reintroduce the defect. They are behavioural: the runner is started as a
real subprocess and driven over real HTTP, and its stderr log is read from disk.

Fixes covered:

* F-M19-1  the HTTP log must never record the query string (a tracking token can
           arrive as ``?token=...`` and would otherwise be persisted in plaintext);
* F-M19-6  every response must carry ``X-Frame-Options`` and a deny-by-default
           ``Content-Security-Policy`` (the pages have no scripts and no external
           resources, so the strict policy is free to apply).

The bandit-gate scope fix (F-M19-2) is covered by test_m19_bandit_gate.py.
"""

from __future__ import annotations

import http.client
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
RUNNER = BACKEND / "scripts" / "portal_server.py"


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _raw(port: int, method: str, path: str, form: dict | None = None):
    """Return (status, headers dict, body text) for one request."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        body = None
        headers = {}
        if form is not None:
            body = urllib.parse.urlencode(form)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        return resp.status, dict(resp.getheaders()), resp.read().decode("utf-8", "replace")
    finally:
        conn.close()


@pytest.fixture()
def portal(tmp_path):
    port = _free_port()
    db = os.path.join(tmp_path, "portal.db")
    log_path = os.path.join(tmp_path, "server.log")
    env = {k: v for k, v in os.environ.items() if not k.startswith("LIKES999_")}
    log = open(log_path, "w")
    proc = subprocess.Popen(
        [sys.executable, str(RUNNER), "--port", str(port), "--db", db],
        cwd=str(BACKEND), env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    for _ in range(40):
        try:
            if _raw(port, "GET", "/health")[0] == 200:
                break
        except OSError:
            pass
        time.sleep(0.25)
    else:
        proc.terminate()
        raise RuntimeError("el servidor no arranco")
    try:
        yield port, log_path
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        log.close()


# --------------------------------------------------------------------------- #
# F-M19-1: the log never records the query string
# --------------------------------------------------------------------------- #
class TestLogHasNoQueryString:
    def test_token_in_query_is_not_logged(self, portal):
        port, log_path = portal
        secret = "SECRETTOKEN_M19_should_never_be_logged_0123456789"
        # A token arriving in the query string must not be persisted.
        status, _, _ = _raw(port, "GET", f"/portal/consulta?token={secret}")
        assert status == 200
        time.sleep(0.5)
        logged = Path(log_path).read_text(encoding="utf-8", errors="replace")
        assert secret not in logged, "el token acabo en el registro"
        assert "token=" not in logged, "la cadena de consulta acabo en el registro"
        # The route itself is still logged, so the log stays useful.
        assert "/portal/consulta" in logged

    def test_uid_in_query_is_not_logged(self, portal):
        port, log_path = portal
        status, _, _ = _raw(port, "GET", "/nope?uid=999000123")
        assert status == 404
        time.sleep(0.5)
        logged = Path(log_path).read_text(encoding="utf-8", errors="replace")
        assert "999000123" not in logged, "el UID acabo en el registro"


# --------------------------------------------------------------------------- #
# F-M19-6: hardening headers are present on every response
# --------------------------------------------------------------------------- #
class TestSecurityHeaders:
    def test_frame_and_csp_headers_on_pages(self, portal):
        port, _ = portal
        for path in ("/", "/portal", "/privacidad", "/health"):
            status, headers, _ = _raw(port, "GET", path)
            assert status == 200, path
            assert headers.get("X-Frame-Options") == "DENY", path
            csp = headers.get("Content-Security-Policy", "")
            assert "default-src 'none'" in csp, path
            assert "frame-ancestors 'none'" in csp, path

    def test_frame_and_csp_headers_on_404(self, portal):
        port, _ = portal
        status, headers, _ = _raw(port, "GET", "/admin")
        assert status == 404
        assert headers.get("X-Frame-Options") == "DENY"
        assert "default-src 'none'" in headers.get("Content-Security-Policy", "")

    def test_nosniff_and_referrer_still_present(self, portal):
        port, _ = portal
        _, headers, _ = _raw(port, "GET", "/health")
        assert headers.get("X-Content-Type-Options") == "nosniff"
        assert headers.get("Referrer-Policy") == "no-referrer"


# --------------------------------------------------------------------------- #
# The hardening did not change behaviour: admin/API still absent, flow intact
# --------------------------------------------------------------------------- #
class TestBehaviourUnchanged:
    def test_admin_and_api_still_404(self, portal):
        port, _ = portal
        for path in ("/admin", "/api/requests", "/docs", "/redoc", "/openapi.json"):
            assert _raw(port, "GET", path)[0] == 404, path

    def test_full_flow_still_works(self, portal):
        port, _ = portal
        status, _, body = _raw(port, "POST", "/portal/solicitud",
                               {"uid": "999000555", "region": "BR", "consent": "true"})
        assert status == 200
        import re
        token = re.search(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])", body).group(0)
        assert _raw(port, "POST", "/portal/consulta", {"token": token})[0] == 200
        assert _raw(port, "POST", "/portal/retirar", {"token": token})[0] == 200
        assert _raw(port, "POST", "/portal/consulta", {"token": token})[0] == 404
