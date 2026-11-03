#!/usr/bin/env bash
# Smoke test del backend LIKES 999.
# Arranca uvicorn en un puerto libre, ejecuta peticiones de diagnostico
# no destructivas y comprueba dos cosas:
#   1. que el modo simulacion nunca confirma likes;
#   2. que ningun endpoint de datos responde sin autenticacion.
#
# Uso:  backend/scripts/smoke.sh [puerto]
set -u

PORT="${1:-}"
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
# With no explicit port, ask the OS for a free one. A fixed default collides
# with a leftover server from an earlier run and produces confusing failures.
if [ -z "$PORT" ]; then
  PORT="$("$PY" -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1]);s.close()')"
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
LIKES999_ENABLE_API_DOCS=false \
  "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --no-proxy-headers >"$LOG" 2>&1 &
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

echo "11) Discord: simulacion y tarjeta de resultado (solo lectura)"
check "simulate sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d '{"message":"/like 123456789"}' "http://127.0.0.1:$PORT/api/discord/simulate")"
check "result-card sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d '{"uid":"1"}' "http://127.0.0.1:$PORT/api/discord/result-card")"
check "mencion + comando se parsea" "123456789" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"message":"<@987> /like 123456789 BR"}' "http://127.0.0.1:$PORT/api/discord/simulate" | jq_get '["uid"]')"
check "prefijo legacy se normaliza" "BR" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"message":"!likes 123456789 BR"}' "http://127.0.0.1:$PORT/api/discord/simulate" | jq_get '["region"]')"
check "discord nunca despacha" "False" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"message":"/like 123456789 BR"}' "http://127.0.0.1:$PORT/api/discord/simulate" | jq_get '["would_dispatch"]')"
check "estado solo no confirma" "False" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"1","status":"confirmado"}' "http://127.0.0.1:$PORT/api/discord/result-card" | jq_get '["confirmed"]')"
check "delta del llamante se ignora" "False" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"1","status":"enviado","likes_added":9999}' "http://127.0.0.1:$PORT/api/discord/result-card" | jq_get '["confirmed"]')"
check "aumento medido si confirma" "True" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"1","status":"confirmado","likes_before":10,"likes_after":60}' "http://127.0.0.1:$PORT/api/discord/result-card" | jq_get '["confirmed"]')"
check "contador no medido = no medido" "True" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"1","status":"simulado"}' "http://127.0.0.1:$PORT/api/discord/result-card" | jq_get '["card"].find("no medido") >= 0')"
# El interfaz de Discord es de solo lectura: no debe crear solicitudes.
DREQS_BEFORE="$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/metrics" | jq_get '["total_requests"]')"
curl -s -o /dev/null "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"message":"/like 123456789 BR"}' "http://127.0.0.1:$PORT/api/discord/simulate"
curl -s -o /dev/null "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"1","status":"confirmado","likes_before":1,"likes_after":2}' "http://127.0.0.1:$PORT/api/discord/result-card"
DREQS_AFTER="$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/metrics" | jq_get '["total_requests"]')"
check "Discord no crea solicitudes" "$DREQS_BEFORE" "$DREQS_AFTER"

echo "12) FOLLOWER LAB: consentimiento, dedup y borrado"
check "sin consentimiento = 400" "400" "$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000111","region":"BR","consent":false}' "http://127.0.0.1:$PORT/api/followers")"
FOL_ID="$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000111","region":"BR","consent":true}' "http://127.0.0.1:$PORT/api/followers" | jq_get '["id"]')"
check "registro con consentimiento = id" "True" "$([ -n "$FOL_ID" ] && [ "$FOL_ID" != "None" ] && echo True || echo False)"
check "consentimiento registrado" "True" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/followers/$FOL_ID" | jq_get '["consent_given"]')"
check "region declarada guardada" "BR" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/followers/$FOL_ID" | jq_get '["declared_region"]')"
check "region verificada NO se inventa" "" "$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/followers/$FOL_ID" | jq_get '["verified_region"]')"
check "duplicado = 409" "409" "$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000111","region":"BR","consent":true}' "http://127.0.0.1:$PORT/api/followers")"
check "region no soportada = 400" "400" "$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000222","region":"MARS","consent":true}' "http://127.0.0.1:$PORT/api/followers")"
check "retirada de consentimiento = deleted" "deleted" "$(curl -s "${AUTH[@]}" -X DELETE "http://127.0.0.1:$PORT/api/followers/$FOL_ID" | jq_get '["state"]')"
check "tras retirada = 404" "404" "$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" "http://127.0.0.1:$PORT/api/followers/$FOL_ID")"

