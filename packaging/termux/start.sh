#!/data/data/com.termux/files/usr/bin/bash
# LIKES 999 GALAXY - Arranque del portal publico en Termux.
#
# Arranca el servidor SOLO en 127.0.0.1 (loopback). No expone el panel, no
# abre puertos a Internet y no envia likes reales (modo simulacion forzado).
#
# Uso:  bash start.sh [puerto]     (puerto por defecto: 8000)
set -u

PORT="${1:-8000}"
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE" || exit 1

# Base de datos desechable, independiente de los datos de desarrollo.
DB="$HOME/likes999-termux.db"
LOG="$HOME/likes999-portal.log"

# Puerto en uso: no arrancar dos servidores.
if command -v curl >/dev/null 2>&1 && curl -s -o /dev/null "http://127.0.0.1:$PORT/health"; then
  echo "Ya hay un servidor respondiendo en el puerto $PORT."
  echo "Abre:  http://127.0.0.1:$PORT/"
  exit 0
fi

echo "Arrancando LIKES 999 GALAXY (portal publico) en el puerto $PORT..."
echo "Base de datos desechable: $DB"
echo "Registro de salida:       $LOG"
echo
python portal_server.py --port "$PORT" --db "$DB" 2>&1 | tee "$LOG"
