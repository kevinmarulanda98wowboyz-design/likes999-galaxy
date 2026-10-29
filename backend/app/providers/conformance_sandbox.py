"""An in-process conformance sandbox: a reference implementation of the contract.

This is **not** a like service and it is **not** wired into the application. It
is a local test double that implements exactly the contract in
:mod:`app.providers.conformance`, so the HTTP transport can be exercised over a
real socket (``http.server`` on ``127.0.0.1``) without any external host, key or
account. It lets us prove the transport speaks the documented protocol end to
end, and it is the fixture a real, authorized service must match.

It deliberately implements the *adversarial* cases too, because those are where
the transport must refuse: a 200 with an error body, a 429, a 401, a 5xx, and a
counter that does not move after an accepted dispatch.

Security notes: it binds to ``127.0.0.1`` only, requires the ``x-api-key``
header, stores nothing on disk, and is started and stopped inside a test.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DEFAULT_KEY = "sandbox-key-not-a-secret"
DEFAULT_UID = "123456789"


class SandboxState:
    """Mutable state shared with the request handler."""

    def __init__(
        self,
        *,
        api_key: str = DEFAULT_KEY,
        uid: str = DEFAULT_UID,
        likes: int = 1000,
        regions: tuple[str, ...] = ("BR",),
        mode: str = "ok",
        delta: int | None = None,
    ) -> None:
        self.api_key = api_key
        self.uid = uid
        self.likes = likes
        self.regions = tuple(regions)
        self.mode = mode
        #: When set, the counter rises by this much instead of by ``amount``.
        self.delta = delta
        self.dispatch_calls: list[str] = []
        self.seen_operation_ids: set[str] = set()


class _Handler(BaseHTTPRequestHandler):
    state: SandboxState  # injected on the server instance

    def log_message(self, *args):  # silence the default stderr logging
        pass

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        return self.headers.get("x-api-key") == self.state.api_key

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path != "/v1/counter":
            self._send(404, {"error": "NOT_FOUND"})
            return
        if not self._authorized():
            self._send(401, {"success": False, "error": "AUTH_001"})
            return
        if self.state.mode == "read_fail":
            self._send(503, {"error": "DOWN"})
            return
        uid = (query.get("uid") or [""])[0]
        region = (query.get("region") or [""])[0]
        if region not in self.state.regions:
            self._send(200, {"success": False, "error": "REGION_NOT_SUPPORTED"})
            return
        self._send(200, {"likes": self.state.likes, "uid": uid, "region": region})

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        url = urlparse(self.path)
        if url.path != "/v1/like":
            self._send(404, {"error": "NOT_FOUND"})
            return
        if not self._authorized():
            # 200 with an error body: the transport must read it as a rejection.
            self._send(200, {"success": False, "error": "AUTH_001"})
            return

        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self._send(200, {"success": False, "error": "BAD_JSON"})
            return

        op_id = self.headers.get("x-operation-id") or ""
        amount = int(body.get("amount") or 0)
        self.state.dispatch_calls.append(op_id)

        if self.state.mode == "rate_limited":
            self._send(429, {"error": "RATE_LIMIT"})
            return
        if self.state.mode == "server_error":
            self._send(503, {"error": "DOWN"})
            return
        if self.state.mode == "timeout":
            # Close without responding: the client sees a transport failure.
            self.wfile.close()
            return
        if self.state.mode == "no_increase":
            self._send(
                200,
                {"success": True, "request_id": f"req-{len(self.state.dispatch_calls)}"},
            )
            return
        if self.state.mode == "no_request_id":
            self.state.likes += self.state.delta if self.state.delta is not None else amount
            self._send(200, {"success": True, "likes_enviados": amount})
            return
        if op_id and op_id in self.state.seen_operation_ids:
            # Deduplicate: accepted, but the counter is not moved again.
            self._send(
                200,
                {"success": True, "request_id": f"req-{len(self.state.dispatch_calls)}"},
            )
            return
        if op_id:
            self.state.seen_operation_ids.add(op_id)
        self.state.likes += self.state.delta if self.state.delta is not None else amount
        self._send(
            200,
            {
                "success": True,
                "request_id": f"req-{len(self.state.dispatch_calls)}",
                "likes_enviados": amount,
            },
        )


class ConformanceSandbox:
    """Context manager that runs the reference service on a free local port."""

    def __init__(self, state: SandboxState | None = None) -> None:
        self.state = state or SandboxState()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def __enter__(self) -> "ConformanceSandbox":
        handler = type("_BoundHandler", (_Handler,), {"state": self.state})
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)

    @property
    def base_url(self) -> str:
        if self._server is None:
            raise RuntimeError("el sandbox no se ha iniciado")
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"
