#!/usr/bin/env bash
# Despliega el commit actual de la rama de producción en el VPS de GRIID.
#
# Persistencia de media: el compose real del VPS vive en .vps/ (no versionado) y
# debe declarar LIKES999_UPLOADS_DIR=/data/uploads dentro del volumen /data.
# El directorio debe pertenecer a UID/GID 10001. La migración y el backup
# separado están en docs/BACKUP-POLICY.md; este script no los ejecuta.
# Este script no modifica esa variable; es responsabilidad del compose real.
#
# Requiere GRIID_SSH_KEY (clave privada en base64, como la entrega el entorno)
# y un arbol limpio. La clave se reconstruye en un directorio temporal y se
# destruye al salir; nunca queda en ~/.ssh.
set -euo pipefail

VPS_HOST="${VPS_HOST:-64.225.121.178}"
VPS_USER="${VPS_USER:-root}"
APP_DIR="${APP_DIR:-/srv/likes999-galaxy}"
COMPOSE_FILE="${COMPOSE_FILE:-.vps/docker-compose.yml}"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8001/health}"
# Rama viva en /srv/likes999-galaxy; una release nueva debe actualizar este
# valor o pasar DEPLOY_BRANCH explícitamente.
DEPLOY_BRANCH="${DEPLOY_BRANCH:-integration/griid2-fase3.5}"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ -n "${GRIID_SSH_KEY:-}" ]] || die "falta GRIID_SSH_KEY"
[[ "$(git branch --show-current)" == "$DEPLOY_BRANCH" ]] || die "despliega solo desde $DEPLOY_BRANCH (rama actual: $(git branch --show-current))"
[[ -z "$(git status --porcelain)" ]] || die "hay cambios sin commit; commitea y pushea primero"

SHA="$(git rev-parse --short HEAD)"
TMP="$(mktemp -d)"
KEY="$TMP/griid_vps"
KNOWN="$TMP/known_hosts"
BUNDLE="$TMP/likes999-$SHA.bundle"

cleanup() {
  shred -u "$KEY" 2>/dev/null || rm -f "$KEY"
  rm -rf "$TMP"
}
trap cleanup EXIT

if [[ "$GRIID_SSH_KEY" == -----BEGIN* ]]; then
  printf '%s\n' "$GRIID_SSH_KEY" > "$KEY"
else
  printf '%s' "$GRIID_SSH_KEY" | tr -d '[:space:]' | base64 -d > "$TMP/body"
  {
    printf '%s\n' '-----BEGIN OPENSSH PRIVATE KEY-----'
    base64 -w 70 "$TMP/body"
    printf '%s\n' '-----END OPENSSH PRIVATE KEY-----'
  } > "$KEY"
fi
chmod 600 "$KEY"
ssh-keygen -y -f "$KEY" >/dev/null
ssh-keyscan -H "$VPS_HOST" > "$KNOWN" 2>/dev/null
chmod 600 "$KNOWN"

SSH=(ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=20 -o UserKnownHostsFile="$KNOWN" "$VPS_USER@$VPS_HOST")
SCP=(scp -i "$KEY" -o BatchMode=yes -o UserKnownHostsFile="$KNOWN")

git bundle create "$BUNDLE" HEAD >/dev/null
"${SCP[@]}" "$BUNDLE" "$VPS_USER@$VPS_HOST:/tmp/likes999-$SHA.bundle"

"${SSH[@]}" "bash -s -- '$SHA' '$APP_DIR' '$COMPOSE_FILE' '$HEALTH_URL'" <<'REMOTE'
set -euo pipefail
SHA="$1"
APP_DIR="$2"
COMPOSE_FILE="$3"
HEALTH_URL="$4"
BUNDLE="/tmp/likes999-$SHA.bundle"

cd "$APP_DIR"
git fetch "$BUNDLE" "HEAD:refs/heads/deploy-$SHA"
git reset --hard "deploy-$SHA"
git branch -D "deploy-$SHA" >/dev/null 2>&1 || true
sed -i "s/^LIKES999_GIT_COMMIT=.*/LIKES999_GIT_COMMIT=$SHA/" .vps/.env

docker compose -f "$COMPOSE_FILE" up -d --build backend

for _ in $(seq 1 90); do
  body="$(curl -fsS --max-time 3 "$HEALTH_URL" 2>/dev/null || true)"
  if printf '%s' "$body" | grep -q "\"revision\":\"$SHA\""; then
    printf '%s\n' "$body"
    rm -f "$BUNDLE"
    exit 0
  fi
  sleep 2
done

printf 'ERROR: el servicio no reporta la revision %s\n' "$SHA" >&2
docker compose -f "$COMPOSE_FILE" logs --tail=80 backend >&2 || true
rm -f "$BUNDLE"
exit 1
REMOTE
