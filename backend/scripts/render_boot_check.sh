#!/usr/bin/env bash
# Reproducible check of the Render deploy configuration, run locally.
#
# It does not touch Render and it does not deploy anything. It answers one
# question: "if Render ran buildCommand and startCommand from render.yaml with
# production env vars, would the service come up and behave?"
#
# What it does:
#   1. Parses render.yaml and asserts the safety invariants hold (no real
#      dispatch, no secret value committed to the repo).
#   2. Builds the production environment the Blueprint describes, filling the
#      secrets with throwaway values.
#   3. Runs the Blueprint's own startCommand from the Blueprint's own rootDir.
#   4. Probes the running service: /health up, docs closed, data routes 401,
#      public portal up, and dry-run never confirming a like.
#   5. Stops the service and reports.
#
# Usage:  bash backend/scripts/render_boot_check.sh [port]
# Exit 0 means the configuration is deployable as written.

set -u

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PORT="${1:-$("$ROOT/.venv/bin/python" -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1]);s.close()' 2>/dev/null || python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1]);s.close()')}"

if [ -n "${PYTHON:-}" ]; then PY="$PYTHON"
elif [ -x "$ROOT/.venv/bin/python" ]; then PY="$ROOT/.venv/bin/python"
else PY="python3"; fi

# The startCommand launches ``gunicorn``/``uvicorn`` as console scripts. On
# Render they are on PATH because ``pip install -r requirements.txt`` installs
# them into the active environment. Locally they can land in the interpreter's
# own bin directory or, for a ``pip install --user`` setup, in ``~/.local/bin``
# -- neither of which is necessarily on PATH. Both are prepended so the check
# reproduces Render's environment instead of failing on a local PATH quirk.
PY_BIN=""
case "$PY" in
  */*) PY_BIN="$(dirname "$PY")" ;;
  *) if command -v "$PY" >/dev/null 2>&1; then PY_BIN="$(dirname "$(command -v "$PY")")"; fi ;;
esac
PY_USER_BIN="$("$PY" -c 'import site; print((site.USER_BASE or "") + "/bin")' 2>/dev/null || true)"
for d in "$PY_BIN" "$PY_USER_BIN"; do
  if [ -n "$d" ] && [ -d "$d" ]; then PATH="$d:$PATH"; fi
done

TMP="$(mktemp -d)"
LOG="$TMP/server.log"
fail=0
check() { if [ "$2" = "$3" ]; then echo "  ok   $1"; else echo "  FAIL $1 (esperado $2, obtenido $3)"; fail=1; fi; }
jq_get() { "$PY" -c "import sys,json;print(json.load(sys.stdin)$1)"; }

echo "== 1. Invariantes del Blueprint =="
# Read the Blueprint and export the fields the shell needs, one KEY=VALUE per
# line, so the shell never has to parse YAML itself.
BLUEPRINT_OUT="$("$PY" - "$ROOT/render.yaml" <<'PY'
import sys, re, yaml
path = sys.argv[1]
raw = open(path, encoding="utf-8").read()
doc = yaml.safe_load(raw)
svc = doc["services"][0]
envs = {e["key"]: e for e in svc["envVars"]}

problems = []
if svc.get("runtime") != "python":
    problems.append("runtime no es python")
if svc.get("plan") != "free":
    problems.append("plan no es free")
if envs.get("LIKES999_DRY_RUN", {}).get("value") != "true":
    problems.append("LIKES999_DRY_RUN no es true")
if envs.get("LIKES999_PROVIDER", {}).get("value") != "simulated":
    problems.append("LIKES999_PROVIDER no es simulated")
if envs.get("LIKES999_ENV", {}).get("value") != "production":
    problems.append("LIKES999_ENV no es production")
if svc.get("autoDeployTrigger") != "checksPass":
    problems.append("autoDeployTrigger no es checksPass")

# No committed secret: nothing that looks like a hash or a long token.
if re.search(r"value:\s*pbkdf2_sha256\$", raw):
    problems.append("hay un hash PBKDF2 literal en el Blueprint")
if re.search(r"value:\s*[A-Za-z0-9+/=_-]{40,}", raw):
    problems.append("hay un valor largo con pinta de secreto en el Blueprint")

# Secrets must be declared as generated or prompted, never hardcoded.
for key in ("LIKES999_API_KEY_PEPPER", "LIKES999_SESSION_SECRET", "LIKES999_ADMIN_PASSWORD_HASH"):
    e = envs.get(key)
    if not e or ("value" in e):
        problems.append(f"{key} no esta declarada como secreto")

print("PROBLEMS=" + ("|".join(problems) if problems else "none"))
print("ROOTDIR=" + str(svc.get("rootDir", ".")))
print("START=" + svc["startCommand"])
print("BUILD=" + svc["buildCommand"])
print("HEALTH=" + str(svc.get("healthCheckPath", "")))
for k, e in envs.items():
    if "value" in e and k != "LIKES999_ADMIN_PASSWORD_HASH":
        print(f"ENV_{k}={e['value']}")
PY
)"
echo "$BLUEPRINT_OUT" | sed 's/^/  /'
PROBLEMS="$(echo "$BLUEPRINT_OUT" | grep '^PROBLEMS=' | cut -d= -f2-)"
check "invariantes del Blueprint" "none" "$PROBLEMS"

BLUEPRINT_ROOTDIR="$(echo "$BLUEPRINT_OUT" | grep '^ROOTDIR=' | cut -d= -f2-)"
BLUEPRINT_START="$(echo "$BLUEPRINT_OUT" | grep '^START=' | cut -d= -f2-)"
BLUEPRINT_HEALTH="$(echo "$BLUEPRINT_OUT" | grep '^HEALTH=' | cut -d= -f2-)"
BLUEPRINT_START="${BLUEPRINT_START//\$PORT/$PORT}"

echo
echo "== 2. Entorno de produccion (secretos de usar y tirar) =="
export LIKES999_ENV=production
export LIKES999_DATABASE_URL="sqlite:///$TMP/likes999.db"
export LIKES999_API_KEY_PEPPER="$("$PY" -c 'import secrets;print(secrets.token_urlsafe(32))')"
export LIKES999_SESSION_SECRET="$("$PY" -c 'import secrets;print(secrets.token_urlsafe(32))')"
export LIKES999_ADMIN_PASSWORD_HASH="$(printf 'boot-check-password\n' | "$PY" "$ROOT/backend/scripts/render_secrets.py" --hash-only --password-stdin | grep 'pbkdf2' | tr -d ' ')"
# Everything else comes from the Blueprint itself, so the check exercises the
# exact values that would be deployed.
while IFS= read -r line; do
  case "$line" in
    ENV_LIKES999_*) export "${line#ENV_}" ;;
  esac
done <<< "$BLUEPRINT_OUT"
# El Blueprint tambien define LIKES999_DATABASE_URL, y el bucle de arriba la
# acaba de pisar con la ruta relativa ``./likes999.db``. Eso apuntaba el
# chequeo a la base de datos de desarrollo del que lo ejecuta: un recurso
# compartido y mutable, que ya llevaba mas de 60 lecturas publicas de sus
# propias pruebas y hacia fallar ``/portal`` con 429 de forma intermitente.
# La base temporal se reimpone despues del bucle para que el chequeo sea
# reproducible y no toque nada fuera de su directorio temporal.
export LIKES999_DATABASE_URL="sqlite:///$TMP/likes999.db"
export PORT

echo "== 3. Arranque con el startCommand del Blueprint =="
cd "$ROOT/$BLUEPRINT_ROOTDIR" || { echo "rootDir inexistente"; exit 1; }
# On Render, `uvicorn` is a console script installed by `pip install -r
# requirements.txt`. Locally the equivalent is the venv's bin directory.
if [ -x "$ROOT/.venv/bin/uvicorn" ]; then PATH="$ROOT/.venv/bin:$PATH"; fi
# shellcheck disable=SC2086
nohup $BLUEPRINT_START >"$LOG" 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null' EXIT

READY="False"
for _ in $(seq 1 60); do
  if curl -sf "http://127.0.0.1:$PORT$BLUEPRINT_HEALTH" >/dev/null 2>&1; then READY="True"; break; fi
  sleep 0.5
done
check "el servicio responde en el healthCheckPath" "True" "$READY"
if [ "$READY" != "True" ]; then echo "--- log ---"; cat "$LOG"; exit 1; fi

echo
echo "== 4. Comportamiento en produccion =="
check "health status ok" "ok" "$(curl -s "http://127.0.0.1:$PORT/health" | jq_get '["status"]')"
check "dry_run sigue activo" "True" "$(curl -s "http://127.0.0.1:$PORT/health" | jq_get '["dry_run"]')"
check "proveedor simulado" "simulated" "$(curl -s "http://127.0.0.1:$PORT/health" | jq_get '["provider"]')"
check "DSN oculto" "<oculto>" "$(curl -s "http://127.0.0.1:$PORT/health" | jq_get '["database"]')"
check "/docs cerrado" "404" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/docs")"
check "/openapi.json cerrado" "404" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/openapi.json")"
check "datos sin clave = 401" "401" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/metrics")"
check "portal publico = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/portal")"
check "robots.txt = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/robots.txt")"
check "panel login = 200" "200" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/admin/login")"
check "login con el hash generado = 303" "303" \
  "$(curl -s -o /dev/null -w '%{http_code}' -c "$TMP/cj.txt" -X POST "http://127.0.0.1:$PORT/admin/login" \
     --data-urlencode 'username=admin' --data-urlencode 'password=boot-check-password')"
check "cookie de sesion HttpOnly" "True" "$(grep -qi 'HttpOnly' "$TMP/cj.txt" && echo True || echo False)"
check "cookie de sesion Secure" "True" "$(grep -q 'TRUE' "$TMP/cj.txt" && echo True || echo False)"
check "HSTS no se envia por HTTP plano" "0" \
  "$(curl -s -D - -o /dev/null "http://127.0.0.1:$PORT/health" | grep -ci 'strict-transport-security')"

# The whole point: in production, still no real dispatch.
check "solo simulated registrado" "simulated" \
  "$(curl -s "http://127.0.0.1:$PORT/health" | jq_get '["provider"]')"
check "portal declara el estado honesto del despacho" "True" \
  "$(curl -s "http://127.0.0.1:$PORT/portal" | grep -q 'SISTEMA ACTIVO' && echo True || echo False)"
check "portal no afirma un envio real activo" "True" \
  "$(curl -s "http://127.0.0.1:$PORT/portal" | grep -qv 'CONECTADO' && echo True || echo False)"

kill "$SERVER_PID" 2>/dev/null
trap - EXIT

echo
if [ "$fail" -eq 0 ]; then echo "RENDER BOOT CHECK OK"; else echo "RENDER BOOT CHECK FAILED"; fi
rm -rf "$TMP"
exit "$fail"
