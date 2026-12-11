#!/usr/bin/env bash
# Instala dependencias en Termux y verifica imports del bundle.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[1/3] Python..."
if ! command -v python >/dev/null 2>&1; then
  pkg install -y python
fi

echo "[2/3] Dependencias: pycryptodome httpx pyyaml protobuf..."
pip install --upgrade --quiet pycryptodome httpx pyyaml protobuf

echo "[3/3] Verificando imports y claves AES..."
set -a
if [ -f "$HERE/config.env" ]; then . "$HERE/config.env"; fi
set +a
PYTHONPATH="$HERE" LIKES999_GARENA_CONFIG="$HERE/config/garena.yaml" \
  python -c "from app.guests.garena import GarenaClient; from app.guests import oauth, cipher, register; assert cipher.configured(), 'faltan GARENA_MAIN_KEY/IV (corre make_bundle.sh en el VPS con .env)'; print('imports OK, cipher OK')"

echo "Listo. Prueba: bash $HERE/run.sh --help"
