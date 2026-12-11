#!/usr/bin/env bash
# Programa daily.sh cada 24h (JobScheduler de Android) o deja un bucle de respaldo.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${FF_FARM_DIR:-$HOME/ff_farm_data}"
mkdir -p "$DATA"
chmod +x "$HERE/daily.sh" "$HERE/run.sh"

if [ ! -f "$DATA/config.env" ]; then
  cat > "$DATA/config.env" <<'EOF'
# Edita con tus canarios y objetivo:
FF_CANARIES="449151906 111111111 222222222"
FF_ACCOUNTS_TARGET="10"
FF_REGION="US"
FF_PROBE_WAIT="30"
FF_CREATE_PAUSE="3"
EOF
  echo "[i] Edita $DATA/config.env con tus canarios reales."
fi

pkg install -y termux-job-scheduler >/dev/null 2>&1 || true
if command -v termux-job-scheduler >/dev/null 2>&1; then
  termux-job-scheduler --job-id 4242 --period-ms 86400000 --script "$HERE/daily.sh" \
    --network any --battery-not-low --persisted || true
  echo "[ok] programado cada 24h (job 4242). Ver: termux-job-scheduler --pending"
  exit 0
fi

echo "[!] termux-job-scheduler no disponible; dejo bucle diario en background."
termux-wake-lock || true
nohup bash -c "while true; do bash '$HERE/daily.sh'; sleep 86400; done" >/dev/null 2>&1 &
echo "[ok] bucle diario lanzado (PID $!)."
