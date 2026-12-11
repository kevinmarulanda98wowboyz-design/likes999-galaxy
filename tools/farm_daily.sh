#!/usr/bin/env bash
# Cebado + sonda diario de cuentas PROPIAS (uid+password).
# IMPORTANTE: ejecútalo desde IP RESIDENCIAL (móvil/Termux o proxy residencial),
# NO desde el VPS datacenter, o marcarás las cuentas.
#
# Exporta 3-4 canarios tuyos (cuentas cuyo contador puedas leer), separados por espacios:
#   export FF_CANARIES="449151906 123456789 987654321"
#   export FF_FARM_DIR="/data/farm"
#   ./tools/farm_daily.sh
#
# Cron diario (ejemplo, 12:00):
#   0 12 * * * FF_CANARIES="c1 c2 c3" FF_FARM_DIR=/data/farm /ruta/tools/farm_daily.sh >> /var/log/farm_daily.log 2>&1
set -u
: "${FF_CANARIES:?exporta FF_CANARIES='can1 can2 can3'}"
docker exec -e FF_FARM_DIR="${FF_FARM_DIR:-/data/farm}" likes999-backend sh -lc \
  "PYTHONPATH=/app python /app/tools/guest_farm.py --probe --canary ${FF_CANARIES} --min-level 0 --wait 30"
