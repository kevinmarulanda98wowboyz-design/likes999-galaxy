#!/usr/bin/env bash
# Corrida diaria todo-en-uno: crea cuentas si faltan, lista, sondea con canarios y muestra historial.
set -uo pipefail
[ -n "${PREFIX:-}" ] && export PATH="$PREFIX/bin:$PATH"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${FF_FARM_DIR:-$HOME/ff_farm_data}"
mkdir -p "$DATA"
export FF_FARM_DIR="$DATA"
[ -f "$DATA/config.env" ] && . "$DATA/config.env"

if [ -z "${FF_CANARIES:-}" ]; then
  echo "[!] FF_CANARIES vacio; edita $DATA/config.env" >&2
  exit 2
fi
TARGET="${FF_ACCOUNTS_TARGET:-10}"

LOG="$DATA/daily.log"
exec >>"$LOG" 2>&1
echo "===== $(date -u +%FT%TZ) daily ====="

count=0
[ -f "$DATA/farm.csv" ] && count=$(grep -c . "$DATA/farm.csv" 2>/dev/null || true)
count=${count:-0}
if [ "$count" -lt "$TARGET" ]; then
  need=$((TARGET - count))
  echo "creando $need cuentas (tengo $count/$TARGET)"
  bash "$HERE/run.sh" --create "$need" --region "${FF_REGION:-US}" --pause "${FF_CREATE_PAUSE:-3}"
else
  echo "cuentas: $count/$TARGET (ok)"
fi

echo "--- list ---"
bash "$HERE/run.sh" --list

echo "--- probe ---"
bash "$HERE/run.sh" --probe --canary $FF_CANARIES --min-level 0 --wait "${FF_PROBE_WAIT:-30}"

echo "--- history ---"
bash "$HERE/run.sh" --history
echo "===== fin ====="
