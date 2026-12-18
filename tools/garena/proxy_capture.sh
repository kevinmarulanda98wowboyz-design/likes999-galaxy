#!/usr/bin/env bash
# Proxy-only para un teléfono físico sin adb (el caso del 2026-12-10).
# Requiere LOGF. Opcional: MITM_PORT (8890), FLOWS (archivo .flows).
set -Eeuo pipefail
: "${LOGF:?falta LOGF}"
PORT="${MITM_PORT:-8890}"
FLOWS="${FLOWS:-}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "$PORT" in ''|*[!0-9]*) echo "MITM_PORT no numérico" >&2; exit 2 ;; esac
command -v mitmdump >/dev/null || { echo "falta mitmdump" >&2; exit 2; }
mkdir -p "$(dirname "$LOGF")"

args=(-p "$PORT" --set block_global=false --set flow_detail=0 -s "$HERE/mitm_log.py")
[ -n "$FLOWS" ] && args+=(-w "$FLOWS")
echo "== proxy en 0.0.0.0:$PORT; apunta el teléfono a <IP-del-host>:$PORT"
mitmdump "${args[@]}" 2>&1 | tee -a "$LOGF"
