# Ejecución (6 pasos, sin decisiones)

1. Claves AES
   grep -hE '^GARENA_MAIN_(KEY|IV)=' /srv/likes999-galaxy/.vps/.env
   # si vacío: ver docs/wire/CLAVES.md (candidatos + verificación)
2. Verificar claves
   PYTHONPATH=backend python tools/cipher_key_check.py
3. Medidor
   PYTHONPATH=backend python tools/harvest/meter.py --region US --out ~/.ff_meter.json
4. Pool
   python tools/harvest/keypool.py add likesffx '<sb_publishable_...>'
5. Puerta (no gasta)
   python tools/harvest/switch_probe.py --surface likesffx --uid <UID_US> --region US --dry-run
6. Envío
   TT=$(python tools/harvest/turnstile.py https://likesffx.com/app)
   LIKESFFX_TURNSTILE_TOKEN=$TT PYTHONPATH=backend python tools/wire_send.py \
     --provider likesffx --mode probing --uid <UID_US> --region US

## Salidas esperadas
- paso 2: `ok` o el par correcto
- paso 5: `acepta` | `exige_vip` | `cerrado`
- paso 6: `{"status":"ok","measured":N}` con N>0

## Si falla
- `sin_baseline` → paso 3 (medidor), no el proveedor
- `cloudflare_403` → token viejo, repetir paso 6
- `free_disabled` → interruptor de ellos
- `missing: [...]` → falta ese valor del pool
