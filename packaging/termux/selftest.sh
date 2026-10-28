#!/data/data/com.termux/files/usr/bin/bash
# LIKES 999 GALAXY - Pruebas funcionales del portal (Termux).
#
# Arranca un servidor temporal en un puerto libre, ejecuta portal_selftest.py y
# lo detiene. Todo en local; no sale a Internet.
#
# Uso:  bash selftest.sh
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE" || exit 1

PORT=8199
DB="$HOME/likes999-selftest.db"
LOG="$HOME/likes999-selftest.log"

rm -f "$DB" "$DB-wal" "$DB-shm"

echo "Arrancando servidor temporal en el puerto $PORT..."
python portal_server.py --port "$PORT" --db "$DB" > "$LOG" 2>&1 &
SRV=$!

# Espera a que responda (hasta ~15 s).
READY=0
for _ in $(seq 1 30); do
  if python - "$PORT" <<'PY' >/dev/null 2>&1
import sys, urllib.request
urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/health", timeout=2)
PY
  then READY=1; break; fi
  sleep 0.5
done

if [ "$READY" != "1" ]; then
  echo "ERROR: el servidor no arranco. Registro: $LOG" >&2
  kill "$SRV" 2>/dev/null || true
  exit 1
fi

echo "Servidor listo. Ejecutando pruebas..."
echo
python portal_selftest.py --base-url "http://127.0.0.1:$PORT"
RESULT=$?

echo
echo "Deteniendo servidor temporal..."
kill "$SRV" 2>/dev/null || true
wait "$SRV" 2>/dev/null || true
rm -f "$DB" "$DB-wal" "$DB-shm"

if [ "$RESULT" = "0" ]; then
  echo "TODAS LAS PRUEBAS PASARON."
else
  echo "HUBO FALLOS. Revisa la salida de arriba." >&2
fi
exit "$RESULT"
