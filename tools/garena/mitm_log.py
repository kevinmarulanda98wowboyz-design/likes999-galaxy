"""Addon de mitmproxy: emite el mismo formato que ssl_capture.js.

Uso:
    mitmdump -p 8080 -s tools/garena/mitm_log.py 2>&1 | tee cap/cap.log
"""

import re

from mitmproxy import http

MAX = 65536
JWT = re.compile(rb"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
SESSION = re.compile(rb"majorlogin|loginbp|freefiremobile|garena", re.I)
OAUTH = re.compile(
    rb"accounts\.google\.com|googleapis\.com|facebook\.com|appleid\.apple\.com|/oauth|id_token",
    re.I,
)
SESSION_HOST = re.compile(r"majorlogin|loginbp|freefiremobile|garena", re.I)
OAUTH_HOST = re.compile(
    r"accounts\.google\.com|googleapis\.com|facebook\.com|appleid\.apple\.com|/oauth", re.I
)
_armed = False


def _classify(raw, host):
    host = host or ""
    session = bool(SESSION_HOST.search(host) or SESSION.search(raw[:4096]))
    oauth = bool(OAUTH_HOST.search(host) or OAUTH.search(raw[:4096]))
    return session, oauth


def _head(msg, first):
    lines = [first]
    for k, v in msg.headers.items():
        lines.append(f"{k}: {v}")
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1", "replace")


def _emit(kind, key, raw, host):
    global _armed
    session, oauth = _classify(raw, host)
    if not _armed and (session or oauth):
        _armed = True
        print("=== ARMADO ===", flush=True)
    if not _armed:
        return
    trunc = len(raw) > MAX
    raw = raw[:MAX]
    suffix = " (truncado)" if trunc else ""
    print(f"{kind} {key} {len(raw)}{suffix} {raw.hex()}", flush=True)
    hit = JWT.search(raw)
    if hit:
        tag = "TOKEN" if session else "OAUTH"
        print(f"{tag} {kind} {key} {hit.group(0).decode()}", flush=True)


def request(flow: http.HTTPFlow) -> None:
    first = f"{flow.request.method} {flow.request.path} HTTP/1.1"
    _emit(
        "REQ",
        flow.id,
        _head(flow.request, first) + (flow.request.raw_content or b""),
        flow.request.pretty_host,
    )


def response(flow: http.HTTPFlow) -> None:
    first = f"HTTP/1.1 {flow.response.status_code} {flow.response.reason}"
    _emit(
        "RES",
        flow.id,
        _head(flow.response, first) + (flow.response.raw_content or b""),
        flow.request.pretty_host,
    )
