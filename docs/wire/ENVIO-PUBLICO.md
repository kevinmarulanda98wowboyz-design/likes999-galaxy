# Envío público (`/recibir-like` + `POST /api/v1/public/like`)

## Qué hace

El visitante escribe su UID, elige la región y resuelve su propio Turnstile en
el navegador. El backend usa **una sola cuenta operadora** (el refresh token de
likesffx que vive en el entorno del servidor) para ejecutar el envío. El token
Turnstile viaja en el cuerpo de la petición, se usa una vez y **no se guarda** en
el vault ni en disco.

No hay N cuentas ni N refresh tokens. Si la comunidad crece, se rota la cuenta
operadora; el widget no cambia.

## Contrato

`POST /api/v1/public/like` (el alias legado `/api/public/like` sigue
respondiendo, pero registra un aviso de versión)

```json
{"uid": "123456789", "region": "US", "turnstile_token": "<token del widget>"}
```

Respuestas:

| HTTP | `detail.error` | Significado |
| --- | --- | --- |
| 200 | — | `{"ok": true, "measured": N}` con `N > 0` |
| 400 | `region_no_soportada` | Región fuera de US/BR/SAC/NA |
| 409 | `duplicado_hoy` | Ese UID ya tuvo un envío confirmado en el ciclo actual |
| 429 | `limite_ip` | Demasiadas escrituras públicas desde la misma IP |
| 502 | `sin_delta`, `sin_baseline`, `cloudflare_403`… | El proveedor no confirmó entrega |
| 503 | `sin_adaptador`, `sin_auth`, `ventana_cerrada`… | Falta credencial, medidor o ventana |

Un `200` exige que el medidor independiente observe `likes_after > likes_before`.
Un 2xx del proveedor por sí solo **no** confirma nada.

## Deduplicación

- Por UID y ciclo de likesffx: contador persistente en `rate_limit_counters`
  con ventana de 86 400 s que empieza a las **13:00 de America/Sao_Paulo**, no a
  medianoche UTC. No se pierde al reiniciar.
- Por IP: `check_public_write`, ventana de una hora.
- En proceso: un candado evita dos peticiones simultáneas del mismo UID.

El contador de UID se marca **solo después** de un `ok` medido, así que un fallo
de credencial o de medidor no bloquea el reintento. El `Quota` del pipeline y el
`DailyDedup` reciben el mismo día de ciclo para no bloquear tres horas de más ni
liberar tres horas antes.

## Variables

```dotenv
LIKESFFX_SUPABASE_ANON_KEY=...
LIKESFFX_REFRESH_TOKEN=...        # cuenta operadora; rota en cada uso
LIKESFFX_ACCOUNT=likesffx         # identidad para el cupo por cuenta
LIKES999_WIRE_VAULT_KEY=...       # Fernet estable; recomendado en producción
LIKES999_WIRE_VAULT=/data/wire/vault.json
LIKES999_WIRE_IDEMPOTENCY=/data/wire/idem.json
LIKES999_WIRE_STATE_DIR=/data/wire/state
LIKES999_WIRE_EVIDENCE_DIR=/data/wire/evidence
LIKES999_KEYPOOL=/data/wire/keys.json
LIKES999_METER_FILE=/data/wire/meter.json
GARENA_MAIN_KEY=...
GARENA_MAIN_IV=...
LIKES999_PROFILE_RESOLVER=meter   # o un resolver con lectura real
```

`LIKESFFX_TURNSTILE_TOKEN` es solo una semilla para la CLI; el endpoint público
no la necesita. La `anon key` pública se lee del KeyPool; el refresh token de la
cuenta operadora se lee del entorno o del vault.

Si falta `LIKES999_WIRE_VAULT_KEY`, la clave se genera una vez y se guarda en
`<vault>.key` con permisos `0600`. Así el refresh token rotado sigue siendo
legible tras un reinicio. En producción conviene fijar la clave por entorno y
mantener el vault en un volumen persistente.

### Cuenta operadora

`tools/harvest/likesffx_login.py` crea o autentica la cuenta por la API de
Supabase y guarda email, contraseña y refresh token en un archivo `0600`. La
clave pública se lee de `--key`, de `LIKESFFX_SUPABASE_ANON_KEY` o del KeyPool.

```bash
set -a; . .vps/.env; set +a
python tools/harvest/likesffx_login.py \
  --email operador@dominio.tld --password '<secreto>' \
  --out ~/.ff_likesffx.json \
  --vault /srv/likes999-galaxy/data/wire/vault.json
```

El archivo local guarda email, contraseña y refresh token con permisos `0600`;
el vault guarda solo el refresh token cifrado, que es lo que lee el adaptador.
Si `--signup` no devuelve sesión, la cuenta quedó pendiente de confirmación por
email. Confírmala y vuelve a ejecutar el login sin `--signup`. No se debe pegar
el par email/contraseña en el repositorio.

## Por qué el `dry_run` global no gobierna este endpoint

`LIKES999_DRY_RUN` protege el pipeline histórico (`submit_request`, worker y
proveedor `simulated`). El envío público usa la capa `wire` (ADR-0007/0010), que
tiene sus propias puertas: `allow_dispatch` antes de ejecutar y `allow_charge`
después, y solo confirma con delta medido. No se debe poner
`LIKES999_DRY_RUN=false` con `LIKES999_PROVIDER=simulated`: el arranque lo
rechaza, con razón.

## Seguridad

- La sitekey de Turnstile es pública; el secreto de la cuenta operadora no.
- El token del visitante no se registra en logs ni se devuelve en la respuesta.
- La CSP de `/recibir-like` abre solo `https://challenges.cloudflare.com`; el
  resto de páginas conserva `default-src 'none'`.
- Un UID solo recibe un envío confirmado al día. El límite por IP es independiente.
- Si falta cualquier pieza, el endpoint responde cerrado con el nombre de la
  variable que falta; nunca simula una entrega.

## Limitaciones conocidas (2026-12-12)

- El VPS no tiene hoy `LIKESFFX_SUPABASE_ANON_KEY` ni `LIKESFFX_REFRESH_TOKEN`,
  y `/data/wire/meter.json` aún no existe. El endpoint queda desplegado y
  honesto: responde `sin_adaptador` con la lista de variables faltantes hasta
  que el operador aporte esas credenciales. No se inventó ninguna.
- `limite_dia: 1` se aplica por `superficie:cuenta` cuando el adaptador declara
  `LIKESFFX_ACCOUNT`. Con una sola cuenta operadora sigue habiendo **un
  despacho al día**; el dedup por UID es una segunda barrera, no un
  multiplicador. Para atender a más usuarios hay que añadir cuentas operadoras y
  rotarlas en el registro (no implementado).
- El registro en GRIID **no** crea cupo en likesffx. Cualquier visitante puede
  abrir `/recibir-like`, pero el envío consume el cupo de la cuenta operadora.
  Con una sola cuenta, el primero que despacha agota el día; los demás reciben
  `limite_dia_alcanzado` (503). Para 30 usuarios/día hacen falta 30 cuentas
  operadoras o un proveedor con más cupo.
- `tools/harvest/meter.py --from-curl` ya extrae el host y `meter_likes` acepta
  un JWT de sesión sin `open_id`. `mint()` sigue deshabilitado por T-58: el
  medidor no registra invitados. Sin un `meter.json` válido el delta no se puede
  confirmar y el endpoint falla cerrado con `sin_baseline`.
