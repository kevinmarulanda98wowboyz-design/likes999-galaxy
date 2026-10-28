#!/data/data/com.termux/files/usr/bin/bash
# LIKES 999 GALAXY - Instalacion en Termux (Android).
#
# Instala Python y la UNICA dependencia del portal: SQLAlchemy (rueda Python
# pura). No instala FastAPI, pydantic, uvloop ni httptools: el portal minimo no
# los necesita y no tienen rueda compatible con Android (Bionic).
#
# Uso:  bash install.sh
set -u

echo "=============================================="
echo " LIKES 999 GALAXY - instalacion del portal"
echo "=============================================="

if ! command -v pkg >/dev/null 2>&1; then
  echo "ERROR: esto debe ejecutarse dentro de Termux." >&2
  exit 1
fi

echo "[1/2] Actualizando paquetes de Termux e instalando Python..."
pkg update -y || { echo "ERROR: 'pkg update' fallo." >&2; exit 1; }
pkg install -y python || { echo "ERROR: no se pudo instalar python." >&2; exit 1; }

echo "[2/2] Instalando SQLAlchemy (solo rueda pura, sin compilar)..."
# --only-binary :all: obliga a usar la rueda py3-none-any. Si pip intentara
# compilar algo, fallara rapido en vez de lanzar una compilacion larga.
pip install --only-binary :all: "sqlalchemy==2.1.6" \
  || { echo "ERROR: no se pudo instalar SQLAlchemy." >&2; exit 1; }

echo
echo "Comprobando que el portal importa sin dependencias nativas..."
cd "$(dirname "$0")" || exit 1
if python -c "import sys; sys.path.insert(0,'.'); import app.public_portal" 2>/dev/null; then
  echo "OK: los modulos del portal importan correctamente."
else
  echo "ERROR: el portal no importa. Revisa la instalacion." >&2
  exit 1
fi

echo
echo "Instalacion completada."
echo "Siguiente paso:  bash start.sh"
