#!/usr/bin/env bash
# Ejecuta guest_farm desde el bundle (IP residencial del móvil).
# Ejemplos:
#   bash run.sh --create 10 --region US --pause 3
#   bash run.sh --list
#   bash run.sh --probe --canary 449151906 111111111 222222222 --min-level 0 --wait 30
#   bash run.sh --history
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${FF_FARM_DIR:-$HOME/ff_farm_data}"
set -a
if [ -f "$HERE/config.env" ]; then . "$HERE/config.env"; fi
if [ -f "$DATA/config.env" ]; then . "$DATA/config.env"; fi
set +a
export PYTHONPATH="$HERE${PYTHONPATH:+:$PYTHONPATH}"
export LIKES999_GARENA_CONFIG="${LIKES999_GARENA_CONFIG:-$HERE/config/garena.yaml}"
export FF_FARM_DIR="$DATA"
exec python "$HERE/guest_farm.py" "$@"
