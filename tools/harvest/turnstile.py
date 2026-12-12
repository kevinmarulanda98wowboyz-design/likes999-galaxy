"""Lee el valor presente en cf-turnstile-response en el navegador (ADR-0010).

python tools/harvest/turnstile.py https://likesffx.com/app
"""
from __future__ import annotations

import asyncio
import sys


async def main(url: str) -> int:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await (await b.new_context()).new_page()
        await pg.goto(url, wait_until="domcontentloaded")
        for _ in range(40):
            try:
                tok = await pg.eval_on_selector('[name="cf-turnstile-response"]', "e => e.value")
            except Exception:
                tok = ""
            if tok:
                print(tok)
                await b.close()
                return 0
            await asyncio.sleep(1)
        await b.close()
        return 2


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python tools/harvest/turnstile.py <url>", file=sys.stderr)
        raise SystemExit(1)
    raise SystemExit(asyncio.run(main(sys.argv[1])))
