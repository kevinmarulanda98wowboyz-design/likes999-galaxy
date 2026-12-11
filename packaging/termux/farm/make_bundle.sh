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
