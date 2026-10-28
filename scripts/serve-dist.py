#!/usr/bin/env python3
"""Construye la carpeta de descargas ``dist/serve/`` y la sirve por HTTP.

Esta carpeta es la que se publica en el puerto de trabajo del entorno
(p. ej. ``http://<host>:12000/``). Contiene:

* los tres artefactos de entrega (APK, proyecto completo, informe),
* copias legibles de la documentacion de entrega,
* un ``SHA256SUMS-entrega.txt`` con los hashes **de los archivos servidos**,
* un ``index.html`` con enlaces de descarga y el hash visible de cada archivo.

Regla de honestidad: los hashes que aparecen en ``index.html`` y en
``SHA256SUMS-entrega.txt`` se calculan **sobre los archivos que se acaban de
copiar**, no se copian a mano. Asi la pagina no puede mostrar un hash viejo.

Uso:
    python scripts/serve-dist.py build [puerto]   # regenera y sirve
    python scripts/serve-dist.py build            # solo regenera
"""

from __future__ import annotations

import hashlib
import http.server
import os
import shutil
import socketserver
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
SERVE = DIST / "serve"

#: (archivo en dist/, nombre con el que se sirve)
ARTIFACTS = [
    ("app-debug.apk", "app-debug.apk"),
    ("LIKES999-proyecto-completo.zip", "LIKES999-proyecto-completo.zip"),
    ("LIKES999-informe-seguridad.zip", "LIKES999-informe-seguridad.zip"),
    ("LIKES999-termux-portal.zip", "LIKES999-termux-portal.zip"),
]

