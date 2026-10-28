#!/usr/bin/env bash
# Arranca el backend en MODO DE PRUEBA para una validacion manual desde un
# telefono de la MISMA red local. No despliega nada, no expone nada a Internet
# y no habilita el envio real.
#
# Que hace:
#   * genera secretos aleatorios de un solo uso (no se reutilizan en produccion),
#   * usa una base SQLite desechable en /tmp,
#   * fuerza LIKES999_DRY_RUN=true y el proveedor simulado,
#   * activa LIKES999_TEST_MODE: el portal es alcanzable desde la LAN, pero el
#     panel /admin, la API /api y la documentacion solo desde loopback,
#   * escucha en 127.0.0.1 por defecto (no visible desde el telefono) y muestra
#     la URL exacta para el telefono solo si se abre a la LAN a proposito.
#
# Uso:
#   bash scripts/run_test_server.sh              # puerto 8000, solo este equipo
#   bash scripts/run_test_server.sh 8080         # otro puerto
#   LIKES999_TEST_BIND=0.0.0.0 bash scripts/run_test_server.sh   # abrir a la LAN
#
# ADVERTENCIA: con LIKES999_TEST_BIND=0.0.0.0, cualquier dispositivo de la MISMA
# red Wi-Fi puede abrir el PORTAL PUBLICO. El panel /admin y la API NO, porque
# LIKES999_TEST_MODE los limita a loopback. Usa una red de confianza y detenlo al
# terminar (Ctrl+C). Nunca lo dejes corriendo en una red publica.
set -u

PORT="${1:-8000}"
BIND="${LIKES999_TEST_BIND:-127.0.0.1}"
DB="${LIKES999_TEST_DB:-/tmp/likes999-prueba.db}"

HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"

# Localiza un interprete con las dependencias: el venv del proyecto o python3.
PY=""
for cand in "$HERE/../.venv/bin/python" "$HERE/.venv/bin/python" "$(command -v python3)"; do
  if [ -n "$cand" ] && [ -x "$cand" ] && "$cand" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
    PY="$cand"; break
  fi
done
if [ -z "$PY" ]; then
  echo "ERROR: no encontre un Python con fastapi y uvicorn instalados." >&2
  echo "Instala las dependencias primero:" >&2
  echo "  python -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

# Secretos de prueba efimeros: se generan ahora y no se guardan en ningun sitio.
rand() { "$PY" -c "import secrets,sys; print(secrets.token_urlsafe(int(sys.argv[1])))" "$1"; }
PEPPER="$(rand 24)"
SESSION="$(rand 40)"
ADMIN_PASS="$(rand 12)"

echo "=============================================================="
echo " LIKES 999 - SERVIDOR DE PRUEBA (modo simulacion)"
echo "=============================================================="
echo " Envio real:        DESACTIVADO (dry-run, proveedor simulado)"
echo " Base de datos:     $DB (desechable; borrala al terminar)"
echo " Escuchando en:     $BIND:$PORT"
echo " Panel /admin:      solo desde loopback (LIKES999_TEST_MODE)"
echo "--------------------------------------------------------------"
echo " Usuario del panel: admin"
echo " Clave del panel:   $ADMIN_PASS"
echo "   (se muestra solo aqui; no se guarda en ningun archivo)"
echo "   (usala en ESTE equipo: el panel no se abre desde el telefono)"
echo "--------------------------------------------------------------"

# IP(s) de la red local para escribir en el telefono. Solo tienen sentido si
# el servidor escucha mas alla de loopback; si no, seria un dato enganoso.
case "$BIND" in
  0.0.0.0|::|[::])
    IPS="$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -vE '^127\.|^$' || true)"
    if [ -n "$IPS" ]; then
      echo " Abre esta direccion en el telefono (misma red Wi-Fi):"
      for ip in $IPS; do echo "   http://$ip:$PORT/"; done
    else
      echo " No pude detectar la IP de la red local. En el telefono usa"
      echo " http://<IP-de-este-equipo>:$PORT/ (mira la IP en los ajustes de red)."
    fi
    ;;
  *)
    echo " Escuchando solo en $BIND: el telefono NO puede alcanzarlo."
    echo " Usa esta URL en este mismo equipo: http://$BIND:$PORT/"
    echo " Para probar desde el telefono (misma red Wi-Fi):"
    echo "   LIKES999_TEST_BIND=0.0.0.0 bash scripts/run_test_server.sh $PORT"
    echo "   (el portal sera alcanzable; /admin y /api seguiran solo en loopback)"
    ;;
esac
echo "--------------------------------------------------------------"
echo " Portal:  /portal     Consulta: /portal/consulta"
echo " Panel:   /admin      (solo desde ESTE equipo; pedira usuario y clave)"
echo " Deten:   Ctrl+C      Luego: rm -f $DB"
echo "=============================================================="
echo

rm -f "$DB" "$DB-wal" "$DB-shm"

export LIKES999_ENV=dev
export LIKES999_DRY_RUN=true
export LIKES999_PROVIDER=simulated
export LIKES999_DATABASE_URL="sqlite:///$DB"
export LIKES999_API_KEY_PEPPER="$PEPPER"
export LIKES999_SESSION_SECRET="$SESSION"
export LIKES999_ADMIN_USERNAME="admin"
export LIKES999_ADMIN_PASSWORD="$ADMIN_PASS"
export LIKES999_ENABLE_API_DOCS=false
export LIKES999_TRUST_FORWARDED_FOR=false
# Panel, API y docs solo desde loopback; el portal publico si es alcanzable.
export LIKES999_TEST_MODE=true

exec "$PY" -m uvicorn app.main:app --host "$BIND" --port "$PORT"
