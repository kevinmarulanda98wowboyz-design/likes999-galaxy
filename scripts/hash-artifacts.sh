#!/usr/bin/env bash
# Regenera docs/SHA256SUMS.txt con los hashes de los archivos finales.
#
# Uso:  scripts/hash-artifacts.sh
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/docs/SHA256SUMS.txt"
cd "$ROOT"

{
  echo "# LIKES 999 - SHA-256 de los archivos finales"
  echo "# Generado: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "# Regenerar con: bash scripts/hash-artifacts.sh"
  echo "#"

  find . \
    \( -path ./.git -o -path ./.venv -o -path ./.agent_tmp \) -prune -o \
    \( -path ./android/.gradle -o -path ./android/build -o -path ./android/.kotlin -o -path ./android/app/build \) -prune -o \
    \( -path ./.pytest_cache -o -path ./backend/.pytest_cache -o -path ./dist \) -prune -o \
    -type f -print |
  grep -vE '\.pyc$|__pycache__|/\.gradle/|/build/|\.db$|\.apk$|SHA256SUMS\.txt$|\.env$|local\.properties$' |
  sort |
  xargs sha256sum 2>/dev/null | sed 's|\./||'

  echo "#"
  for apk in android/app/build/outputs/apk/debug/app-debug.apk \
             android/app/build/outputs/apk/release/app-release.apk; do
    [ -f "$apk" ] && sha256sum "$apk"
  done
} > "$OUT"

echo "Escrito: $OUT"
wc -l < "$OUT" | xargs echo "lineas:"
