#!/usr/bin/env bash
# Uso: probe_symbols.sh split_arm64.apk [cap/ssl_hooks.json]
set -Eeuo pipefail
APK="${1:?uso: probe_symbols.sh split_arm64.apk [salida.json]}"
OUT="${2:-cap/ssl_hooks.json}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$(dirname "$OUT")"

if ! command -v readelf >/dev/null; then
  echo "faltan binutils" >&2; echo '[]' > "$OUT"; exit 3
fi

if command -v unzip >/dev/null; then
  unzip -o -q "$APK" 'lib/*/*.so' -d "$TMP" 2>/dev/null || true
else
  python3 - "$APK" "$TMP" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    for name in z.namelist():
        if name.startswith("lib/") and name.endswith(".so"):
            z.extract(name, sys.argv[2])
PY
fi
: > "$TMP/spec"
while IFS= read -r so; do
  lib="$(basename "$so")"
  sha="$(sha256sum "$so" | cut -d' ' -f1)"
  for sym in SSL_write SSL_read; do
    while read -r addr typ name; do
      [ -n "${addr:-}" ] || continue
      printf '%s\t%s\t%s\t%s\n' "$lib" "$name" "$((16#$addr))" "$sha" >> "$TMP/spec"
    done < <(readelf -sW "$so" 2>/dev/null \
      | awk -v s="$sym" '$7!="UND" && $8==s && ($4=="FUNC"||$4=="IFUNC"){print $2, $4, $8}')
  done
done < <(find "$TMP" -name '*.so' -type f | sort)

if [ -s "$TMP/spec" ]; then
  python3 - "$TMP/spec" "$OUT" <<'PY'
import json, sys
rows = [l.split("\t") for l in open(sys.argv[1]).read().splitlines() if l.strip()]
spec = [{"lib": r[0], "name": r[1], "offset": int(r[2]), "sha256": r[3]} for r in rows]
json.dump(spec, open(sys.argv[2], "w"), indent=2)
print(f"{sys.argv[2]}: {len(spec)} símbolo(s) en {len({r[0] for r in rows})} librería(s)")
PY
  exit 0
fi

echo '[]' > "$OUT"
echo "sin SSL_write/SSL_read en $APK" >&2
exit 4