#: Documentos legibles que se copian desde docs/ (nombre en dist/, origen)
DOCS = [
    ("SECURITY.md", ROOT / "SECURITY.md"),
    ("PHASE4-REPORT.md", ROOT / "docs/PHASE4-REPORT.md"),
    ("TEST-RESULTS.md", ROOT / "docs/TEST-RESULTS.md"),
    ("LIMITATIONS.md", ROOT / "docs/LIMITATIONS.md"),
    ("ANDROID-DEVICE-TESTING.md", ROOT / "docs/ANDROID-DEVICE-TESTING.md"),
    ("TEST-PROCEDURE.md", ROOT / "docs/TEST-PROCEDURE.md"),
    ("WHATSAPP-INTEGRATION.md", ROOT / "docs/WHATSAPP-INTEGRATION.md"),
    ("PROVIDER-AUTHORIZATION.md", ROOT / "docs/PROVIDER-AUTHORIZATION.md"),
    ("SHA256SUMS.txt", ROOT / "docs/SHA256SUMS.txt"),
    ("TERMUX-README.txt", ROOT / "packaging/termux/README.txt"),
    ("MISION-18-KIT-REDMI-TERMUX.md", ROOT / "docs/MISION-18-KIT-REDMI-TERMUX.md"),
    ("MISION-17-PRUEBA-FISICA-REDMI.md", ROOT / "docs/MISION-17-PRUEBA-FISICA-REDMI.md"),
    ("MISSION19_AUDIT.md", ROOT / "docs/MISSION19_AUDIT.md"),
    ("MISSION19_TEST_REPORT.md", ROOT / "docs/MISSION19_TEST_REPORT.md"),
    ("MISSION20_ADMIN_AUDIT.md", ROOT / "docs/MISSION20_ADMIN_AUDIT.md"),
    ("MISSION20_TEST_REPORT.md", ROOT / "docs/MISSION20_TEST_REPORT.md"),
    ("MISSION21_HARDENING.md", ROOT / "docs/MISSION21_HARDENING.md"),
    ("MISSION21_TEST_REPORT.md", ROOT / "docs/MISSION21_TEST_REPORT.md"),
    ("MISSION22_RELEASE_AUDIT.md", ROOT / "docs/MISSION22_RELEASE_AUDIT.md"),
    ("MISSION22_RELEASE_TEST_REPORT.md", ROOT / "docs/MISSION22_RELEASE_TEST_REPORT.md"),
    ("MISSION22_PURGE_REPORT.md", ROOT / "docs/MISSION22_PURGE_REPORT.md"),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n/1:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def _size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def build() -> dict[str, str]:
    if not DIST.is_dir():
        raise SystemExit("Falta dist/. Ejecuta antes: python scripts/build-dist.py")
    for name, _ in ARTIFACTS:
        if not (DIST / name).is_file():
            raise SystemExit(f"Falta dist/{name}. Ejecuta antes: python scripts/build-dist.py")

    if SERVE.exists():
        shutil.rmtree(SERVE)
    SERVE.mkdir(parents=True)

    hashes: dict[str, str] = {}
    for src_name, serve_name in ARTIFACTS:
        src = DIST / src_name
        shutil.copy2(src, SERVE / serve_name)
        hashes[serve_name] = sha256(SERVE / serve_name)

    for serve_name, src in DOCS:
        if not src.is_file():
            raise SystemExit(f"Falta {src}")
        shutil.copy2(src, SERVE / serve_name)
        hashes[serve_name] = sha256(SERVE / serve_name)

    # Hashes de los archivos servidos, generados desde los archivos servidos.
    lines = [
        "# LIKES 999 - SHA-256 de la entrega servida",
        "# Generado por scripts/serve-dist.py a partir de los archivos de dist/serve/",
        "#",
    ]
    for name in sorted(hashes):
        lines.append(f"{hashes[name]}  {name}")
    (SERVE / "SHA256SUMS-entrega.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    hashes["SHA256SUMS-entrega.txt"] = sha256(SERVE / "SHA256SUMS-entrega.txt")

    apk_hash = hashes["app-debug.apk"]
    proj_hash = hashes["LIKES999-proyecto-completo.zip"]
    info_hash = hashes["LIKES999-informe-seguridad.zip"]
    termux_hash = hashes["LIKES999-termux-portal.zip"]
    apk_mb = _size((SERVE / "app-debug.apk").stat().st_size)
    termux_kb = _size((SERVE / "LIKES999-termux-portal.zip").stat().st_size)

    def doc_link(name: str) -> str:
        return (
            f'<div style="margin-top:8px">'
            f'<a class="btn sec" href="{name}" download>{name}</a>'
            f'<div class="hash">{hashes[name]}</div></div>'
        )

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LIKES 999 - Descargas</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 20px; font-family: system-ui, -apple-system, sans-serif;
         background: #0d0d10; color: #f2f2f5; line-height: 1.5; max-width: 760px; }}
  h1 {{ font-size: 1.5rem; margin: 0 0 4px; }}
  .sub {{ color: #a0a0ad; font-size: .9rem; margin-bottom: 24px; }}
  .card {{ background: #17171c; border: 1px solid #2a2a33; border-radius: 14px;
          padding: 18px; margin-bottom: 16px; }}
  .card h2 {{ font-size: 1.05rem; margin: 0 0 6px; }}
  .card p {{ margin: 0 0 14px; color: #a0a0ad; font-size: .88rem; }}
  a.btn {{ display: block; text-align: center; padding: 14px; border-radius: 10px;
          background: #ffcc00; color: #0d0d10; font-weight: 700;
          text-decoration: none; font-size: 1rem; }}
  a.btn:active {{ opacity: .8; }}
  a.sec {{ background: #2a2a33; color: #f2f2f5; font-weight: 600; }}
  code {{ background: #2a2a33; padding: 2px 6px; border-radius: 5px;
         font-size: .8rem; word-break: break-all; }}
  .hash {{ font-size: .72rem; color: #7d7d8a; margin-top: 10px; word-break: break-all;
          font-family: ui-monospace, monospace; }}
  .warn {{ background: #2a1f10; border-color: #6b4a12; }}
  .warn h2 {{ color: #ffcc00; }}
  ul {{ margin: 8px 0 0; padding-left: 20px; font-size: .88rem; color: #c8c8d2; }}
  .badge {{ display:inline-block; background:#3a1a1a; color:#ff9c9c; border-radius:6px;
           padding:2px 8px; font-size:.75rem; font-weight:700; }}
</style>
</head>
<body>
  <h1>LIKES 999</h1>
  <div class="sub">Plataforma de gestion y auditoria de solicitudes de likes por UID.<br>
  <span class="badge">ENVIO REAL DESACTIVADO</span> No existe proveedor autorizado.</div>

  <div class="card">
    <h2>1. Kit de prueba para Redmi / Termux (sin PC)</h2>
    <p>Portal completo que se ejecuta EN TU TELEFONO con Termux ({termux_kb}). Se abre en el navegador en
    <code>http://127.0.0.1:8000/</code>. Incluye instalador, arranque, estado, pruebas y limpieza. No envia likes reales.</p>
    <a class="btn" href="LIKES999-termux-portal.zip" download>Descargar LIKES999-termux-portal.zip</a>
    <div class="hash">SHA-256: {termux_hash}</div>
  </div>

  <div class="card">
    <h2>2. APK de depuracion</h2>
    <p>app-debug.apk ({apk_mb}) - listo para instalar en Android. No incluye ninguna clave.</p>
    <a class="btn" href="app-debug.apk" download>Descargar app-debug.apk</a>
    <div class="hash">SHA-256: {apk_hash}</div>
  </div>

  <div class="card">
    <h2>3. Proyecto completo</h2>
    <p>Backend, app Android, Docker, documentacion, pruebas y scripts. Sin <code>.env</code>, sin bases de datos, sin claves.</p>
    <a class="btn" href="LIKES999-proyecto-completo.zip" download>Descargar proyecto (.zip)</a>
    <div class="hash">SHA-256: {proj_hash}</div>
  </div>

  <div class="card">
    <h2>4. Informe de pruebas y seguridad</h2>
    <p>Informe de Fase 4, SECURITY.md, TEST-RESULTS.md, LIMITATIONS.md, investigacion y guias.</p>
    <a class="btn" href="LIKES999-informe-seguridad.zip" download>Descargar informe (.zip)</a>
    <div class="hash">SHA-256: {info_hash}</div>
    {doc_link("SECURITY.md")}
    {doc_link("PHASE4-REPORT.md")}
    {doc_link("TEST-RESULTS.md")}
    {doc_link("LIMITATIONS.md")}
    {doc_link("ANDROID-DEVICE-TESTING.md")}
    {doc_link("TEST-PROCEDURE.md")}
    {doc_link("WHATSAPP-INTEGRATION.md")}
    {doc_link("PROVIDER-AUTHORIZATION.md")}
    {doc_link("SHA256SUMS.txt")}
    {doc_link("SHA256SUMS-entrega.txt")}
    {doc_link("TERMUX-README.txt")}
    {doc_link("MISION-18-KIT-REDMI-TERMUX.md")}
    {doc_link("MISION-17-PRUEBA-FISICA-REDMI.md")}
    {doc_link("MISSION19_AUDIT.md")}
    {doc_link("MISSION19_TEST_REPORT.md")}
    {doc_link("MISSION20_ADMIN_AUDIT.md")}
    {doc_link("MISSION20_TEST_REPORT.md")}
    {doc_link("MISSION21_HARDENING.md")}
    {doc_link("MISSION21_TEST_REPORT.md")}
    {doc_link("MISSION22_RELEASE_AUDIT.md")}
    {doc_link("MISSION22_RELEASE_TEST_REPORT.md")}
    {doc_link("MISSION22_PURGE_REPORT.md")}
  </div>

  <div class="card warn">
    <h2>Instalar el APK en Android</h2>
    <ul>
      <li>Descarga <strong>app-debug.apk</strong> desde esta pagina.</li>
      <li>Si Android lo pide, permite <em>instalar apps de esta fuente</em> para el navegador.</li>
      <li>Abre el archivo y pulsa <em>Instalar</em>.</li>
      <li>Al abrir la app, pega la clave API del backend en la tarjeta "Clave de API".</li>
      <li>Guia completa: <a href="ANDROID-DEVICE-TESTING.md" style="color:#ffcc00">ANDROID-DEVICE-TESTING.md</a>.</li>
    </ul>
  </div>

  <div class="card warn">
    <h2>Aviso</h2>
    <ul>
      <li>El envio de likes reales permanece desactivado. No hay proveedor verificado ni autorizado.</li>
      <li>Esta entrega no contiene credenciales, claves privadas ni datos de jugadores.</li>
      <li>Verifica cada archivo con <code>sha256sum</code> antes de usarlo.</li>
    </ul>
  </div>
</body>
</html>
"""
    (SERVE / "index.html").write_text(html, encoding="utf-8")

    print(f"dist/serve/ regenerado ({len(hashes)} archivos):")
    for name in sorted(hashes):
        print(f"  {hashes[name]}  {name}")
    return hashes


class _Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(SERVE), **kw)

    def log_message(self, *_a):
        pass


def serve(port: int) -> None:
    with socketserver.ThreadingTCPServer(("0.0.0.0", port), _Handler) as httpd:
        httpd.allow_reuse_address = True
        print(f"sirviendo dist/serve/ en http://0.0.0.0:{port}/ (Ctrl+C para parar)")
        httpd.serve_forever()


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] != "build":
        print(__doc__)
        return 2
    build()
    if len(argv) >= 3 and argv[2].isdigit():
        serve(int(argv[2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
