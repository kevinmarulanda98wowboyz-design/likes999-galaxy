#!/usr/bin/env python3
"""Extrae requests/responses HTTP del cap.log de Frida.

Uso:
    python3 tools/garena/extract.py cap/cap-*.log cap/endpoint.json
"""

from __future__ import annotations

import glob
import gzip
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

LINE = re.compile(r"\b(REQ|RES)\s+(\S+)\s+(\d+)(?:\s+\(truncado\))?\s+([0-9a-fA-F]+)\s*$")
REQUEST = re.compile(r"^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(\S+)\s+HTTP/\d\.\d", re.I)
RESPONSE = re.compile(r"^HTTP/\d\.\d\s+(\d{3})\b", re.I)


def decode(raw: bytes) -> tuple[bytes, bool]:
    if raw.startswith(b"\x1f\x8b"):
        try:
            return gzip.decompress(raw), True
        except OSError:
            return raw, False
    return raw, False


def split_message(text: str) -> tuple[str, dict[str, str], str]:
    marker = "\r\n\r\n" if "\r\n\r\n" in text else "\n\n"
    head, _, body = text.partition(marker)
    lines = head.replace("\r\n", "\n").split("\n")
    first = lines[0] if lines else ""
    headers: dict[str, str] = {}
    for line in lines[1:]:
        name, sep, value = line.partition(":")
        if sep:
            headers[name.strip().lower()] = value.strip()
    return first, headers, body


def parse_entry(direction: str, key: str, declared: int, raw: bytes) -> dict | None:
    raw, was_gzip = decode(raw)
    text = raw.decode("latin-1", errors="replace")
    first, headers, body = split_message(text)
    method = url = status = None
    if direction == "REQ":
        match = REQUEST.match(first)
        if not match:
            return None
        method, url = match.group(1).upper(), match.group(2)
    else:
        match = RESPONSE.match(first)
        if not match:
            return None
        status = int(match.group(1))

    host = headers.get("host", "")
    if url and url.startswith("/") and host:
        url = f"https://{host}{url}"
    auth = headers.get("authorization", "")
    bearer = auth.split(None, 1)[1] if auth.lower().startswith("bearer ") else ""
    return {
        "direction": direction,
        "key": key,
        "declared_len": declared,
        "gzip": was_gzip,
        "method": method,
        "url": url,
        "status": status,
        "headers": headers,
        "bearer": bearer,
        "x_ga": headers.get("x-ga", ""),
        "x_ga_sv": headers.get("x-ga-sv", ""),
        "x_ga_rv": headers.get("x-ga-rv", ""),
        "body_hex": body.encode("latin-1", errors="replace").hex(),
        "body_text": body[:8192],
    }


def main() -> int:
    if len(sys.argv) < 2:
        print("uso: extract.py <cap.log> [endpoint.json]", file=sys.stderr)
        return 2
    sources = sorted(glob.glob(sys.argv[1]))
    if not sources:
        print(f"sin logs: {sys.argv[1]}", file=sys.stderr)
        return 1
    target = Path(sys.argv[2] if len(sys.argv) > 2 else "cap/endpoint.json")
    target.parent.mkdir(parents=True, exist_ok=True)

    entries = []
    for source in sources:
        for line in Path(source).read_text(errors="replace").splitlines():
            match = LINE.search(line)
            if not match:
                continue
            direction, key, declared, hexbody = match.groups()
            try:
                raw = bytes.fromhex(hexbody)
            except ValueError:
                continue
            parsed = parse_entry(direction, key, int(declared), raw)
            if parsed:
                parsed["source"] = source
                entries.append(parsed)

    bearers = sorted({entry["bearer"] for entry in entries if entry["bearer"]})
    urls = sorted({entry["url"] for entry in entries if entry["url"]})
    x_ga = [entry for entry in entries if entry["x_ga"]]
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": sources,
        "requests": len([entry for entry in entries if entry["direction"] == "REQ"]),
        "responses": len([entry for entry in entries if entry["direction"] == "RES"]),
        "bearers": bearers,
        "urls": urls,
        "x_ga": x_ga,
        "entries": entries,
    }
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{target}: {len(entries)} mensajes, {len(bearers)} bearer(s), {len(urls)} URL(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
