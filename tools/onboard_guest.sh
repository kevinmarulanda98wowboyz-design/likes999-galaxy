#!/usr/bin/env bash
# T-38 — alta guiada de UNA cuenta de invitado (no crea cuentas sola).
#
#   tools/onboard_guest.sh
#   tools/onboard_guest.sh --phone R58M1234ABC   # limpia y abre el juego por adb
#
# Pasos: cerrar la sesion de invitado -> backup HyperOS -> extract_from_backup
# -> append al CSV. El script no inventa pasos ni crea cuentas: espera al
# operador en cada punto y solo automatiza `pm clear` + `am start` si se pasa
# el dispositivo.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PYTHON:-python3}"
PHONE=""
CSV="${CSV:-guests.csv}"

while [ $# -gt 0 ]; do
  case "$1" in
    --phone) PHONE="${2:-}"; shift 2 ;;
    --csv) CSV="${2:-}"; shift 2 ;;
    -h|--help)
      echo "uso: tools/onboard_guest.sh [--phone SERIAL] [--csv guests.csv]"
      exit 0
      ;;
    *) echo "opcion desconocida: $1" >&2; exit 2 ;;
  esac
done

echo "== Alta de una cuenta de invitado (5-8 min) =="
echo "1) En el juego: Ajustes -> Cerrar sesion. El invitado debe quedar sin"
echo "   vincular (ni Facebook ni Google)."
echo ""
if [ -n "$PHONE" ]; then
  echo "2) Limpiando datos de Free Fire en $PHONE (borra el invitado local)..."
  adb -s "$PHONE" shell pm clear com.dti.freefire >/dev/null
  echo "   Abriendo el juego; espera a que cree el invitado nuevo."
  adb -s "$PHONE" shell am start -n com.dti.freefire/com.dti.freefire.SplashActivity >/dev/null || \
    adb -s "$PHONE" shell monkey -p com.dti.freefire -c android.intent.category.LAUNCHER 1 >/dev/null
  read -r -p "   Pulsa Enter cuando el invitado nuevo este en el lobby... " _
else
  echo "2) Cierra la sesion del invitado a mano y vuelve a entrar para que el"
  echo "   juego cree la cuenta nueva."
fi
echo ""
echo "3) Backup local: Ajustes de HyperOS -> Copia de seguridad -> Copia local."
echo "   Copia solo Free Fire y guarda el .zip en el telefono."
echo ""
echo "4) Extrae el token del backup:"
echo "   $PY $DIR/extract_from_backup.py <backup.zip> --out /tmp/uno.csv --allow-unknown-region"
echo ""
echo "5) Anade la fila al CSV del lote (una sola cabecera):"
echo "   tail -n +2 /tmp/uno.csv >> $CSV"
echo ""
echo "6) Resuelve la region cuando puedas (no se adivina):"
echo "   $PY $DIR/resolve_identity.py --csv $CSV --region BR"
echo ""
echo "Ritmo real: 5-8 min por cuenta (~9/hora). Cambia de IP en modo avion."
echo "Ver docs/garena/ALTA-INVITADOS.md para el umbral por dispositivo."
