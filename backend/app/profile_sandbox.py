"""A local, read-only profile sandbox for the M46 experiments.

It is **not** a like service and it is **not** wired into the application. It is
a local test double that serves the documented read-only profile contract
(``GET /info?uid=&region=``) over a real loopback socket, so the whole read path
—HTTP source, parser, bridge, verification engine— can be exercised without any
external host, key, guest account or player credential.

Its purpose in the experiment is to answer one question honestly: *does the
counter move because we sent likes, or only because the authoritative value
changed?* The sandbox models the authoritative value as an explicit knob
(``state.likes``) that only the experiment sets. Nothing in the read path can
change it, which is exactly the property we must demonstrate: reading never
writes.

Security notes: binds to ``127.0.0.1`` only, requires the ``x-api-key`` header,
stores nothing on disk, and is started and stopped inside the experiment.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DEFAULT_KEY = "profile-sandbox-key-not-a-secret"
DEFAULT_UID = "100000001"


class ProfileSandboxState:
    """Mutable state shared with the request handler."""

    def __init__(
        self,
        *,
        api_key: str = DEFAULT_KEY,
        uid: str = DEFAULT_UID,
        likes: int = 1000,
        region: str = "BR",
        mode: str = "ok",
    ) -> None:
        self.api_key = api_key
        self.uid = uid
        self.likes = likes
        self.region = region
        #: ``ok`` | ``auth`` | ``rate`` | ``error_body`` | ``missing_counter``
        #: | ``not_found`` | ``wrong_account`` | ``wrong_region``
        self.mode = mode
        self.info_calls: int = 0


class _Handler(BaseHTTPRequestHandler):
    state: ProfileSandboxState  # injected on the server instance

    def log_message(self, *args):  # silence the default stderr logging
        pass

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - http.server naming
        parsed = urlparse(self.path)
        if parsed.path != "/info":
            self._send(404, {"success": False, "error": "not found"})
            return
        if self.headers.get("x-api-key") != self.state.api_key:
            self._send(401, {"success": False, "error": "unauthorized", "code": "AUTH_001"})
            return
        if self.state.mode == "auth":
            self._send(200, {"success": False, "error": "Authentication Required", "code": "AUTH_001"})
            return
        if self.state.mode == "rate":
            self._send(200, {"success": False, "message": "rate limit reached", "code": "RATE_429"})
            return
        if self.state.mode == "error_body":
            self._send(200, {"success": False, "error": "something exploded"})
            return

        params = parse_qs(parsed.query)
        uid = (params.get("uid") or [""])[0]
        region = ((params.get("region") or [self.state.region])[0] or "").upper()
        self.state.info_calls += 1

        # A profile the service does not have. The read path must treat this as
        # "no profile", never as a zero counter.
        if self.state.mode == "not_found":
            self._send(404, {"success": False, "error": "player not found"})
            return

        # The service answers about a *different* account than the one asked
        # for. This is the identity mismatch the parser must surface, not hide.
        reported_uid = uid
        if self.state.mode == "wrong_account":
            reported_uid = str(int(uid) + 1) if uid.isdigit() else f"{uid}-x"
        # The service reports a region other than the one requested.
        reported_region = region
        if self.state.mode == "wrong_region":
            reported_region = "US" if region != "US" else "BR"

        basic: dict = {
            "accountId": reported_uid,
            "nickname": f"Sandbox-{reported_uid[-4:]}",
            "region": reported_region,
        }
        if self.state.mode != "missing_counter":
            basic["liked"] = self.state.likes
        self._send(200, {"basicInfo": basic})

    def do_POST(self) -> None:  # noqa: N802 - reject anything that is not a read
        self._send(405, {"success": False, "error": "this sandbox is read-only"})


class ProfileSandbox:
    """A running loopback profile server. Use as a context manager."""

    def __init__(self, state: ProfileSandboxState | None = None) -> None:
        self.state = state or ProfileSandboxState()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> "ProfileSandbox":
        handler = type("_BoundHandler", (_Handler,), {"state": self.state})
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    @property
    def base_url(self) -> str:
        if self._server is None:
            raise RuntimeError("El sandbox no esta iniciado; llama a start() primero.")
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def __enter__(self) -> "ProfileSandbox":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
