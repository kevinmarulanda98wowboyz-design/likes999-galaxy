"""Acuña tokens Turnstile en Chrome headless y los encola en el vault.

TTL 300 s, single-use y ligados al sitekey. No imprime el token.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.wire.vault import VaultKeyMissing, WireVault

DEFAULT_SITEKEY = "0x4AAAAAAGbjJYgLKi_4VJ-W"
DEFAULT_URL = "https://likesffx.com/"
DEFAULT_TTL = 300
DEFAULT_PROFILE = os.path.expanduser("~/.cache/wire-turnstile")


def extract_turnstile_token(page: Any) -> str:
    try:
        token = page.evaluate(
            """() => {
                const el = document.querySelector('input[name="cf-turnstile-response"]');
                if (el && el.value) return el.value;
                if (window.turnstile && window.turnstile.getResponse) {
                    return window.turnstile.getResponse();
                }
                return "";
            }"""
        )
    except Exception:
        return ""
    return str(token or "").strip()


def mint(
    *,
    sitekey: str,
    url: str,
    vault: WireVault,
    user_data_dir: str,
    headless: bool = True,
    timeout_ms: int = 60_000,
    ttl: int = DEFAULT_TTL,
    playwright_factory=None,
) -> dict:
    if playwright_factory is None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return {"status": "sin_playwright", "code": "missing:playwright"}
        playwright_factory = sync_playwright

    token = ""
    with playwright_factory() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir,
            headless=headless,
            args=["--no-sandbox"],
        )
        try:
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_function(
                """() => {
                    const el = document.querySelector('input[name="cf-turnstile-response"]');
                    return (el && el.value) || (window.turnstile && window.turnstile.getResponse && window.turnstile.getResponse());
                }""",
                timeout=timeout_ms,
            )
            token = extract_turnstile_token(page)
        finally:
            context.close()

    if not token:
        return {"status": "sin_token", "code": "sin_token"}
    queued = vault.put_turnstile(sitekey, token, ttl=ttl)
    return {
        "status": "encolado",
        "id": queued["id"],
        "sitekey": sitekey,
        "expires_at": queued["expires_at"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sitekey", default=DEFAULT_SITEKEY)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--vault", default=os.environ.get("LIKES999_WIRE_VAULT", "/tmp/wire_vault/vault.json"))
    parser.add_argument("--user-data-dir", default=DEFAULT_PROFILE)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--no-headless", action="store_true")
    args = parser.parse_args(argv)
    try:
        vault = WireVault(args.vault)
    except VaultKeyMissing:
        print("missing: LIKES999_WIRE_VAULT_KEY")
        return 2
    result = mint(
        sitekey=args.sitekey,
        url=args.url,
        vault=vault,
        user_data_dir=args.user_data_dir,
        headless=not args.no_headless,
        timeout_ms=max(1, args.timeout) * 1000,
    )
    if result["status"] == "sin_playwright":
        print("missing: playwright")
        return 2
    print(f"status={result['status']} sitekey={args.sitekey} id={result.get('id', '')}")
    return 0 if result["status"] == "encolado" else 1


if __name__ == "__main__":
    raise SystemExit(main())
