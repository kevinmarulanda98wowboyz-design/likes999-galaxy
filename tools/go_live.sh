#!/usr/bin/env bash
# T-20 — puesta en marcha del pool de medicion, con guardas en orden.
#
#   bash tools/go_live.sh --uid 123456789 [--region BR] [--amount 3] [--yes]
#   bash tools/go_live.sh --uid 123456789 --canary-uid-file config/canary.env
#
# El UID del canario tambien puede venir de LIKES999_CANARY_UID o de un fichero
# ignorado por git (``--canary-uid-file`` / ``LIKES999_CANARY_UID_FILE``) con
# una linea ``LIKES999_CANARY_UID=<uid>``. No escribas tu UID en un fichero
# versionado.
#
# Pasos (aborta en el primero que falle, con el motivo, sin avanzar):
#   1. la captura esta completa (tools/capture_check.py)
#   2. GUEST_TOKEN_KEY presente
#   3. el pool tiene al menos 3 guests reclamables
#   4. canario verde (scripts/canary_job --wait 30)
#   5. pedido en seco de 3: puerta abierta y plantillas renderizables
#   6. pedido real de 3  <-- solo con --yes
#   7. informe con entregados/solicitados y delta del contador
#
# Reglas:
#   * Sin --yes no se ejecuta el paso 6: el script valida y se detiene.
#   * Nunca reintenta solo: un rojo es un rojo. El cliente va con retries=0.
#   * No imprime tokens ni valores de cabecera.
#   * El canario consume un guest para su UID: usa un UID dedicado.
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-python3}"
CONFIG="${LIKES999_GARENA_CONFIG:-$ROOT/config/garena.yaml}"
UID_ARG=""
REGION="BR"
AMOUNT=3
YES=0
REPORT=""
CANARY_UID="${LIKES999_CANARY_UID:-}"
CANARY_UID_FILE="${LIKES999_CANARY_UID_FILE:-}"
CANARY_WAIT=30
DB="${LIKES999_GUESTS_DB:-}"

while [ $# -gt 0 ]; do
  case "$1" in
    --uid) UID_ARG="${2:-}"; shift 2 ;;
    --region) REGION="${2:-}"; shift 2 ;;
    --amount) AMOUNT="${2:-}"; shift 2 ;;
    --yes) YES=1; shift ;;
    --report) REPORT="${2:-}"; shift 2 ;;
    --config) CONFIG="${2:-}"; shift 2 ;;
    --db) DB="${2:-}"; shift 2 ;;
    --canary-uid) CANARY_UID="${2:-}"; shift 2 ;;
    --canary-uid-file) CANARY_UID_FILE="${2:-}"; shift 2 ;;
    --canary-wait) CANARY_WAIT="${2:-}"; shift 2 ;;
    -h|--help) sed -n '2,22p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "opcion desconocida: $1" >&2; exit 2 ;;
  esac
done

# Rutas absolutas: los pasos cambian de directorio (``cd backend``) y una ruta
# relativa se resolveria contra otro sitio.
abspath() {
  case "$1" in
    /*) printf '%s' "$1" ;;
    *) printf '%s/%s' "$PWD" "$1" ;;
  esac
}
CONFIG="$(abspath "$CONFIG")"
[ -n "$DB" ] && DB="$(abspath "$DB")"
[ -n "$REPORT" ] && REPORT="$(abspath "$REPORT")"

export PYTHONPATH="$ROOT/backend${PYTHONPATH:+:$PYTHONPATH}"
export LIKES999_GARENA_CONFIG="$CONFIG"
[ -n "$DB" ] && export LIKES999_GUESTS_DB="$DB"

STEP=""
stop() {
  echo "" >&2
  echo "DETENIDO en $STEP: $1" >&2
  exit "${2:-1}"
}
step() {
  STEP="$1"
  echo ""
  echo "== $1"
}

if [ -z "$UID_ARG" ]; then
  echo "falta --uid: el pedido necesita un UID destino" >&2
  exit 2
fi

# T-31: el UID del canario puede vivir en un fichero ignorado por git. Se lee
# sin `source`: solo la linea LIKES999_CANARY_UID=..., sin ejecutar nada.
if [ -z "$CANARY_UID" ] && [ -n "$CANARY_UID_FILE" ]; then
  CANARY_UID_FILE="$(abspath "$CANARY_UID_FILE")"
  if [ ! -r "$CANARY_UID_FILE" ]; then
    echo "no se puede leer --canary-uid-file: $CANARY_UID_FILE" >&2
    exit 2
  fi
  CANARY_UID="$(sed -n 's/^[[:space:]]*LIKES999_CANARY_UID[[:space:]]*=[[:space:]]*//p' \
    "$CANARY_UID_FILE" | tail -n 1 | tr -d '"' | tr -d "'" | tr -d '[:space:]')"
fi
if [ -n "$CANARY_UID" ]; then
  case "$CANARY_UID" in
    *[!0-9]*) echo "canary uid invalido: debe ser numerico" >&2; exit 2 ;;
  esac
  if [ "${#CANARY_UID}" -lt 6 ] || [ "${#CANARY_UID}" -gt 12 ]; then
    echo "canary uid invalido: longitud ${#CANARY_UID} (se esperan 6-12 digitos)" >&2
    exit 2
  fi
