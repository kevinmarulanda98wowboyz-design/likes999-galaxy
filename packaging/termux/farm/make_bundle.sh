#!/usr/bin/env bash
# Empaqueta el mínimo necesario para correr guest_farm en Termux (IP residencial).
# Uso (desde el repo): bash packaging/termux/farm/make_bundle.sh [salida.zip]
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="${1:-$REPO_ROOT/ff_farm_termux.zip}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/app/guests/proto" "$TMP/config"
: > "$TMP/app/__init__.py"
: > "$TMP/app/guests/__init__.py"
for f in cipher login garena register oauth version device_blob; do
  cp "$REPO_ROOT/backend/app/guests/$f.py" "$TMP/app/guests/$f.py"
done
cp "$REPO_ROOT/backend/app/guests/proto/__init__.py" "$TMP/app/guests/proto/__init__.py"
cp "$REPO_ROOT/backend/app/guests/proto/like_profile_pb2.py" "$TMP/app/guests/proto/like_profile_pb2.py"
cp "$REPO_ROOT/backend/app/guests/proto/login_pb2.py" "$TMP/app/guests/proto/login_pb2.py"
cp "$REPO_ROOT/config/garena.yaml" "$TMP/config/garena.yaml"
cp "$REPO_ROOT/tools/guest_farm.py" "$TMP/guest_farm.py"
cp "$REPO_ROOT/packaging/termux/farm/install.sh" "$TMP/install.sh"
cp "$REPO_ROOT/packaging/termux/farm/run.sh" "$TMP/run.sh"
cp "$REPO_ROOT/packaging/termux/farm/README.md" "$TMP/README.md"
cp "$REPO_ROOT/packaging/termux/farm/daily.sh" "$TMP/daily.sh"
cp "$REPO_ROOT/packaging/termux/farm/setup_daily.sh" "$TMP/setup_daily.sh"

KEY="${GARENA_MAIN_KEY:-}"
IV="${GARENA_MAIN_IV:-}"
if [ -z "$KEY" ] && [ -f "$REPO_ROOT/.env" ]; then KEY=$(grep -E '^GARENA_MAIN_KEY=' "$REPO_ROOT/.env" | head -1 | cut -d= -f2-); fi
if [ -z "$IV" ] && [ -f "$REPO_ROOT/.env" ]; then IV=$(grep -E '^GARENA_MAIN_IV=' "$REPO_ROOT/.env" | head -1 | cut -d= -f2-); fi
if [ -z "$KEY" ] && [ -f "$REPO_ROOT/.vps/.env" ]; then KEY=$(grep -E '^GARENA_MAIN_KEY=' "$REPO_ROOT/.vps/.env" | head -1 | cut -d= -f2-); fi
if [ -z "$IV" ] && [ -f "$REPO_ROOT/.vps/.env" ]; then IV=$(grep -E '^GARENA_MAIN_IV=' "$REPO_ROOT/.vps/.env" | head -1 | cut -d= -f2-); fi
if [ -z "$KEY" ] && command -v docker >/dev/null 2>&1; then KEY=$(docker exec likes999-backend printenv GARENA_MAIN_KEY 2>/dev/null || true); fi
if [ -z "$IV" ] && command -v docker >/dev/null 2>&1; then IV=$(docker exec likes999-backend printenv GARENA_MAIN_IV 2>/dev/null || true); fi
{
  echo "# Generado por make_bundle.sh. NO commitear. Viaja solo dentro del zip."
  [ -n "$KEY" ] && echo "GARENA_MAIN_KEY=$KEY"
  [ -n "$IV" ] && echo "GARENA_MAIN_IV=$IV"
} > "$TMP/config.env"
if [ -z "$KEY" ] || [ -z "$IV" ]; then
  echo "[!] Aviso: no encontre GARENA_MAIN_KEY/IV; el bundle no podra cifrar. Ejecuta make_bundle.sh en el VPS (con .env)."
fi

rm -f "$OUT"
python3 - "$TMP" "$OUT" <<'PY'
import os, sys, zipfile
src, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, _, files in os.walk(src):
        for f in files:
            p = os.path.join(root, f)
            z.write(p, os.path.relpath(p, src))
print("bundle:", out)
PY
