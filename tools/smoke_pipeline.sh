#!/usr/bin/env bash
# T-16 — humo del pipeline completo contra el Garena falso local.
#
#   bash tools/smoke_pipeline.sh [N]
#
# 1. arranca tools/fake_garena.py (puertos 8801 y 8802, bucle local)
# 2. importa N guests sinteticos (CSV generado aqui, nunca reales)
# 3. despacha N likes con el adaptador real
# 4. lee el contador por la ruta independiente y exige delta == N
#
# No toca ningun servicio del juego, no usa credenciales y no cobra nada.
set -u

N="${1:-3}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-python3}"
WORK="$(mktemp -d)"
DB="$WORK/guests.db"
FAKE_LOG="$WORK/fake.log"

cleanup() {
  if [ -n "${FAKE_PID:-}" ]; then
    kill "$FAKE_PID" 2>/dev/null
    wait "$FAKE_PID" 2>/dev/null
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT

export LIKES999_GARENA_CONFIG="$ROOT/config/garena.local.yaml"
export LIKES999_GUESTS_DB="$DB"
export LIKES999_GUEST_REGIONS="BR"
export GUEST_TOKEN_KEY
GUEST_TOKEN_KEY="$("$PY" -c 'import base64,os;print(base64.b64encode(os.urandom(32)).decode())')"
export GUEST_TOKEN_KEY_VERSION=1
export PYTHONPATH="$ROOT/backend${PYTHONPATH:+:$PYTHONPATH}"

"$PY" "$ROOT/tools/fake_garena.py" --puerto 8801 --puerto-profile 8802 >"$FAKE_LOG" 2>&1 &
FAKE_PID=$!

for _ in $(seq 1 50); do
  if "$PY" - <<'PY' >/dev/null 2>&1
import json, urllib.request
json.load(urllib.request.urlopen("http://127.0.0.1:8801/health", timeout=1))
PY
  then break; fi
  sleep 0.1
done

CSV="$WORK/guests.csv"
{
  echo "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota"
  for i in $(seq 1 "$((N + 1))"); do
    echo "9000000$(printf '%02d' "$i"),BR,ACCESS-$i,REFRESH-$i,HUELLA-$i,emu,2026-03-01T00:00:00+00:00,smoke,"
  done
} >"$CSV"

cd "$ROOT" || exit 1
"$PY" tools/import_guests.py --csv "$CSV" --lote smoke --cooldown-horas 0 >/dev/null || {
  echo "FAIL import"; exit 1;
}

"$PY" - "$N" <<'PY'
import sys

from app.guests.adapter import GuestPoolAdapter
from app.guests.canary import run_canary
from app.guests.counter import IndependentCounter

amount = int(sys.argv[1])
uid = "777000111"
counter = IndependentCounter()
canary = run_canary(counter=counter, uid="777000999", region="BR")
print(f"canario verde={canary.green} ({canary.detail or 'ok'})")
if not canary.green:
    print("FAIL: sin canario verde no hay despacho")
    raise SystemExit(1)
guard = GuestPoolAdapter()
before = counter.read(uid, "BR")
result = guard.dispatch(order_id="smoke-1", uid=uid, region="BR", amount=amount)
after = IndependentCounter().read(uid, "BR")
delta = after.likes - before.likes
print(f"adapter={result.status} entregados={result.entregados}/{result.solicitados}")
print(f"contador: {before.likes} -> {after.likes} (delta={delta})")
if result.status != "aceptado" or result.entregados != amount:
    print("FAIL: el adaptador no entrego el pedido completo")
    raise SystemExit(1)
if delta != amount:
    print("FAIL: el contador no confirma la entrega")
    raise SystemExit(1)
print("CONFIRMADO POR CONTADOR INDEPENDIENTE")
PY
RC=$?
if [ "$RC" -ne 0 ]; then
  echo "--- fake log ---"; cat "$FAKE_LOG"
fi
exit "$RC"
