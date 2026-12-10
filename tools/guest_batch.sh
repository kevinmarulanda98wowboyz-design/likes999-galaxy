#!/usr/bin/env bash
# Provisiona N guests y emite CSV para importar. No toca guests.db.
set -euo pipefail
N=${1:?uso: guest_batch.sh N [REGION]}
REGION=${2:-US}
OUT=${OUT:-/tmp/guests_nuevos.csv}
: >"$OUT"
ok=0
for i in $(seq 1 "$N"); do
  printf '[%d/%d] ' "$i" "$N"
  S=$(od -An -tx1 -N8 /dev/urandom | tr -d ' \n')
  if docker exec -e SEED="$S" likes999-backend sh -lc \
       "PYTHONPATH=/app python /app/tools/ff_probe.py --register --emit-csv --region $REGION" \
       >>"$OUT" 2>>/tmp/guest_batch.err; then
    ok=$((ok+1)); echo OK
  else
    echo "FALLO"; tail -2 /tmp/guest_batch.err
  fi
  sleep 4
done
echo "provisionados: $ok/$N -> $OUT"
