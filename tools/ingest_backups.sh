#!/usr/bin/env bash
# T-38 — ingesta de una carpeta de backups HyperOS en un solo CSV.
#
#   tools/ingest_backups.sh ./backups
#   tools/ingest_backups.sh ./backups --import   # ademas importa con cooldown 0
#
# Deduplica por openId y avisa de los repetidos sin abortar el lote. No crea
# cuentas: solo lee backups que el operador ya hizo.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PYTHON:-python3}"

FOLDER=""
IMPORT=0
OUT="guests.csv"
for arg in "$@"; do
  case "$arg" in
    --import) IMPORT=1 ;;
    --out=*) OUT="${arg#--out=}" ;;
    -*) echo "opcion desconocida: $arg" >&2; exit 2 ;;
    *) FOLDER="$arg" ;;
  esac
done
if [ -z "$FOLDER" ]; then
  echo "uso: tools/ingest_backups.sh <carpeta> [--import] [--out=guests.csv]" >&2
  exit 2
fi

"$PY" "$DIR/ingest_backups.py" "$FOLDER" --out "$OUT"

if [ "$IMPORT" = "1" ]; then
  echo ""
  echo "Importando con --cooldown-horas 0 (invitados recien creados)..."
  "$PY" "$DIR/import_guests.py" --csv "$OUT" --cooldown-horas 0 --allow-unknown-region
fi
