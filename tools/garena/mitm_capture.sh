#!/usr/bin/env bash
# Requiere: SER, LOGF. Opcional: MITM_PORT (8080), MITM_WAIT (180).
set -Eeuo pipefail
: "${SER:?falta SER}" "${LOGF:?falta LOGF}"
PORT="${MITM_PORT:-8080}"
WAIT="${MITM_WAIT:-180}"
CERT="${MITM_CERT:-$HOME/.mitmproxy/mitmproxy-ca-cert.pem}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "$PORT" in ''|*[!0-9]*) echo "MITM_PORT no numérico" >&2; exit 2 ;; esac
case "$WAIT" in ''|*[!0-9]*) echo "MITM_WAIT no numérico" >&2; exit 2 ;; esac
for bin in adb mitmdump openssl; do
  command -v "$bin" >/dev/null || { echo "falta $bin" >&2; exit 2; }
done

mkdir -p "$HOME/.mitmproxy"
if [ ! -f "$CERT" ]; then
  mitmdump -p 18080 --set block_global=false >/dev/null 2>&1 &
  sleep 4
  kill %1 2>/dev/null || true
  sleep 1
fi
[ -f "$CERT" ] || { echo "sin certificado CA" >&2; exit 1; }

HASH="$(openssl x509 -inform PEM -subject_hash_old -in "$CERT" | head -1)"
adb -s "$SER" root >/dev/null 2>&1 || true
sleep 2
adb -s "$SER" push "$CERT" /data/local/tmp/ca.pem >/dev/null
adb -s "$SER" shell "su -c 'mount -o rw,remount / 2>/dev/null || mount -o rw,remount /system; cp /data/local/tmp/ca.pem /system/etc/security/cacerts/$HASH.0; chmod 644 /system/etc/security/cacerts/$HASH.0'" >/dev/null 2>&1 || true
adb -s "$SER" shell "ls /system/etc/security/cacerts/$HASH.0" >/dev/null 2>&1 \
  || { echo "no se pudo instalar la CA" >&2; exit 1; }
echo "== CA instalada $HASH.0"

adb -s "$SER" reverse "tcp:$PORT" "tcp:$PORT"
mitmdump --quiet -p "$PORT" -s "$HERE/mitm_log.py" 2>&1 | tee -a "$LOGF" &
MITM=$!
cleanup_mitm() {
  set +e
  adb -s "$SER" shell settings put global http_proxy :0 >/dev/null 2>&1
  adb -s "$SER" reverse --remove-all 2>/dev/null
  kill "$MITM" 2>/dev/null || true
}
trap cleanup_mitm EXIT INT TERM
sleep 3

adb -s "$SER" shell settings put global http_proxy "127.0.0.1:$PORT"
if [ "${CHECK_CA:-0}" = "1" ]; then
  adb -s "$SER" shell am start -a android.intent.action.VIEW -d https://mitm.it >/dev/null 2>&1 || true
  echo "== abre mitm.it y confirma que no hay aviso de certificado"
  sleep "${CHECK_CA_WAIT:-10}"
fi
adb -s "$SER" shell am force-stop com.dts.freefireth
adb -s "$SER" shell monkey -p com.dts.freefireth -c android.intent.category.LAUNCHER 1 >/dev/null
echo "== proxy activo, esperando ARMADO/TOKEN"

for _ in $(seq "$WAIT"); do
  grep -q '^TOKEN' "$LOGF" 2>/dev/null && { echo "== TOKEN capturado"; break; }
  sleep 1
done