fi

# ---------------------------------------------------------------- 1. captura
step "1/7 captura completa"
"$PY" "$ROOT/tools/capture_check.py" --config "$CONFIG" || stop "la captura no esta completa" 1

# ------------------------------------------------------------------- 2. clave
step "2/7 GUEST_TOKEN_KEY"
if [ -z "${GUEST_TOKEN_KEY:-}" ]; then
  stop "falta GUEST_TOKEN_KEY (32 bytes, cifra los tokens del pool)" 1
fi
echo "clave presente (${#GUEST_TOKEN_KEY} caracteres)"

# -------------------------------------------------------------------- 3. pool
step "3/7 guests reclamables"
RECLAMABLES="$("$PY" - "$DB" <<'PY'
import sys
from app.guests.pool import pool_health

health = pool_health(path=sys.argv[1] or None)
print(int(health.reclamables))
PY
)" || stop "no se pudo leer el pool" 1
echo "reclamables: $RECLAMABLES"
if [ "$RECLAMABLES" -lt 3 ]; then
  stop "hacen falta 3 guests reclamables y hay $RECLAMABLES" 1
fi

# ------------------------------------------------------------------ 4. canario
step "4/7 canario verde (--wait $CANARY_WAIT)"
if [ -z "$CANARY_UID" ]; then
  stop "falta --canary-uid (o LIKES999_CANARY_UID): el canario consume un guest" 1
fi
# T-31: aviso, no aborto. El par guest->canario es permanente; sin cuentas
# frescas el canario puede fallar por falta de cuenta, no por una entrega rota.
CANARY_FRESCO="$("$PY" - "$CANARY_UID" "$DB" <<'CANARYCHECK'
import sys
from app.guests.pool import canary_pair_ok

print("si" if canary_pair_ok(sys.argv[1], path=sys.argv[2] or None) else "no")
CANARYCHECK
)" || CANARY_FRESCO="desconocido"
if [ "$CANARY_FRESCO" != "si" ]; then
  echo "" >&2
  echo "AVISO: el canario $CANARY_UID no tiene guests frescos para su UID." >&2
  echo "Cada ejecucion quema una cuenta para ese UID y ya no queda ninguna libre." >&2
  echo "Se continua (no se aborta), pero un rojo puede deberse a falta de cuenta." >&2
  echo "Crea un invitado nuevo en el dispositivo o purga los quemados (T-32)." >&2
  echo "" >&2
fi
# T-35: con menos de 5 frescos el canario esta a punto de quedarse sin cuentas.
CANARY_FRESCOS="$("$PY" - "$CANARY_UID" "$DB" <<'CANARYCOST'
import sys
from app.guests.pool import canary_cost

print(int(canary_cost(sys.argv[1], path=sys.argv[2] or None)["frescos"]))
CANARYCOST
)" || CANARY_FRESCOS=""
case "$CANARY_FRESCOS" in
  ''|*[!0-9]*) CANARY_FRESCOS="" ;;
esac
if [ -n "$CANARY_FRESCOS" ] && [ "$CANARY_FRESCOS" -lt 5 ]; then
  echo "" >&2
  echo "AVISO: quedan $CANARY_FRESCOS guests frescos para el canario $CANARY_UID (<5)." >&2
  echo "Cada canario gasta uno; por debajo de 5 el siguiente puede no tener cuenta." >&2
  echo "Alta invitados nuevos (T-38) antes de la proxima prueba." >&2
  echo "" >&2
fi
( cd "$ROOT/backend" && "$PY" -m scripts.canary_job --uid "$CANARY_UID" --region "$REGION" --wait "$CANARY_WAIT" ) \
  || stop "canario rojo: sin evidencia de entrega no se sigue" 3

# ------------------------------------------------------------- 5. pedido seco
step "5/7 pedido en seco de $AMOUNT"
"$PY" - "$AMOUNT" "$REGION" <<'PY' || stop "la puerta o las plantillas no estan listas" 1
import json
import re
import sys

from app import boost
from app.guests import garena

UNFILLED = re.compile(r"\{[a-z_]+\}")

amount = int(sys.argv[1])
region = sys.argv[2]

# T-64: aqui se pregunta por la puerta de PRUEBA, no por la de cobro. Este
# script no cobra creditos a nadie: verifica que el pool entrega. La puerta de
# cobro sigue cerrada mientras los endpoints no esten verificados, y eso es lo
# que impide que esta corrida se reporte como confirmada.
ready, why = boost.pool_ready(for_payment=False)
cobro_ok, cobro_why = boost.pool_ready()
print(f"puerta de prueba: {'abierta' if ready else 'cerrada'} {why}".rstrip())
print(f"puerta de cobro: {'abierta' if cobro_ok else 'cerrada'} {cobro_why}".rstrip())
if not ready:
    raise SystemExit(1)

