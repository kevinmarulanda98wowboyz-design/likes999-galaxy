#!/usr/bin/env bash
# Smoke test del backend LIKES 999.
# Arranca uvicorn en un puerto libre, ejecuta peticiones de diagnóstico
# no destructivas y comprueba que el modo simulación nunca confirma likes.
#
# Uso:  backend/scripts/smoke.sh [puerto]
set -u

PORT="${1:-18099}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-python3}"
DB="$(mktemp -d)/smoke.db"
LOG="$(mktemp)"

cd "$ROOT"
LIKES999_DATABASE_URL="sqlite:///$DB" LIKES999_DRY_RUN=true \
  "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" >"$LOG" 2>&1 &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null' EXIT

for _ in $(seq 1 40); do
  curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && break
  sleep 0.5
done

fail=0
check() { # nombre, esperado, actual
  if [ "$2" = "$3" ]; then echo "  ok   $1"; else echo "  FAIL $1 (esperado $2, obtenido $3)"; fail=1; fi
}

echo "1) /health"
check "status ok" "ok" "$(curl -s "http://127.0.0.1:$PORT/health" | "$PY" -c 'import sys,json;print(json.load(sys.stdin)["status"])')"
check "dry_run true" "True" "$(curl -s "http://127.0.0.1:$PORT/health" | "$PY" -c 'import sys,json;print(json.load(sys.stdin)["dry_run"])')"

echo "2) POST /api/requests (dry-run)"
BODY='{"uid":"123456789","region":"BR","amount":10}'
check "aceptado" "True" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' -d "$BODY" | "$PY" -c 'import sys,json;print(json.load(sys.stdin)["accepted"])')"
check "no confirmado" "False" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' -d '{"uid":"223456789","region":"BR","amount":10}' | "$PY" -c 'import sys,json;print(json.load(sys.stdin)["request"]["is_confirmed"])')"

echo "3) validaciones"
check "UID invalido" "uid_invalido" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' -d '{"uid":"abc","region":"BR","amount":10}' | "$PY" -c 'import sys,json;print(json.load(sys.stdin)["rejection_code"])')"
check "region no soportada" "region_no_soportada" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' -d '{"uid":"323456789","region":"ZZ","amount":10}' | "$PY" -c 'import sys,json;print(json.load(sys.stdin)["rejection_code"])')"

if [ "$fail" -eq 0 ]; then echo "SMOKE OK"; else echo "SMOKE FAILED"; exit 1; fi
