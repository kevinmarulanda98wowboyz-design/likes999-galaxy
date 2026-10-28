#!/data/data/com.termux/files/usr/bin/bash
# LIKES 999 GALAXY - Limpieza de los datos sinteticos de prueba.
#
# Borra la base de datos desechable y el registro de salida creados por la
# prueba. No toca nada mas del telefono.
#
# Uso:  bash cleanup.sh
set -u

DB="$HOME/likes999-termux.db"
LOG="$HOME/likes999-portal.log"

echo "Borrando datos de prueba (solo los de esta prueba)..."
for f in "$DB" "$DB-wal" "$DB-shm" "$LOG"; do
  if [ -e "$f" ]; then
    rm -f "$f" && echo "  borrado: $f"
  fi
done

echo "Limpieza completada."
echo "Para borrar tambien el paquete completo:  rm -rf ~/likes999-termux-portal"
