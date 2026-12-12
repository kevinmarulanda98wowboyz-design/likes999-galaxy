# Ejecución (6 pasos, sin decisiones)

1. Claves AES (en el VPS donde vive .vps/.env; no imprimir secretos en logs públicos)
   test -f /srv/likes999-galaxy/.vps/.env && echo "env_ok" || echo "sin_vps_env"
2. Verificar claves (requiere --fixture o --har, --key y --iv)
   # El fixture de un like real no se versiona. Genera uno con:
   #   python3 tools/capture_analyze.py --har captura.har \
   #     --labels etiquetas.txt --fixture-out tests/fixtures/like_body.bin
   LIKE_FIXTURE="${LIKE_FIXTURE:-tests/fixtures/like_body.bin}"
   test -f "$LIKE_FIXTURE" || {
     echo "falta $LIKE_FIXTURE (genera el fixture desde una captura real)"; exit 2;
   }
   PYTHONPATH=backend python3 tools/cipher_key_check.py \
     --fixture "$LIKE_FIXTURE" \
     --key "${GARENA_MAIN_KEY:?falta GARENA_MAIN_KEY}" \
     --iv "${GARENA_MAIN_IV:?falta GARENA_MAIN_IV}"
3. Medidor (sin crear invitados; usando sesión existente vía --from-curl o ~/.ff_meter.json)
   PYTHONPATH=backend python3 tools/harvest/meter.py \
     --from-curl "${METER_CURL_FILE:?falta METER_CURL_FILE}" --region US --out ~/.ff_meter.json
4. Pool (constante pública sb_publishable_...)
   python3 tools/harvest/keypool.py add likesffx "${LIKESFFX_PUBLISHABLE_KEY:?falta key}"
5. Puerta (no gasta)
   python3 tools/harvest/switch_probe.py --surface likesffx --uid "${UID_US:?falta UID_US}" --region US --dry-run
6. Envío (en entorno con navegador/sesión real y UID concreto)
   TT=$(python3 tools/harvest/turnstile.py https://likesffx.com/app)
   LIKESFFX_TURNSTILE_TOKEN="$TT" PYTHONPATH=backend python3 tools/wire_send.py \
     --provider likesffx --mode probing --uid "${UID_US:?falta UID_US}" --region US

## Salidas esperadas
- paso 2: `{"veredicto":"clave_valida"}`
- paso 5: `acepta` | `exige_vip` | `cerrado`
- paso 6: `{"status":"ok","measured":N}` con N>0

## Envío desde la web

`/recibir-like` sirve el widget Turnstile y `POST /api/public/like` usa la
sesión operadora del servidor. El token lo aporta el navegador y no se guarda.
Detalle, variables y contrato: `docs/wire/ENVIO-PUBLICO.md`.

El `dry_run` global no gobierna esta ruta: la capa `wire` tiene sus propias
puertas y solo confirma con delta medido. No pongas `LIKES999_DRY_RUN=false`
con `LIKES999_PROVIDER=simulated`; el arranque lo rechaza.

## Si falla
- `sin_baseline` → paso 3 (medidor), no el proveedor
- `cloudflare_403` → token viejo o falta sesión de navegador, repetir paso 6
- `free_disabled` → interruptor del sitio
- `missing: [...]` → falta ese valor en `~/.ff_keys.json`