echo "13) LIKE VERIFICATION ENGINE: procedencia y confirmacion"
OBS1="$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000333","region":"BR","likes":1000,"source":"profile_read"}' "http://127.0.0.1:$PORT/api/verification/observations" | jq_get '["id"]')"
OBS2="$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000333","region":"BR","likes":1150,"source":"profile_read"}' "http://127.0.0.1:$PORT/api/verification/observations" | jq_get '["id"]')"
check "observacion duplicada = 409" "409" "$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000333","region":"BR","likes":1000,"source":"profile_read"}' "http://127.0.0.1:$PORT/api/verification/observations")"
check "fuente desconocida = 400" "400" "$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000333","likes":5,"source":"inventada"}' "http://127.0.0.1:$PORT/api/verification/observations")"
check "dos lecturas independientes confirman" "True" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d "{\"uid\":\"555000333\",\"before_id\":$OBS1,\"after_id\":$OBS2}" "http://127.0.0.1:$PORT/api/verification/evaluate" | jq_get '["confirmed"]')"
check "delta medido correcto" "150" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d "{\"uid\":\"555000333\",\"before_id\":$OBS1,\"after_id\":$OBS2}" "http://127.0.0.1:$PORT/api/verification/evaluate" | jq_get '["delta"]')"
P1="$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000444","region":"BR","likes":500,"source":"provider_dispatch"}' "http://127.0.0.1:$PORT/api/verification/observations" | jq_get '["id"]')"
P2="$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000444","region":"BR","likes":700,"source":"provider_dispatch"}' "http://127.0.0.1:$PORT/api/verification/observations" | jq_get '["id"]')"
check "el proveedor NO puede confirmar" "False" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d "{\"uid\":\"555000444\",\"before_id\":$P1,\"after_id\":$P2}" "http://127.0.0.1:$PORT/api/verification/evaluate" | jq_get '["confirmed"]')"
check "el proveedor da inconcluso" "inconcluso" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d "{\"uid\":\"555000444\",\"before_id\":$P1,\"after_id\":$P2}" "http://127.0.0.1:$PORT/api/verification/evaluate" | jq_get '["verdict"]')"
check "sin observaciones = no_verificable" "no_verificable" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000555"}' "http://127.0.0.1:$PORT/api/verification/evaluate" | jq_get '["verdict"]')"
# La verificacion es de solo lectura: no debe crear solicitudes de likes.
VREQS_BEFORE="$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/metrics" | jq_get '["total_requests"]')"
curl -s -o /dev/null "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"uid":"555000666","likes":10,"source":"manual"}' "http://127.0.0.1:$PORT/api/verification/observations"
VREQS_AFTER="$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/metrics" | jq_get '["total_requests"]')"
check "verificacion no crea solicitudes" "$VREQS_BEFORE" "$VREQS_AFTER"

