#!/usr/bin/env bash
# Captura el flujo de vinculación OAuth. Requiere SER y LOGF.
set -Eeuo pipefail
: "${SER:?falta SER}" "${LOGF:?falta LOGF}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export SER LOGF
export MITM_WAIT="${MITM_WAIT:-300}"
export MITM_PORT="${MITM_PORT:-8080}"
mkdir -p "$(dirname "$LOGF")"

# Identidad nueva: sin esto el uid de invitado se repite y farm:<uid> colisiona.
adb -s "$SER" shell pm clear com.dts.freefireth >/dev/null 2>&1 || true

bash "$HERE/mitm_capture.sh"

if grep -q '^OAUTH' "$LOGF" 2>/dev/null; then
  echo "== OAuth visto en el log"
else
  echo "== AVISO: no se vio OAUTH; probar el otro proveedor o revisar el proxy" >&2
fi
if grep -q '^TOKEN' "$LOGF" 2>/dev/null; then
  echo "== sesion capturada"
else
  echo "== AVISO: OAuth sin sesion posterior (MajorLogin no capturado)" >&2
fi
