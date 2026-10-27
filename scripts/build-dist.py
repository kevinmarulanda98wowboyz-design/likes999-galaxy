#!/usr/bin/env python3
"""Construye los paquetes de entrega de LIKES 999 de forma reproducible.

Genera:
  dist/LIKES999-proyecto-completo.zip      (fuente, sin secretos)
  dist/LIKES999-informe-seguridad.zip      (SECURITY.md, TEST-RESULTS.md, LIMITATIONS.md, SHA256SUMS.txt)
  dist/LIKES999-apk-debug.zip              (app-debug.apk + su hash)
y deja los .zip y el APK sueltos en dist/ para servirlos por HTTP.

Nunca incluye .env, bases de datos, keystores ni claves.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
APK = ROOT / "android/app/build/outputs/apk/debug/app-debug.apk"

# Patrones que jamas deben entrar en un paquete de entrega.
FORBIDDEN_SUFFIXES = {".env", ".db", ".jks", ".keystore", ".apk", ".pyc"}
FORBIDDEN_NAMES = {".env", "local.properties"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_forbidden(path: Path) -> bool:
    if path.name in FORBIDDEN_NAMES:
        return True
    if path.suffix in FORBIDDEN_SUFFIXES and path.suffix != ".apk":
        return True
    return any(part in {".venv", "__pycache__", ".git", "build", ".gradle", ".kotlin"}
               for part in path.parts)


def git_files() -> list[Path]:
    """Archivos versionados en HEAD (excluye .env/.db por .gitignore)."""
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"],
        capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    return [ROOT / line for line in out if line]


def add_file(zf: zipfile.ZipFile, src: Path, arcname: str) -> None:
    info = zipfile.ZipInfo(arcname, date_time=(2026, 10, 27, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, src.read_bytes())


def build_project_zip() -> Path:
    dest = DIST / "LIKES999-proyecto-completo.zip"
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(git_files()):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT)
            if is_forbidden(rel):
                continue
            add_file(zf, path, f"LIKES999/{rel.as_posix()}")
    return dest


def build_security_zip() -> Path:
    dest = DIST / "LIKES999-informe-seguridad.zip"
    members = [
        (ROOT / "SECURITY.md", "SECURITY.md"),
        (ROOT / "docs/PHASE4-REPORT.md", "PHASE4-REPORT.md"),
        (ROOT / "docs/TEST-RESULTS.md", "TEST-RESULTS.md"),
        (ROOT / "docs/LIMITATIONS.md", "LIMITATIONS.md"),
        (ROOT / "docs/SHA256SUMS.txt", "SHA256SUMS.txt"),
        # Fase 4: la investigacion y las vias de autorizacion forman parte del
        # informe, porque justifican por que el envio real sigue bloqueado.
        (ROOT / "docs/RESEARCH.md", "RESEARCH.md"),
        (ROOT / "docs/LEGACYC7-RESEARCH.md", "LEGACYC7-RESEARCH.md"),
        (ROOT / "docs/PROVIDER-AUTHORIZATION.md", "PROVIDER-AUTHORIZATION.md"),
        (ROOT / "docs/WHATSAPP-INTEGRATION.md", "WHATSAPP-INTEGRATION.md"),
        (ROOT / "docs/ANDROID-DEVICE-TESTING.md", "ANDROID-DEVICE-TESTING.md"),
        (ROOT / "docs/TEST-PROCEDURE.md", "TEST-PROCEDURE.md"),
    ]
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for src, arc in members:
            if not src.is_file():
                raise SystemExit(f"Falta {src}")
            add_file(zf, src, f"LIKES999-informe-seguridad/{arc}")
    return dest


def build_apk_zip() -> Path:
    if not APK.is_file():
        raise SystemExit(f"Falta el APK: {APK}")
    dest = DIST / "LIKES999-apk-debug.zip"
    digest = sha256(APK)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        add_file(zf, APK, "app-debug.apk")
        zf.writestr("app-debug.apk.sha256", f"{digest}  app-debug.apk\n")
    return dest


def main() -> None:
    DIST.mkdir(exist_ok=True)
    # APK suelto, para descarga directa sin descomprimir.
    shutil.copy2(APK, DIST / "app-debug.apk")

    artifacts = [build_project_zip(), build_security_zip(), build_apk_zip()]
    artifacts.append(DIST / "app-debug.apk")

    print("Artefactos generados en dist/:")
    for art in artifacts:
        print(f"  {sha256(art)}  {art.name}  ({art.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
