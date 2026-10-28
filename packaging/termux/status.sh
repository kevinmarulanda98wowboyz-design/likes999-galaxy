#!/data/data/com.termux/files/usr/bin/bash
# LIKES 999 GALAXY - Comprobacion de estado y conectividad local.
#
# Comprueba, sin instalar nada, que el portal responde en 127.0.0.1 y que las
# rutas administrativas NO existen. Es una comprobacion de solo lectura.
#
# Uso:  bash status.sh [puerto]     (puerto por defecto: 8000)
set -u

PORT="${1:-8000}"
BASE="http://127.0.0.1:$PORT"

# curl viene con Termux, pero si faltara usamos python.
fetch() {
  if command -v curl >/dev/null 2>&1; then
    curl -s -o /dev/null -w "%{http_code}" "$1"
  else
    python - "$1" <<'PY'
import sys, urllib.request, urllib.error
try:
    with urllib.request.urlopen(sys.argv[1], timeout=5) as r:
        print(r.status)
except urllib.error.HTTPError as e:
    print(e.code)
except Exception:
    print("000")
PY
  fi
}

echo "LIKES 999 GALAXY - estado del portal"
echo "Servidor: $BASE"
echo

if [ "$(fetch "$BASE/health")" = "000" ]; then
  echo "El servidor NO responde en el puerto $PORT."
  echo "Arrancalo con:  bash start.sh $PORT"
  exit 1
fi

echo "Paginas publicas (deben ser 200):"
for p in / /portal /privacidad /portal/consulta /health; do
  printf "  %-18s %s\n" "$p" "$(fetch "$BASE$p")"
done

echo
echo "Rutas administrativas (deben ser 404; no existen en el servidor movil):"
for p in /admin /admin/login /api/requests /docs /redoc /openapi.json; do
  printf "  %-18s %s\n" "$p" "$(fetch "$BASE$p")"
done

echo
if command -v curl >/dev/null 2>&1; then
  echo "Estado del servicio:"
  curl -s "$BASE/health"
  echo
fi

echo
echo "Abre en el navegador:  $BASE/"
