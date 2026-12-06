#!/usr/bin/env python3
"""Build the minimal Termux/Android test package for the public portal.

The package contains exactly the modules the public portal needs at runtime (the
import closure measured from the real code, plus this runner and its README).
Nothing else: no admin module, no tests, no databases, no .env, no secrets.

Reproducible: fixed timestamps, sorted file list, deterministic zip.

Usage::

    python scripts/build-termux-package.py
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
OUT = DIST / "LIKES999-termux-portal.zip"

#: Exactly the modules in the public portal's import closure, traced by running
#: the portal and recording which `app.*` files Python loaded. Keeping the list
#: explicit (rather than globbing `app/`) is what guarantees the admin panel and
#: the API surface are absent, not merely unreachable.
APP_MODULES = [
    "app/__init__.py",
    "app/adsense.py",
    "app/banners.py",
    "app/brand.py",
    "app/chrome.py",
    "app/config.py",
    "app/db.py",
    "app/demo_seed.py",
    "app/dispatch_state.py",
    "app/domain.py",
    "app/event_trace.py",
    "app/evidence.py",
    "app/hof_style.py",
    "app/html.py",
    "app/premium_aaa.py",
    "app/premium_frames.py",
    "app/premium_panels.py",
    "app/premium_social.py",
    "app/privacy.py",
    "app/api_keys.py",
    "app/providers/__init__.py",
    "app/providers/base.py",
    "app/providers/capabilities.py",
    "app/providers/conformance.py",
    "app/providers/discovery.py",
    "app/providers/gateway.py",
    "app/providers/native.py",
    "app/providers/normalization_pipeline.py",
    "app/providers/profile.py",
    "app/providers/region_map.py",
    "app/providers/remote_profile.py",
    "app/providers/response_schema.py",
    "app/providers/player_info.py",
    "app/providers/key_provenance.py",
    "app/providers/clan_method.py",
    "app/providers/simulated.py",
    "app/providers/template.py",
    "app/operation_state.py",
    "app/public_portal.py",
    "app/ratelimit.py",
    "app/seed.py",
    "app/service.py",
    "app/shared_state.py",
    "app/validation.py",
    "app/views.py",
]

EXTRA = [
    ("backend/scripts/portal_server.py", "portal_server.py"),
    ("backend/scripts/portal_selftest.py", "portal_selftest.py"),
    ("packaging/termux/README.txt", "README.txt"),
    ("packaging/termux/install.sh", "install.sh"),
    ("packaging/termux/start.sh", "start.sh"),
    ("packaging/termux/status.sh", "status.sh"),
    ("packaging/termux/selftest.sh", "selftest.sh"),
    ("packaging/termux/stop.sh", "stop.sh"),
    ("packaging/termux/cleanup.sh", "cleanup.sh"),
]

#: Never ship these, even if a path above were wrong.
FORBIDDEN_NAMES = {".env", "local.properties", "likes999.db"}
FORBIDDEN_SUFFIXES = {".db", ".jks", ".keystore", ".pem", ".key", ".pyc"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build() -> tuple[Path, list[tuple[str, str]]]:
    DIST.mkdir(exist_ok=True)
    entries: list[tuple[str, bytes]] = []

    for rel in APP_MODULES:
        src = ROOT / "backend" / rel
        entries.append((f"likes999-termux-portal/{rel}", src.read_bytes()))
    for src_rel, arc in EXTRA:
        src = ROOT / src_rel
        entries.append((f"likes999-termux-portal/{arc}", src.read_bytes()))

    # Safety net: refuse to write a package containing anything forbidden.
    for arc, _ in entries:
        name = Path(arc).name
        if name in FORBIDDEN_NAMES or Path(arc).suffix in FORBIDDEN_SUFFIXES:
            raise SystemExit(f"Refusing to package forbidden file: {arc}")

    entries.sort(key=lambda e: e[0])

    # Manifest of contents and hashes, generated from the very bytes we ship, so
    # it can never list a stale hash. Uses the path *inside* the package, not the
    # bare filename: two packages can both contain an ``__init__.py``, and a
    # basename would make the manifest ambiguous. Written last so it is not
    # listed in itself.
    prefix = "likes999-termux-portal/"
    manifest_lines = [
        "# LIKES 999 GALAXY - contenido del paquete de prueba (Termux/Android)",
        f"# Archivos: {len(entries)}",
        "# Verifica con:  sha256sum -c MANIFEST.txt",
        "#",
    ]
    for arc, data in entries:
        manifest_lines.append(f"{sha256(data)}  {arc[len(prefix):]}")
    manifest_bytes = ("\n".join(manifest_lines) + "\n").encode("utf-8")
    entries.append(("likes999-termux-portal/MANIFEST.txt", manifest_bytes))

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for arc, data in entries:
            info = zipfile.ZipInfo(arc, date_time=(2026, 10, 28, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            # Shell scripts must be executable once extracted on the phone.
            info.external_attr = (0o755 if arc.endswith(".sh") else 0o644) << 16
            zf.writestr(info, data)

    manifest = [(arc, sha256(data)) for arc, data in entries]
    return OUT, manifest


def main() -> int:
    out, manifest = build()
    print(f"Paquete: {out}")
    print(f"SHA-256: {sha256(out.read_bytes())}")
    print(f"Tamano:  {out.stat().st_size} bytes")
    print(f"Archivos: {len(manifest)}")
    for arc, digest in manifest:
        print(f"  {digest[:16]}  {arc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
