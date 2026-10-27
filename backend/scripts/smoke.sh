#!/usr/bin/env bash
# Smoke test del backend LIKES 999.
# Arranca uvicorn en un puerto libre, ejecuta peticiones de diagnostico
# no destructivas y comprueba dos cosas:
#   1. que el modo simulacion nunca confirma likes;
#   2. que ningun endpoint de datos responde sin autenticacion.
#
# Uso:  backend/scripts/smoke.sh [puerto]
set -u

PORT="${1:-18099}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Prefer the project virtualenv: the system python3 usually lacks FastAPI.
if [ -n "${PYTHON:-}" ]; then
  PY="$PYTHON"
elif [ -x "$ROOT/../.venv/bin/python" ]; then
  PY="$ROOT/../.venv/bin/python"
elif [ -x "$ROOT/.venv/bin/python" ]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="python3"
fi
TMP="$(mktemp -d)"
DB="$TMP/smoke.db"
LOG="$TMP/server.log"

# Clave de arranque y credenciales del panel para esta ejecucion efimera.
BOOTSTRAP_KEY="k999_smoke_bootstrap-key-for-smoke-test-only"
ADMIN_USER="admin"
ADMIN_PASS="smoke-admin-password"

cd "$ROOT"
LIKES999_DATABASE_URL="sqlite:///$DB" \
LIKES999_DRY_RUN=true \
LIKES999_API_KEY_PEPPER="smoke-pepper-not-a-real-secret" \
LIKES999_BOOTSTRAP_API_KEY="$BOOTSTRAP_KEY" \
LIKES999_ADMIN_USERNAME="$ADMIN_USER" \
LIKES999_ADMIN_PASSWORD="$ADMIN_PASS" \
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
jq_get() { "$PY" -c "import sys,json;print(json.load(sys.stdin)$1)"; }

AUTH=(-H "X-API-Key: $BOOTSTRAP_KEY")

echo "1) /health (publico)"
check "status ok" "ok" "$(curl -s "http://127.0.0.1:$PORT/health" | jq_get '["status"]')"
check "dry_run true" "True" "$(curl -s "http://127.0.0.1:$PORT/health" | jq_get '["dry_run"]')"
check "dsn oculto" "<oculto>" "$(curl -s "http://127.0.0.1:$PORT/health" | jq_get '["database"]')"

echo "2) Endpoints de datos exigen autenticacion"
check "metrics sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/metrics")"
check "requests sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/requests")"
check "clients sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/clients")"
check "admin sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/admin")"
check "clave invalida = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' -H 'X-API-Key: k999_dead_beef' "http://127.0.0.1:$PORT/api/metrics")"

echo "3) POST /api/requests (dry-run, autenticado)"
BODY='{"uid":"123456789","region":"BR","amount":10}'
check "aceptado" "True" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' "${AUTH[@]}" -d "$BODY" | jq_get '["accepted"]')"
check "estado simulado" "simulado" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"223456789","region":"BR","amount":10}' | jq_get '["request"]["status"]')"
check "no confirmado" "False" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"323456789","region":"BR","amount":10}' | jq_get '["request"]["is_confirmed"]')"

echo "4) Validaciones"
check "UID invalido" "uid_invalido" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"abc","region":"BR","amount":10}' | jq_get '["rejection_code"]')"
check "region no soportada" "region_no_soportada" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/requests" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"423456789","region":"ZZ","amount":10}' | jq_get '["rejection_code"]')"

echo "5) Panel admin con credenciales"
check "admin autenticado = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' -u "$ADMIN_USER:$ADMIN_PASS" "http://127.0.0.1:$PORT/admin")"
check "admin mala clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' -u "$ADMIN_USER:wrong" "http://127.0.0.1:$PORT/admin")"

echo "6) Gestion de clientes (admin)"
check "crear cliente = 201" "201" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/api/clients" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"name":"smoke-bot","role":"operator"}')"
check "listar clientes = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" "http://127.0.0.1:$PORT/api/clients")"

