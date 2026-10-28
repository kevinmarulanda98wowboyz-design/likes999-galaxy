"""Measure mobile layout via the Chrome DevTools Protocol.

Starts a headless Chromium, loads each URL at each width, and reports:
  * document scrollWidth vs viewport width (horizontal overflow);
  * any element wider than the viewport (the usual cause of overflow);
  * tap-target sizes for buttons/links/inputs (WCAG 2.5.8 asks for >= 24px).

Usage: python scripts/mobile_audit.py [base_url]
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
import time
import urllib.request

import websockets

WIDTHS = [360, 390, 400]
PATHS = ["/portal", "/portal/consulta", "/admin/login", "/admin", "/admin/participantes", "/admin/solicitudes"]

MEASURE_JS = r"""
(() => {
  const de = document.documentElement;
  const vw = de.clientWidth;
  const over = [];
  for (const el of document.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (r.width > vw + 1) {
      over.push({tag: el.tagName, cls: el.className || '', w: Math.round(r.width)});
    }
  }
  const small = [];
  for (const el of document.querySelectorAll('button,a,input,select,textarea')) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    if (r.height < 24) {
      small.push({tag: el.tagName, txt: (el.textContent||'').trim().slice(0,24),
                  h: Math.round(r.height)});
    }
  }
  return JSON.stringify({
    viewport: vw,
    scrollWidth: de.scrollWidth,
    horizontalOverflow: de.scrollWidth > vw + 1,
    overflowingElements: over.slice(0, 8),
    smallTapTargets: small.slice(0, 8),
    forms: document.querySelectorAll('form').length,
    title: document.title || '',
    bodyLen: (document.body && document.body.innerText || '').trim().length,
  });
})()
"""


async def _cdp_measure(ws_url: str, url: str, width: int, cookie: str | None = None) -> dict:
    async with websockets.connect(ws_url, max_size=None) as ws:
        counter = 0

        async def send(method: str, params: dict | None = None) -> dict:
            nonlocal counter
            counter += 1
            mid = counter
            await ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == mid:
                    return msg.get("result", {})

        if cookie:
            name, _, value = cookie.partition("=")
            await send("Network.enable")
            await send("Network.setCookie", {
                "name": name, "value": value, "domain": "127.0.0.1",
                "path": "/", "httpOnly": True,
            })
        await send("Emulation.setDeviceMetricsOverride", {
            "width": width, "height": 900, "deviceScaleFactor": 2, "mobile": True,
        })
        await send("Page.enable")
        await send("Page.navigate", {"url": url})
        await asyncio.sleep(1.5)
        result = await send("Runtime.evaluate", {"expression": MEASURE_JS, "returnByValue": True})
        raw = result.get("result", {}).get("value", "{}")
        return json.loads(raw)


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18082"
    cookie = sys.argv[2] if len(sys.argv) > 2 else None
    port = 9333
    profile = tempfile.mkdtemp()
    proc = subprocess.Popen(
        ["chromium", "--headless", "--no-sandbox", "--disable-gpu",
         f"--remote-debugging-port={port}", f"--user-data-dir={profile}", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        ws_url = None
        for _ in range(40):
            try:
                # The page-level target is the one that exposes Runtime/DOM.
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as r:  # nosec B310 - URL loopback fija (127.0.0.1)
                    targets = json.load(r)
                pages = [t for t in targets if t.get("type") == "page"]
                if pages:
                    ws_url = pages[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            time.sleep(0.25)
        if not ws_url:
            print("no se pudo conectar a chromium")
            return 2

        failures = 0
        for width in WIDTHS:
            for path in PATHS:
                data = asyncio.run(_cdp_measure(ws_url, base + path, width, cookie))
                # A page that never loaded (wrong port, proxy error, connection
                # refused) has an empty body; reporting "OK" for it would be a
                # false pass, so a blank body counts as a failure.
                loaded = bool(data.get("bodyLen", 0)) and bool(data.get("forms", 0))
                if not loaded:
                    failures += 1
                    print(f"[{width}px] {path:22s} SIN CARGAR "
                          f"title={data.get('title','')!r} forms={data.get('forms',0)}")
                    continue
                status = "OK" if not data["horizontalOverflow"] else "OVERFLOW"
                if data["horizontalOverflow"]:
                    failures += 1
                print(f"[{width}px] {path:22s} {status} "
                      f"viewport={data['viewport']} scrollWidth={data['scrollWidth']} "
                      f"forms={data['forms']}")
                if data["overflowingElements"]:
                    for el in data["overflowingElements"]:
                        print(f"    desborda: <{el['tag']} class='{el['cls']}'> w={el['w']}")
                if data["smallTapTargets"]:
                    for el in data["smallTapTargets"]:
                        print(f"    objetivo pequeno: <{el['tag']}> '{el['txt']}' h={el['h']}")
        print("RESULTADO:", "FALLO" if failures else "SIN DESBORDAMIENTO")
        return 1 if failures else 0
    finally:
        proc.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
