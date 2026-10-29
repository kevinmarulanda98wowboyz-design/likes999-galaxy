#!/usr/bin/env python3
"""Build the minimal Termux/Android package for the GALAXY engine (M59).

The package contains exactly the modules the engine needs at runtime (the import
closure measured from the real code, plus the two CLI runners and their README).
Nothing else: no admin module, no tests, no databases, no .env, no secrets.

Reproducible: fixed timestamps, sorted file list, deterministic zip.

Usage::

    python scripts/build-termux-engine.py
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
OUT = DIST / "LIKES999-termux-engine.zip"

#: Exactly the modules in the engine's import closure, measured by importing
#: ``scripts.galaxy_engine`` and recording which ``app.*`` files Python loaded
#: (including the lazily-imported provider package). Keeping the list explicit
#: is what guarantees the admin panel and the API surface are absent, not merely
#: unreachable.
APP_MODULES = [
    "app/__init__.py",
    "app/account_registry.py",
    "app/android_agent.py",
    "app/catalog.py",
    "app/config.py",
    "app/discord_events.py",
    "app/discrepancy_classifier.py",
    "app/domain.py",
    "app/event_trace.py",
    "app/forensic_store.py",
    "app/guided_session.py",
    "app/integration_readiness.py",
    "app/player_profile.py",
    "app/profile_anomalies.py",
    "app/profile_observer.py",
    "app/profile_readings.py",
    "app/profile_sandbox.py",
    "app/profile_source.py",
    "app/root_cause_investigation.py",
    "app/task_queue.py",
    "app/temporal_correlation.py",
    "app/traffic_lab.py",
    "app/validation.py",
    "app/verification.py",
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
]

EXTRA = [
    ("backend/scripts/galaxy_engine.py", "scripts/galaxy_engine.py"),
    ("backend/scripts/android_agent.py", "scripts/android_agent.py"),
    ("backend/scripts/traffic_lab_cli.py", "scripts/traffic_lab_cli.py"),
    ("backend/scripts/__init__.py", "scripts/__init__.py"),
    ("packaging/termux/engine/README.txt", "README.txt"),
    ("packaging/termux/engine/install.sh", "install.sh"),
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
        entries.append((f"likes999-termux-engine/{rel}", src.read_bytes()))
    for src_rel, arc in EXTRA:
        src = ROOT / src_rel
        entries.append((f"likes999-termux-engine/{arc}", src.read_bytes()))

    for arc, _ in entries:
        name = Path(arc).name
        if name in FORBIDDEN_NAMES or Path(arc).suffix in FORBIDDEN_SUFFIXES:
            raise SystemExit(f"Refusing to package forbidden file: {arc}")

    entries.sort(key=lambda e: e[0])

    prefix = "likes999-termux-engine/"
    manifest_lines = [
        "# LIKES 999 GALAXY - contenido del paquete del motor (Termux/Android)",
        f"# Archivos: {len(entries)}",
        "# Verifica con:  sha256sum -c MANIFEST.txt",
        "#",
    ]
    for arc, data in entries:
        manifest_lines.append(f"{sha256(data)}  {arc[len(prefix):]}")
    manifest_bytes = ("\n".join(manifest_lines) + "\n").encode("utf-8")
    entries.append(("likes999-termux-engine/MANIFEST.txt", manifest_bytes))

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for arc, data in entries:
            info = zipfile.ZipInfo(arc, date_time=(2026, 10, 29, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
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