echo "14) PROVIDER GATEWAY: capacidades explicitas y coste (solo lectura)"
check "gateway estimate responde" "simulated" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"amount":100,"region":"BR"}' "http://127.0.0.1:$PORT/api/gateway/estimate" | jq_get '["provider"]')"
check "region declarada se acepta" "True" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"amount":100,"region":"BR"}' "http://127.0.0.1:$PORT/api/gateway/estimate" | jq_get '["region_check"]["allowed"]')"
check "region NO declarada se rechaza" "False" "$(curl -s "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"amount":100,"region":"MARS"}' "http://127.0.0.1:$PORT/api/gateway/estimate" | jq_get '["region_check"]["allowed"]')"
check "sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d '{"amount":100}' "http://127.0.0.1:$PORT/api/gateway/estimate")"
# El gateway es de solo lectura: no debe crear solicitudes.
GREQS_BEFORE="$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/metrics" | jq_get '["total_requests"]')"
curl -s -o /dev/null "${AUTH[@]}" -X POST -H 'Content-Type: application/json' -d '{"amount":100,"region":"BR"}' "http://127.0.0.1:$PORT/api/gateway/estimate"
GREQS_AFTER="$(curl -s "${AUTH[@]}" "http://127.0.0.1:$PORT/api/metrics" | jq_get '["total_requests"]')"
check "gateway no crea solicitudes" "$GREQS_BEFORE" "$GREQS_AFTER"

echo "15) PORTAL PUBLICO: token opaco, sin enumeracion, envio real bloqueado"
check "portal publico = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/portal")"
check "portal avisa envio deshabilitado" "True" "$(curl -s "http://127.0.0.1:$PORT/portal" | grep -q 'sin envio real\|sin envío real' && echo True || echo False)"
check "portal no pide contrasena" "False" "$(curl -s "http://127.0.0.1:$PORT/portal" | grep -q 'type=\"password\"' && echo True || echo False)"
check "solicitud sin consentimiento = 400" "400" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/portal/solicitud" --data-urlencode 'uid=100000001' --data-urlencode 'region=US')"
check "consentimiento falso no vale = 400" "400" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/portal/solicitud" --data-urlencode 'uid=100000001' --data-urlencode 'region=US' --data-urlencode 'consent=on')"
SUBPAGE="$TMP/sub.html"
check "solicitud valida = 200" "200" "$(curl -s -o "$SUBPAGE" -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/portal/solicitud" --data-urlencode 'uid=100000001' --data-urlencode 'region=US' --data-urlencode 'consent=true')"
check "no se muestra como confirmada" "False" "$(grep -q 'Entrega confirmada' "$SUBPAGE" && echo True || echo False)"
PTOKEN="$("$PY" -c "import re,html,sys;t=open('$SUBPAGE').read();m=re.search(r'class=\"mono\">([^<]+)</div>',t);print(html.unescape(m.group(1)).strip() if m else '')")"
check "token tiene entropia suficiente" "True" "$([ ${#PTOKEN} -ge 40 ] && echo True || echo False)"
check "consulta por token = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/portal/consulta" --data-urlencode "token=$PTOKEN")"
check "token desconocido = 404" "404" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/portal/consulta" --data-urlencode 'token=zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz')"
check "no se consulta por UID = 404" "404" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/portal/consulta" --data-urlencode 'uid=100000001')"
check "retirada de consentimiento = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/portal/retirar" --data-urlencode "token=$PTOKEN")"
check "token retirado ya no resuelve = 404" "404" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/portal/consulta" --data-urlencode "token=$PTOKEN")"

echo "16) PANEL ADMIN: sesion, CSRF y escape"
check "login pagina = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/admin/login")"
check "login correcto = 303" "303" "$(curl -s -o /dev/null -w '%{http_code}' -c "$TMP/acj.txt" -X POST "http://127.0.0.1:$PORT/admin/login" --data-urlencode "username=$ADMIN_USER" --data-urlencode "password=$ADMIN_PASS")"
check "cookie HttpOnly" "True" "$(grep -qi 'HttpOnly' "$TMP/acj.txt" && echo True || echo False)"
check "login incorrecto = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/admin/login" --data-urlencode "username=$ADMIN_USER" --data-urlencode 'password=wrong')"
check "dashboard con sesion = 200" "200" "$(curl -s -b "$TMP/acj.txt" -o "$TMP/dash.html" -w '%{http_code}' "http://127.0.0.1:$PORT/admin")"
check "panel declara modo simulacion" "True" "$(grep -q 'SIMULACION' "$TMP/dash.html" && echo True || echo False)"
check "participantes con sesion = 200" "200" "$(curl -s -b "$TMP/acj.txt" -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/admin/participantes")"
check "solicitudes con sesion = 200" "200" "$(curl -s -b "$TMP/acj.txt" -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/admin/solicitudes")"
check "logout sin CSRF = 403" "403" "$(curl -s -o /dev/null -w '%{http_code}' -b "$TMP/acj.txt" -X POST "http://127.0.0.1:$PORT/admin/logout" --data-urlencode 'csrf_token=wrong')"

