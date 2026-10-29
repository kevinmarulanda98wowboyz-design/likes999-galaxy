#!/data/data/com.termux/files/usr/bin/bash
# LIKES 999 GALAXY - Comprobacion del entorno para el MOTOR (galaxy_engine).
#
# NO modifica nada: solo comprueba Python, la version y que el motor importe.
# Uso:  bash install.sh
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE" || exit 1

echo "== LIKES 999 GALAXY - comprobacion del motor =="

PY="$(command -v python || command -v python3 || true)"
if [ -z "$PY" ]; then
  echo "ERROR: no encontre Python. Instalalo con:  pkg install -y python"
  exit 1
fi
echo "Python:        $("$PY" --version 2>&1)"

if ! "$PY" -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"; then
  echo "ERROR: se requiere Python 3.10 o superior."
  exit 1
fi
echo "Version:       OK (>=3.10)"

if "$PY" -c "import sqlite3" 2>/dev/null; then
  echo "sqlite3:       OK"
else
  echo "sqlite3:       FALTA (la cola de tareas y el laboratorio lo necesitan)"
  exit 1
fi

if "$PY" -m scripts.galaxy_engine status >/dev/null 2>&1; then
  echo "Motor:         OK (scripts.galaxy_engine importa y arranca)"
else
  echo "Motor:         FALLO al importar. Ejecuta:  $PY -m scripts.galaxy_engine status"
  exit 1
fi

echo
echo "Listo. Prueba ahora:"
echo "  $PY -m scripts.galaxy_engine doctor"
echo "  $PY -m scripts.galaxy_engine status"
