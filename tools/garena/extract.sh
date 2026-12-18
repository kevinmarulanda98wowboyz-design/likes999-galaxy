#!/usr/bin/env bash
# Uso: ./tools/garena/extract.sh [cap/cap-*.log] [cap/endpoint.json]
set -Eeuo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
LOG="${1:-$ROOT/cap/cap-*.log}"
OUT="${2:-$ROOT/cap/endpoint.json}"
python3 "$HERE/extract.py" "$LOG" "$OUT"