# XSS: un UID malicioso no debe ejecutarse en el panel.
curl -s -o /dev/null "${AUTH[@]}" -X POST -H 'Content-Type: application/json' \
  -d '{"uid":"<script>alert(1)</script>","region":"BR","amount":1}' "http://127.0.0.1:$PORT/api/requests"
XSSPAGE="$TMP/xss.html"
curl -s -b "$TMP/acj.txt" -o "$XSSPAGE" "http://127.0.0.1:$PORT/admin/solicitudes"
check "sin script crudo en el panel" "False" "$(grep -q '<script>alert(1)</script>' "$XSSPAGE" && echo True || echo False)"
check "valor escapado presente" "True" "$(grep -q '&lt;scr' "$XSSPAGE" && echo True || echo False)"

echo "17) DEFENSAS ANADIDAS EN MISION 5"
# Limite de intentos de login (D-M5-2).
LOGIN_BLOCKED="False"
for i in $(seq 1 25); do
  code="$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/admin/login" \
    --data-urlencode "username=$ADMIN_USER" --data-urlencode "password=wrong$i")"
  if [ "$code" = "429" ]; then LOGIN_BLOCKED="True"; break; fi
done
check "el login limita los intentos fallidos" "True" "$LOGIN_BLOCKED"

# Una IP falsificada no debe reiniciar el contador (D-M5-3).
check "X-Forwarded-For falsificado no evade el limite" "429" \
  "$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/admin/login" \
     -H 'X-Forwarded-For: 10.9.9.9' --data-urlencode "username=$ADMIN_USER" --data-urlencode 'password=wrong')"

# La documentacion interactiva no debe estar servida (D-M5-4).
check "openapi.json no expuesto = 404" "404" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/openapi.json")"
check "/docs no expuesto = 404" "404" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/docs")"

# La retirada debe borrar tambien la IP del cliente (D-M5-1).
P2PAGE="$TMP/sub2.html"
curl -s -o "$P2PAGE" -X POST "http://127.0.0.1:$PORT/portal/solicitud" \
  --data-urlencode 'uid=100000002' --data-urlencode 'region=BR' --data-urlencode 'consent=true'
# El HTML se lee de un archivo, nunca se interpola en la linea de comandos: la
# cabecera y la barra inferior hacen que una pagina pase de los 128 KB de
# ARG_MAX y el `python -c` muere con "Argument list too long".
PTOKEN2="$("$PY" -c "import re,html;t=open('$P2PAGE').read();m=re.search(r'class=\"mono\">([^<]+)</div>',t);print(html.unescape(m.group(1)).strip() if m else '')")"
curl -s -o /dev/null -X POST "http://127.0.0.1:$PORT/portal/retirar" --data-urlencode "token=$PTOKEN2"
check "UID borrado tras la retirada" "0" \
  "$("$PY" -c "
import sqlite3
c=sqlite3.connect('$DB')
n=c.execute(\"select count(*) from public_submissions where uid!=''\").fetchone()[0]
print(n)")"
check "IP borrada tras la retirada" "0" \
  "$("$PY" -c "
import sqlite3
c=sqlite3.connect('$DB')
n=c.execute(\"select count(*) from public_submissions where state='deleted' and client_ip!=''\").fetchone()[0]
print(n)")"

if [ "$fail" -eq 0 ]; then echo "SMOKE OK"; else echo "SMOKE FAILED"; exit 1; fi
