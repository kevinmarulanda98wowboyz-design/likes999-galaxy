#!/usr/bin/env bash
# Verificacion Docker de LIKES 999.
#
# Comprueba los tres comportamientos que exige el criterio de aceptacion:
#   1. arranque normal en modo prueba (dry-run) y auth funcionando;
#   2. rechazo de arranque en produccion si faltan los secretos obligatorios;
#   3. arranque correcto en produccion cuando los secretos estan presentes.
#
# Uso:  docker/verify-startup.sh [imagen]
set -u

IMAGE="${1:-likes999-backend:test}"
HERE="$(cd "$(dirname "$0")" && pwd)"
fail=0

note() { printf '\n=== %s ===\n' "$1"; }
ok()   { printf '  ok   %s\n' "$1"; }
bad()  { printf '  FAIL %s\n' "$1"; fail=1; }

wait_http() { # url, intentos
  for _ in $(seq 1 "${2:-30}"); do
    curl -sf "$1" >/dev/null 2>&1 && return 0
    sleep 0.5
  done
  return 1
}

note "0) Construir imagen"
if docker build -t "$IMAGE" -f "$HERE/../Dockerfile" "$HERE/.." >/dev/null 2>&1; then
  ok "imagen construida"
else
  bad "no se pudo construir la imagen"; exit 1
fi

# ---------------------------------------------------------------------------
note "1) Arranque normal (modo prueba, dry-run)"
docker rm -f k999-verify-test >/dev/null 2>&1
docker run -d --name k999-verify-test -p 18777:8000 \
  -e LIKES999_DRY_RUN=true \
  -e LIKES999_API_KEY_PEPPER="verify-pepper-at-least-16-chars" \
  -e LIKES999_BOOTSTRAP_API_KEY="k999_verify_bootstrap-key-1234567890abcdef" \
  -e LIKES999_ADMIN_PASSWORD="verify-admin-password" \
  "$IMAGE" >/dev/null 2>&1

if wait_http "http://127.0.0.1:18777/health"; then
  ok "servidor responde en /health"
  body="$(curl -s http://127.0.0.1:18777/health)"
  case "$body" in *'"dry_run":true'*) ok "dry_run=true";; *) bad "dry_run no es true: $body";; esac
  case "$body" in *'<oculto>'*) ok "DSN oculto";; *) bad "DSN no oculto: $body";; esac

  code="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18777/api/metrics)"
  [ "$code" = "401" ] && ok "sin clave = 401" || bad "sin clave = $code (esperado 401)"

  code="$(curl -s -o /dev/null -w '%{http_code}' \
    -H 'X-API-Key: k999_verify_bootstrap-key-1234567890abcdef' \
    http://127.0.0.1:18777/api/metrics)"
  [ "$code" = "200" ] && ok "con clave = 200" || bad "con clave = $code (esperado 200)"
else
  bad "el servidor no arranco"; docker logs k999-verify-test 2>&1 | tail -5
fi
docker rm -f k999-verify-test >/dev/null 2>&1

# ---------------------------------------------------------------------------
note "2) Produccion SIN secretos (debe rechazar el arranque)"
docker rm -f k999-verify-bad >/dev/null 2>&1
docker run -d --name k999-verify-bad -e LIKES999_ENV=production "$IMAGE" >/dev/null 2>&1
sleep 7
state="$(docker inspect -f '{{.State.Status}}' k999-verify-bad 2>/dev/null)"
[ "$state" = "exited" ] && ok "contenedor terminado (no sigue corriendo)" \
                        || bad "estado = $state (esperado exited)"
if docker logs k999-verify-bad 2>&1 | grep -q "Configuracion insegura"; then
  ok "el log explica el rechazo"
else
  bad "el log no menciona 'Configuracion insegura'"
fi
docker rm -f k999-verify-bad >/dev/null 2>&1

# ---------------------------------------------------------------------------
note "3) Produccion CON secretos validos (debe arrancar)"
docker rm -f k999-verify-ok >/dev/null 2>&1
docker run -d --name k999-verify-ok -p 18778:8000 \
  -e LIKES999_ENV=production \
  -e LIKES999_DRY_RUN=true \
  -e LIKES999_API_KEY_PEPPER="verify-strong-production-pepper-123456" \
  -e LIKES999_BOOTSTRAP_API_KEY="k999_verify_prod-bootstrap-1234567890abcd" \
  -e LIKES999_ADMIN_PASSWORD="verify-strong-production-admin-pass" \
  "$IMAGE" >/dev/null 2>&1

if wait_http "http://127.0.0.1:18778/health"; then
  ok "servidor de produccion responde"
else
  bad "el servidor de produccion no arranco"; docker logs k999-verify-ok 2>&1 | tail -5
fi
docker rm -f k999-verify-ok >/dev/null 2>&1

# ---------------------------------------------------------------------------
if [ "$fail" -eq 0 ]; then
  printf '\nDOCKER VERIFY OK\n'
else
  printf '\nDOCKER VERIFY FAILED\n'
fi
exit "$fail"
