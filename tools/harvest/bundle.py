#!/usr/bin/env python3
"""Extrae constantes públicas de los bundles de una superficie.

Solo lee assets que el navegador ya descarga (HTML y JavaScript público). No
envía credenciales ni ejecuta el sitio. Los valores completos se guardan en
``drafts/harvest/`` (ignorado por git) para poder importarlos al ``KeyPool``;
la salida de consola siempre va enmascarada.

Uso:
    python3 tools/harvest/bundle.py
    python3 tools/harvest/bundle.py https://likesffx.com --keypool
    python3 tools/harvest/bundle.py --url https://likesff.app --out-dir drafts/harvest
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
DRAFTS_ROOT = REPO_ROOT / "drafts"
DEFAULT_URLS = (
    "https://likeff.app",
    "https://likesff.app",
    "https://limitelike.app",
    "https://likesffx.com",
)
UA = (
    "Mozilla/5.0 (Linux; Android 13; SM-A155F) AppleWebKit/537.36 "
    "Chrome/120 Mobile Safari/537.36"
)
MAX_BYTES = 2_500_000

PATTERNS = {
    "supabase_jwt": re.compile(
        r"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\.[A-Za-z0-9_-]{30,}\.[A-Za-z0-9_-]{20,}"
    ),
    "supabase_publishable": re.compile(r"sb_publishable_[A-Za-z0-9_-]{10,}"),
    "firebase_key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "supabase_url": re.compile(r"https://[a-z]{20}\.supabase\.co"),
    "worker": re.compile(r"https://[A-Za-z0-9.-]+\.workers\.dev[^\"'\s]*"),
    "turnstile": re.compile(r"0x4AAAAAA[A-Za-z0-9_-]{10,}"),
    "fn_path": re.compile(r"functions/v1/[a-z0-9-]+"),
    "api_path": re.compile(r"/api/[A-Za-z0-9_./?=&-]{2,120}"),
    "public_url": re.compile(
        r"https://[A-Za-z0-9.-]+\.(?:app|com|online|dev|net|io)(?:/[A-Za-z0-9_./?=&%-]{0,120})?"
    ),
}
PROVIDER_BY_HOST = {
    "likesff.app": "likesff",
    "limitelike.app": "limitelike",
    "likesffx.com": "likesffx",
    "likeff.app": "likeff",
    "likeff.com": "likeff",
    "lalcekeemliomyugxfvx.supabase.co": "likeff",
}


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def mask(value: str) -> str:
    text = str(value or "")
    if not text:
        return ""
    if len(text) <= 8:
        return "***"
    return f"{text[:4]}…{text[-4:]}"


def fetch(url: str, *, timeout: float = 25.0) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
            body = response.read(MAX_BYTES)
            charset = response.headers.get_content_charset() or "utf-8"
            return int(response.status), body.decode(charset, "replace")
    except Exception as exc:
        return int(getattr(exc, "code", 0) or 0), ""


def bundles(html: str, base: str) -> list[str]:
    out: list[str] = []
    for match in re.finditer(r'<script[^>]+src=["\']([^"\']+)["\']', html):
        url = match.group(1)
        out.append(url if url.startswith("http") else urllib.parse.urljoin(base, url))
    for match in re.finditer(r'["\'](/assets/[^"\']+\.js)["\']', html):
        out.append(urllib.parse.urljoin(base, match.group(1)))
    return list(dict.fromkeys(out))


def extract(text: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for name, pattern in PATTERNS.items():
        values = sorted(set(pattern.findall(text or "")))
        if name == "api_path":
            # La ruta pública basta; nunca arrastramos query strings al pool.
            values = sorted({value.split("?", 1)[0] for value in values})
        if values:
            found[name] = values
    return found


def _merge(target: dict[str, list[str]], extra: dict[str, list[str]]) -> None:
    for name, values in extra.items():
        bucket = target.setdefault(name, [])
        for value in values:
            if value not in bucket:
                bucket.append(value)


def provider_for(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower()
    for candidate, provider in PROVIDER_BY_HOST.items():
        if host == candidate or host.endswith("." + candidate):
            return provider
    return ""


def harvest(
    url: str,
    *,
    fetcher: Callable[[str], tuple[int, str]] = fetch,
    max_bundles: int = 25,
) -> dict:
    base = url.rstrip("/")
    status, html = fetcher(base)
    report: dict = {
        "url": base,
        "host": urllib.parse.urlparse(base).netloc.lower(),
        "provider": provider_for(base),
        "status": status,
        "bundles": [],
        "found": {},
        "error": "",
    }
    if status != 200 or not html:
        report["error"] = f"http_{status}" if status else "sin_respuesta"
        return report
    _merge(report["found"], extract(html))
    js_urls = bundles(html, base)[: max(0, int(max_bundles))]
    report["bundles"] = js_urls
    for js_url in js_urls:
        js_status, body = fetcher(js_url)
        if js_status != 200 or not body:
            continue
        _merge(report["found"], extract(body))
    report["found"] = {
        name: sorted(set(values)) for name, values in report["found"].items()
    }
    return report


def masked_report(report: dict) -> dict:
    found = {
        name: [mask(value) for value in values]
        for name, values in (report.get("found") or {}).items()
    }
    return {
        "url": report.get("url"),
        "provider": report.get("provider"),
        "status": report.get("status"),
        "error": report.get("error", ""),
        "bundles": len(report.get("bundles") or []),
        "found": found,
    }


def write_report(report: dict, out_dir: str | Path = DRAFTS_ROOT / "harvest") -> Path:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    stamp = _now().strftime("%Y%m%dT%H%M%SZ")
    host = str(report.get("host") or "sitio").replace(":", "_")
    path = target / f"{host}-{stamp}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def import_to_keypool(report: dict, pool) -> dict:
    provider = str(report.get("provider") or "").strip()
    if not provider:
        return {"imported": 0, "reason": "proveedor_desconocido"}
    source = str(report.get("url") or "")
    found = report.get("found") or {}
    imported = 0
    for value in found.get("supabase_jwt", []):
        pool.put(provider, "anon_key", value, source=source)
        pool.put(provider, "supabase_jwt", value, source=source)
        imported += 1
    for value in found.get("supabase_publishable", []):
        pool.put(provider, "anon_key", value, source=source)
        pool.put(provider, "supabase_publishable", value, source=source)
        imported += 1
    for value in found.get("firebase_key", []):
        pool.put(provider, "firebase_key", value, source=source)
        imported += 1
    for value in found.get("turnstile", []):
        pool.put(provider, "turnstile_sitekey", value, source=source)
        imported += 1
    for value in found.get("supabase_url", []):
        pool.put(provider, "supabase_url", value, source=source)
        imported += 1
    for value in found.get("worker", []):
        pool.put(provider, "worker_url", value, source=source)
        imported += 1
    for value in found.get("fn_path", []):
        pool.put(provider, "route", "/" + value.lstrip("/"), source=source)
        imported += 1
    for value in found.get("api_path", []):
        pool.put(provider, "route", value, source=source)
        imported += 1
    return {"imported": imported, "provider": provider}


def _load_keypool(path: str | None):
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from backend.app.wire.keypool import KeyPool  # noqa: E402

    return KeyPool(path or None)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="*", default=list(DEFAULT_URLS))
    parser.add_argument("--url", action="append", default=[])
    parser.add_argument("--out-dir", default=str(DRAFTS_ROOT / "harvest"))
    parser.add_argument("--max-bundles", type=int, default=25)
    parser.add_argument("--timeout", type=float, default=25.0)
    parser.add_argument("--keypool", action="store_true", help="Importa lo hallado al KeyPool")
    parser.add_argument("--keypool-path", default="")
    args = parser.parse_args(argv)
    urls = list(dict.fromkeys([*args.urls, *args.url]))
    if not urls:
        urls = list(DEFAULT_URLS)

    def _fetch(url: str) -> tuple[int, str]:
        return fetch(url, timeout=args.timeout)

    reports = [harvest(url, fetcher=_fetch, max_bundles=args.max_bundles) for url in urls]
    paths: list[str] = []
    for report in reports:
        paths.append(str(write_report(report, args.out_dir)))

    pool = _load_keypool(args.keypool_path) if args.keypool else None
    imports = []
    if pool is not None:
        for report in reports:
            result = import_to_keypool(report, pool)
            if result.get("imported"):
                imports.append(result)

    summary = {
        "generated_at": _now().isoformat(),
        "reports": [masked_report(report) for report in reports],
        "files": paths,
        "keypool": {
            "path": str(pool.path) if pool is not None else "",
            "imports": imports,
            "summary": pool.summary() if pool is not None else None,
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
