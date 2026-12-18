#!/usr/bin/env bash
# Captura MajorLogin en una instancia Genymotion Cloud arm64.
#
# Uso:
#   GENYMOTION_API_TOKEN=... ./tools/garena/cloud_capture.sh
#
# Variables opcionales:
#   RECIPE_UUID       receta Android 11 arm64 (default abajo)
#   RECIPE_FALLBACK   receta Android 9 arm64
#   MAX_MIN           techo de la instancia en minutos (default 30)
#   WITH_ASSET_PACK   1 instala asset_pack.apk; 0 lo omite (default 1)
#   CAPTURE_MODE      auto|frida|mitm (default auto)
#   MITM_PORT         puerto del proxy local (default 8080)
#   MITM_WAIT         segundos de espera del proxy (default 180)
#   FRIDA_WAIT        segundos que vive frida (default 300)
#   CAPTURE_INGEST    1 ingesta el token al vault al terminar (default 0)
#   ADB_PORT          puerto local de ADB (default 5555)
#   APK_DIR           directorio con base.apk/split_arm64.apk/asset_pack.apk
#                     (default .); si faltan, se descargan del release apks
set -Eeuo pipefail

: "${GENYMOTION_API_TOKEN:?falta GENYMOTION_API_TOKEN}"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$ROOT"
OUT="$ROOT/cap"
mkdir -p "$OUT"
APK_DIR="${APK_DIR:-.}"
case "$APK_DIR" in
  /*) ;;
  *) APK_DIR="$ROOT/$APK_DIR" ;;
esac

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
NAME="ffcap-$STAMP-$$"
RECIPE="${RECIPE_UUID:-163789f3-b425-42fe-a524-040616a07566}"
RECIPE_FB="${RECIPE_FALLBACK:-aaeecf3e-f4e1-4439-9876-be2117e0ad09}"
MAX_MIN="${MAX_MIN:-30}"
WITH_ASSET_PACK="${WITH_ASSET_PACK:-1}"
PORT="${ADB_PORT:-5555}"
CAPTURE_MODE="${CAPTURE_MODE:-auto}"
MITM_PORT="${MITM_PORT:-8080}"
MITM_WAIT="${MITM_WAIT:-180}"
FRIDA_WAIT="${FRIDA_WAIT:-300}"
SER="localhost:$PORT"
UUID=""
WATCH=""
LOGF="$OUT/cap-$STAMP.log"

die() { echo "GATE-FAIL: $*" >&2; exit 1; }

case "$MAX_MIN" in ''|*[!0-9]*) die "MAX_MIN no numérico: $MAX_MIN" ;; esac
[ "$MAX_MIN" -gt 0 ] || die "MAX_MIN debe ser > 0"
case "$WITH_ASSET_PACK" in 0|1) ;; *) die "WITH_ASSET_PACK debe ser 0 o 1" ;; esac
case "$CAPTURE_MODE" in auto|frida|mitm) ;; *) die "CAPTURE_MODE debe ser auto|frida|mitm" ;; esac
for value in "$MITM_PORT" "$MITM_WAIT" "$FRIDA_WAIT"; do
  case "$value" in ''|*[!0-9]*) die "valor no numérico: $value" ;; esac
done

cleanup() {
  set +e
  [ -n "$WATCH" ] && kill "$WATCH" >/dev/null 2>&1
  pkill -f "frida .*127.0.0.1:$PORT" 2>/dev/null
  adb -s "$SER" shell settings put global http_proxy :0 >/dev/null 2>&1
  adb -s "$SER" reverse --remove-all 2>/dev/null
  adb -s "$SER" forward --remove-all 2>/dev/null
  [ -n "$UUID" ] && gmsaas instances adbdisconnect "$UUID" >/dev/null 2>&1
  [ -n "$UUID" ] && gmsaas instances stop "$UUID" >/dev/null 2>&1
  if [ -n "$UUID" ] && gmsaas instances list 2>/dev/null | grep -q "$UUID"; then
    echo "AVISO: $UUID sigue en la lista" >&2
  fi
}
trap cleanup EXIT INT TERM

fetch_apks() {
  local repo="${APKS_REPO:-${GITHUB_REPOSITORY:-}}"
  command -v gh >/dev/null || die "falta gh para descargar los APKs"
  [ -n "$repo" ] || die "faltan APKs en $APK_DIR y no hay APKS_REPO/GITHUB_REPOSITORY"
  echo "== descargando APKs desde $repo"
  gh release download apks --repo "$repo" --pattern base.apk --pattern 'split_*.apk' --dir "$APK_DIR" --clobber
  if [ "$WITH_ASSET_PACK" = "1" ]; then
    gh release download apks --repo "$repo" --pattern asset_pack.apk --dir "$APK_DIR" --clobber
  fi
}

preflight() {
  if ! command -v gmsaas >/dev/null; then
    echo "instalando gmsaas"
    pip3 install -q gmsaas==1.16.1 --break-system-packages
  fi
  command -v adb >/dev/null || die "falta adb"
  command -v frida >/dev/null || die "falta frida-tools"
  command -v xz >/dev/null || die "falta xz"
  command -v mitmdump >/dev/null || die "falta mitmproxy"
  command -v openssl >/dev/null || die "falta openssl"
  command -v readelf >/dev/null || die "falta binutils/readelf"
  [ -f "$APK_DIR/base.apk" ] || fetch_apks
  for f in base.apk split_arm64.apk; do
    [ -f "$APK_DIR/$f" ] || die "falta $APK_DIR/$f"
  done
  gmsaas doctor >/dev/null || die "gmsaas doctor"
}

start_recipe() {
  local recipe="$1" json
  echo "== start $NAME ($recipe, max ${MAX_MIN}m)"
  if ! json="$(gmsaas --format json instances start "$recipe" "$NAME" --max-run-duration "$MAX_MIN")"; then
    return 1
  fi
  UUID="$(printf '%s' "$json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["instance"]["uuid"])' 2>/dev/null || true)"
  if [ -z "$UUID" ]; then
    UUID="$(gmsaas --format json instances list 2>/dev/null | N="$NAME" python3 -c '
import json, os, sys
data = json.load(sys.stdin)
rows = data.get("instances", []) if isinstance(data, dict) else data
print(next((row["uuid"] for row in rows if row.get("name") == os.environ["N"]), ""))
' 2>/dev/null || true)"
  fi
  [ -n "$UUID" ] || return 1
  echo "== uuid $UUID"
  gmsaas instances adbconnect "$UUID" --adb-serial-port "$PORT" >/dev/null || return 1
  adb -s "$SER" wait-for-device || return 1
  local i booted=""
  for i in $(seq 60); do
    if [ "$(adb -s "$SER" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = "1" ]; then
      booted=1
      break
    fi
    sleep 5
  done
  if [ -z "$booted" ]; then
    echo "boot timeout" >&2
    gmsaas instances stop "$UUID" >/dev/null 2>&1 || true
    UUID=""
    return 1
  fi
}

start_instance() {
  ( sleep $((MAX_MIN * 60)) && echo "== watchdog" && kill -TERM $$ ) &
  WATCH=$!
  if ! start_recipe "$RECIPE"; then
    echo "== receta principal falló, probando fallback"
    [ -n "$UUID" ] && gmsaas instances stop "$UUID" >/dev/null 2>&1 || true
    UUID=""
    kill "$WATCH" >/dev/null 2>&1 || true
    ( sleep $((MAX_MIN * 60)) && echo "== watchdog" && kill -TERM $$ ) &
    WATCH=$!
    start_recipe "$RECIPE_FB" || die "no se pudo arrancar ninguna receta"
  fi
}

gate() {
  local abi free
  abi="$(adb -s "$SER" shell getprop ro.product.cpu.abilist | tr -d '\r')"
  echo "abilist: $abi"
  case "$abi" in *arm64-v8a*) ;; *) die "sin arm64-v8a" ;; esac
  adb -s "$SER" root >/dev/null 2>&1
  sleep 3
  adb -s "$SER" shell su -c id 2>/dev/null | grep -q 'uid=0' \
    || adb -s "$SER" shell id | grep -q 'uid=0' \
    || die "sin uid=0"
  adb -s "$SER" shell setprop persist.sys.root_access 3
  free="$(adb -s "$SER" shell df -k /data | tail -1 | awk '{print $4}')"
  echo "libre /data: ${free:-0}K"
  [ "${free:-0}" -gt 2000000 ] || die "poco espacio"
  adb -s "$SER" shell settings put global verifier_verify_adb_installs 0
  adb -s "$SER" shell settings put global package_verifier_enable 0
  echo "GATE-OK $(adb -s "$SER" shell getprop ro.build.version.release | tr -d '\r')"
}

session_install() {
  local apks=(base.apk split_arm64.apk)
  if [ "$WITH_ASSET_PACK" = "1" ] && [ -f "$APK_DIR/asset_pack.apk" ]; then
    apks+=(asset_pack.apk)
  fi
  local total=0 sz s apk
  for apk in "${apks[@]}"; do
    total=$((total + $(stat -c%s "$APK_DIR/$apk")))
  done
  s="$(adb -s "$SER" shell pm install-create -r -g -S "$total" | grep -o '[0-9]\+' | tail -1)"
  [ -n "$s" ] || return 1
  for apk in "${apks[@]}"; do
    sz=$(stat -c%s "$APK_DIR/$apk")
    adb -s "$SER" push "$APK_DIR/$apk" "/data/local/tmp/$apk" >/dev/null || { adb -s "$SER" shell pm install-abandon "$s" >/dev/null 2>&1; return 1; }
    adb -s "$SER" shell pm install-write -S "$sz" "$s" "$apk" "/data/local/tmp/$apk" || { adb -s "$SER" shell pm install-abandon "$s" >/dev/null 2>&1; return 1; }
  done
  adb -s "$SER" shell pm install-commit "$s"
}

install_apk() {
  if [ "$WITH_ASSET_PACK" = "1" ] && [ -f "$APK_DIR/asset_pack.apk" ]; then
    adb -s "$SER" install-multiple -r -g "$APK_DIR/base.apk" "$APK_DIR/split_arm64.apk" "$APK_DIR/asset_pack.apk" && return 0
    echo "== install-multiple falló, sesión manual"
    session_install && return 0
    echo "== sesión manual falló, sin asset pack"
  fi
  adb -s "$SER" install-multiple -r -g "$APK_DIR/base.apk" "$APK_DIR/split_arm64.apk"
}

run_frida() {
  local ver
  ver="$(frida --version)"
  if [ ! -x "/tmp/frida-server-$ver" ]; then
    curl -fsSL -o /tmp/fs.xz \
      "https://github.com/frida/frida/releases/download/$ver/frida-server-$ver-android-arm64.xz"
    xz -dc /tmp/fs.xz > "/tmp/frida-server-$ver"
    chmod +x "/tmp/frida-server-$ver"
  fi
  adb -s "$SER" push "/tmp/frida-server-$ver" /data/local/tmp/sysd >/dev/null
  adb -s "$SER" shell chmod 755 /data/local/tmp/sysd
  adb -s "$SER" shell "nohup su -c '/data/local/tmp/sysd -l 127.0.0.1:44444' >/dev/null 2>&1 &"
  sleep 4
  adb -s "$SER" forward tcp:44444 tcp:44444
  adb -s "$SER" shell am force-stop com.dts.freefireth
  timeout "$FRIDA_WAIT" frida -H 127.0.0.1:44444 -f com.dts.freefireth -l "$HERE/ssl_capture.js" 2>&1 | tee "$LOGF"
}

verdict() {
  local a=0 r=0 t=0
  grep -q '=== ARMADO ===' "$LOGF" 2>/dev/null && a=1
  grep -Eq '(^|[^A-Z])REQ([^A-Z]|$)' "$LOGF" 2>/dev/null && r=1
  grep -q '^TOKEN' "$LOGF" 2>/dev/null && t=1
  printf '{"stamp":"%s","armado":%s,"req":%s,"token":%s,"log":"%s"}\n' \
    "$STAMP" "$a" "$r" "$t" "$LOGF" | tee "$OUT/verdict-$STAMP.json"
  if [ "$t" -eq 1 ]; then
    echo "RESULTADO: TOKEN-HECHO"
    return 0
  fi
  if [ "$a" -eq 1 ] && [ "$r" -eq 1 ]; then
    echo "RESULTADO: CAPTURA-HECHA"
    return 0
  fi
  if [ "$a" -eq 1 ]; then
    echo "RESULTADO: TRANSPORTE-ENMASCARADO"
    return 10
  fi
  echo "RESULTADO: SIN-ARMAR"
  return 20
}

probe_symbols() {
  NSYM=0
  if [ -f "$APK_DIR/split_arm64.apk" ]; then
    bash "$HERE/probe_symbols.sh" "$APK_DIR/split_arm64.apk" "$OUT/ssl_hooks.json" || true
    NSYM="$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))))' "$OUT/ssl_hooks.json" 2>/dev/null || echo 0)"
  fi
  echo "== símbolos SSL encontrados: $NSYM"
}

capture() {
  local mode="$CAPTURE_MODE"
  if [ "$mode" = "auto" ]; then
    if [ "$NSYM" -gt 0 ]; then mode=frida; else mode=mitm; fi
  fi
  echo "== modo: $mode"
  if [ "$mode" = "frida" ]; then
    if [ -f "$OUT/ssl_hooks.json" ]; then
      adb -s "$SER" push "$OUT/ssl_hooks.json" /data/local/tmp/ssl_hooks.json >/dev/null 2>&1 || true
    fi
    set +e
    run_frida
    set -e
    if grep -q '=== SIN-HOOKS' "$LOGF" 2>/dev/null && ! grep -q '^TOKEN' "$LOGF" 2>/dev/null; then
      echo "== sin símbolos en ejecución, degradando a mitm"
      set +e
      SER="$SER" LOGF="$LOGF" MITM_PORT="$MITM_PORT" MITM_WAIT="$MITM_WAIT" bash "$HERE/mitm_capture.sh"
      set -e
    fi
  else
    set +e
    SER="$SER" LOGF="$LOGF" MITM_PORT="$MITM_PORT" MITM_WAIT="$MITM_WAIT" bash "$HERE/mitm_capture.sh"
    set -e
  fi
}

extract_capture() {
  [ -f "$LOGF" ] || return 0
  set +e
  python3 "$HERE/extract.py" "$LOGF" "$OUT/endpoint.json"
  set -e
  if [ "${CAPTURE_INGEST:-0}" = "1" ] && grep -q '^TOKEN' "$LOGF" 2>/dev/null; then
    set +e
    python3 "$HERE/pool_ingest.py" --endpoint "$OUT/endpoint.json"
    set -e
  fi
}

preflight
start_instance
gate
install_apk
adb -s "$SER" shell monkey -p com.dts.freefireth -c android.intent.category.LAUNCHER 1 >/dev/null \
  || die "no arranca (instalación incompleta)"
sleep 25
probe_symbols
capture
extract_capture
set +e
verdict
VRC=$?
set -e
exit "$VRC"