echo "7) POST /api/resolve (solo UID, solo lectura)"
check "resolve sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/api/resolve" -H 'Content-Type: application/json' -d '{"uid":"200000002"}')"
check "perfil resuelto" "resuelta" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/resolve" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"200000002"}' | jq_get '["profile"]["status"]')"
check "region unica = IND" "IND" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/resolve" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"200000002"}' | jq_get '["profile"]["region"]')"
check "perfil ambiguo no fija region" "None" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/resolve" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"100000001"}' | jq_get '["profile"]["region"]')"
check "perfil ambiguo reporta estado" "ambigua" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/resolve" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"100000001"}' | jq_get '["profile"]["status"]')"
check "UID invalido en resolve" "uid_invalido" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/resolve" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"abc"}' | jq_get '["profile"]["status"]')"
check "UID desconocido" "no_encontrado" "$(curl -s -X POST "http://127.0.0.1:$PORT/api/resolve" -H 'Content-Type: application/json' "${AUTH[@]}" -d '{"uid":"999999999"}' | jq_get '["profile"]["status"]')"

echo "8) Proveedores: el envio real esta desactivado"
check "solo simulated registrado" "simulated" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/providers" | jq_get '[0]["key"]')"
check "simulated no tiene efectos reales" "False" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/providers" | jq_get '[0]["performs_real_side_effects"]')"
check "ningun proveedor autorizado" "False" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/providers" | jq_get '[0]["authorized"]')"

echo "9) GALAXY: catalogo de objetos (solo lectura)"
check "catalogo disponible" "True" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/catalog/stats" | jq_get '["available"]')"
check "catalogo tiene objetos" "True" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/catalog/stats" | jq_get '["item_count"] > 0')"
check "catalogo tiene hash" "True" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/catalog/stats" | jq_get '["content_sha256"] != ""')"
check "busqueda devuelve resultados" "True" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/catalog/search?q=Pug&limit=3" | jq_get '["total"] > 0')"
check "objeto desconocido no es 404" "200" "$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" "http://127.0.0.1:$PORT/api/catalog/items/999999999999")"
check "objeto desconocido = known false" "False" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/catalog/items/999999999999" | jq_get '["known"]')"
check "objeto desconocido sin imagen" "None" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/catalog/items/999999999999" | jq_get '["image_url"]')"
check "catalogo sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/catalog/stats")"

echo "10) GALAXY: perfil (solo lectura, fuente de ejemplo)"
check "perfil sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d '{"uid":"100000001","region":"BR"}' "http://127.0.0.1:$PORT/api/profile")"
check "perfil con region responde" "completa" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"100000001","region":"BR"}' "http://127.0.0.1:$PORT/api/profile" | jq_get '["status"]')"
check "datos de ejemplo etiquetados" "False" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"100000001","region":"BR"}' "http://127.0.0.1:$PORT/api/profile" | jq_get '["is_real_data"]')"
check "sin region -> ambiguedad explicita" "True" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"100000001"}' "http://127.0.0.1:$PORT/api/profile" | jq_get '["region_ambiguous"]')"
check "ambiguedad sin region asignada" "None" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"100000001"}' "http://127.0.0.1:$PORT/api/profile" | jq_get '["region"]')"
check "campos no consultados no traen valor" "None" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"100000001","region":"BR"}' "http://127.0.0.1:$PORT/api/profile" | jq_get '["profile"]["ranks"]["matches"]["value"]')"
# El explorador de perfiles es de solo lectura: no debe crear solicitudes.
REQS_BEFORE="$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/metrics" | jq_get '["total_requests"]')"
curl -s -o /dev/null "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"100000002","region":"BR"}' "http://127.0.0.1:$PORT/api/profile"
curl -s -o /dev/null "${AUTH[@]}" "http://127.0.0.1:$PORT/api/catalog/search?q=Pug"
REQS_AFTER="$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/metrics" | jq_get '["total_requests"]')"
check "GALAXY no crea solicitudes" "$REQS_BEFORE" "$REQS_AFTER"

if [ "$fail" -eq 0 ]; then echo "SMOKE OK"; else echo "SMOKE FAILED"; exit 1; fi
