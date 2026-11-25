#!/usr/bin/env bash
# Copia verificada antes de una migración o cambio de esquema.
#
# Uso:
#   BK=/srv/backups/likes999-pre-$(date -u +%Y%m%dT%H%M%SZ) \
#     ./scripts/backup-preflight.sh
#
# BK es un DIRECTORIO nuevo. El script no lo reutiliza: si existe, aborta
# para no mezclar una copia nueva con restos de una ejecución anterior.
# No toca la base activa: backup_db.py abre una instantánea en caliente y luego
# verifica integridad, tablas esperadas y checksum.
set -euo pipefail

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ -n "${BK:-}" ]] || die 'define BK con el directorio de la copia'
[[ "$BK" = /* ]] || die 'BK debe ser una ruta absoluta'
[[ ! -e "$BK" ]] || die "BK ya existe: $BK"

umask 077
mkdir -p -- "$BK"

BK_ABS="$(realpath -- "$BK")"
chmod 700 -- "$BK_ABS"

args=(--out "$BK_ABS")
if [[ -n "${DB:-}" ]]; then
  args+=(--db "$DB")
elif [[ -n "${LIKES999_DATABASE_URL:-}" ]]; then
  : # backup_db.py resuelve el DSN del entorno
else
  die 'define DB o LIKES999_DATABASE_URL'
fi

python3 backend/scripts/backup_db.py "${args[@]}"

backup="$(find "$BK_ABS" -maxdepth 1 -type f -name 'likes999-*.db' -print -quit)"
[[ -n "$backup" ]] || die "no se encontró la copia dentro de $BK_ABS"

python3 backend/scripts/backup_db.py --verify "$backup"
sha256sum -- "$backup" > "$BK_ABS/SHA256SUMS"
chmod 600 -- "$BK_ABS/SHA256SUMS"

printf 'Copia verificada: %s\n' "$backup"
printf 'Checksum: %s\n' "$BK_ABS/SHA256SUMS"