# Render de las plantillas con valores de muestra: ningun socket, ningun token.
sample = {
    "access_token": "SAMPLE",
    "refresh_token": "SAMPLE",
    "uid": "1" * 9,
    "region": region,
    "target_uid": "1" * 9,
    "password": "SAMPLE",
}
problems = []
for name in ("refresh", "like", "profile"):
    endpoint = garena.endpoint(name)
    if endpoint is None or not endpoint.captured:
        problems.append(f"{name}: sin capturar")
        continue
    try:
        url = garena.render_template(f"{endpoint.host}{endpoint.path}", sample)
        body = garena.render_template(endpoint.body, sample)
        headers = garena.render_template(endpoint.headers, sample)
    except Exception as exc:  # plantilla rota: se dice y se corta
        problems.append(f"{name}: {exc}")
        continue
    if not url.startswith(("https://", "http://127.0.0.1")):
        problems.append(f"{name}: host no valido")
    rendered = json.dumps([url, body, headers])
    if UNFILLED.search(rendered):
        problems.append(f"{name}: marcador sin sustituir")
    procedencia = endpoint.procedencia or "desconocida"
    print(
        f"{name}: {endpoint.method} {url.split('?')[0]} ({len(headers)} cabeceras) "
        f"procedencia={procedencia} verificado={'si' if endpoint.verified else 'no'}"
    )
print(json.dumps({"amount": amount, "region": region, "problemas": problems}))
raise SystemExit(1 if problems else 0)
PY

# ------------------------------------------------------------ 6. pedido real
if [ "$YES" -ne 1 ]; then
  echo ""
  echo "paso 6 omitido: no se envio nada. Repite con --yes para el pedido real."
  exit 0
fi

step "6/7 pedido real de $AMOUNT"
ORDER_ID="go-live-$(date -u +%Y%m%dT%H%M%SZ)"
REPORT="${REPORT:-$ROOT/reports/go-live-$ORDER_ID.json}"
mkdir -p "$(dirname "$REPORT")"
"$PY" - "$UID_ARG" "$REGION" "$AMOUNT" "$ORDER_ID" "$REPORT" <<'PY' || stop "el pedido real no se confirmo" 1
import json
import sys

from app.guests import live_report
from app.guests.adapter import GuestPoolAdapter
from app.guests.counter import IndependentCounter

uid, region, amount, order_id, report_path = sys.argv[1:6]
amount = int(amount)

# T-64: la procedencia se toma ANTES del despacho. La corrida que establece la
# verificacion no puede ademas cobrar: un pedido sobre endpoints sin verificar
# es una prueba tecnica, aunque el contador suba.
inicial = live_report.snapshot()

counter = IndependentCounter()
before = counter.read(uid, region)
# La lectura del contador ES una llamada real al endpoint profile: si devolvio
# un entero, el servicio contesto. Se anota aqui, no en el despacho.
live_report.mark_verified("profile", result_status="aceptado")
adapter = GuestPoolAdapter(retries=0)
result = adapter.dispatch(order_id=order_id, uid=uid, region=region, amount=amount)
after = IndependentCounter().read(uid, region)

# Solo un 2xx real anota verificado_en; un rechazo, un error o un timeout no
# tocan el YAML.
for name in ("refresh", "like"):
    live_report.mark_verified(name, result_status=result.status)

report = live_report.build_report(
    order_id=order_id,
    uid=uid,
    region=region,
    solicitados=result.solicitados,
    entregados=result.entregados,
    estado_adapter=result.status,
    detalle=result.detail,
    contador_antes=before.likes,
    contador_despues=after.likes,
    procedencia_inicial=inicial,
)
with open(report_path, "w", encoding="utf-8") as handle:
    json.dump(report, handle, ensure_ascii=False, indent=2, sort_keys=True)
print(json.dumps(report, ensure_ascii=False, sort_keys=True))

if result.status != "aceptado" or int(result.entregados) != amount:
    raise SystemExit(1)
if report["motivo_no_confirmado"]:
    print(
        "no confirmado: " + report["motivo_no_confirmado"],
        file=sys.stderr,
    )
    raise SystemExit(1)
PY

# ------------------------------------------------------------------ 7. informe
step "7/7 informe"
echo "informe: $REPORT"
"$PY" - "$REPORT" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    report = json.load(handle)
procedencia = report.get("procedencia") or {}
print(
    "entregados {entregados}/{solicitados} · contador {contador_antes} -> "
    "{contador_despues} (delta {delta}) · confirmado={confirmado}".format(**report)
)
print(
    "procedencia: "
    + ", ".join(f"{name}={row}" for name, row in sorted(procedencia.items()))
)
motivo = report.get("motivo_no_confirmado") or ""
if motivo:
    print(f"motivo: {motivo}")

PY
