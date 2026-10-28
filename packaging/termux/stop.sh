#!/data/data/com.termux/files/usr/bin/bash
# LIKES 999 GALAXY - Parada segura del portal.
#
# Detiene SOLO el proceso de portal_server.py de este proyecto. No usa patrones
# genericos como "python", para no matar otros procesos de Termux.
#
# Uso:  bash stop.sh
set -u

echo "Buscando el servidor del portal..."

# Busca el PID exacto cuyo comando menciona portal_server.py.
PIDS="$(pgrep -f "portal_server.py" 2>/dev/null || true)"

if [ -z "$PIDS" ]; then
  echo "No hay ningun servidor del portal en marcha."
  exit 0
fi

for pid in $PIDS; do
  echo "Deteniendo proceso $pid..."
  kill "$pid" 2>/dev/null || true
done

sleep 1

REST="$(pgrep -f "portal_server.py" 2>/dev/null || true)"
if [ -n "$REST" ]; then
  echo "Forzando la parada de: $REST"
  for pid in $REST; do kill -9 "$pid" 2>/dev/null || true; done
fi

echo "Servidor detenido."
echo "Para borrar los datos de prueba:  bash cleanup.sh"
