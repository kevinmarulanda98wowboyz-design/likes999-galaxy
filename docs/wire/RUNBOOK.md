# RUNBOOK — Capa de Transporte (ADR-0007)

Documento operativo para la capa de transporte y superficies no oficiales bajo ADR-0007.

- Sin credenciales de terceros; el operador aporta UID y región.
- Sin estado `observado` y evidencia registrada, no se habilita cobro ni confirmación.
- Cambios de superficie pasan a `pendiente` antes de cualquier nueva promoción.
- Tier B usa la credencial del usuario final; Tier C exige la clave del tercero.
- Un 2xx **no** confirma. Solo un delta medido en un contador independiente.

## Uso Tier B con baseline/delta propio

Con una credencial Garena propia (token y open_id del usuario), el CLI mide el
perfil antes y después y solo devuelve `ok` si `likes_after > likes_before`:

```bash
WIRE_ACCESS_TOKEN='<TOKEN_REDACTADO>' WIRE_OPEN_ID='<OPEN_ID>' \
  WIRE_UID=449151906 WIRE_REGION=US \
  PYTHONPATH=backend python tools/wire_send.py --provider limitelike
```

El code de LimiteLike se pasa en `LIMITELIKE_CODE`; para `likesff` y `likesffx`
se usan sus variables de `.env.example`. Sin medidor Garena
(`GARENA_MAIN_KEY`/`GARENA_MAIN_IV`) el comando falla cerrado y no envía. La API equivalente es
`POST /api/providers/tiers/route` con `{uid, region, operation_id, mode?, surface?}`.

## Captura autenticada de panel (ADR-0011)

Una cookie de sesión del operador es una credencial del operador, no de un
tercero. Se guarda cifrada en el vault, con permisos `0600`, y se usa para
capturar el backend de un panel. `auth: session_cookie` y `auth: api_key` son
valores válidos del contrato. Un `GET` de lectura es libre; el envío real se
limita a uno por prueba.

**Orden obligatorio:** vía 1 (clave `lk_`, 30 s) → vía 3 (`--map`, no gasta) →
vía 2 (cookie) **solo si el mapa muestra un endpoint de like interno**. Con el
mapa en mano se actualiza el contrato y no se discute la ruta.

```bash
# Vía 3: descubrir rutas del panel con un cookies.txt del operador
python tools/harvest/panel.py --cookies ~/.panel.cookies \
  --base https://likeff.com.br --page /painel/autolike --map

# Guardar la cookie (nunca en el repo; el vault cifra el valor y lo deja 0600)
python tools/panel_capture.py --surface likeffbr_panel \
  --vault /data/wire/vault.json --store-cookie \
  --cookie-file ~/.panel.cookies --ttl 3600

# Varias lecturas y UN envío de prueba con la ruta observada
python tools/panel_capture.py --surface likeffbr_panel \
  --vault /data/wire/vault.json \
  --get /painel/autolike \
  --csrf-page /painel/autolike \
  --send /painel/autolike/novo \
  --form uid=<UID_PROPIO> --form regiao=BR
```

`likeff.com.br` usa un `_csrf` oculto en el formulario, no una cookie
`XSRF-TOKEN`. `--csrf-page` hace un `GET` libre, extrae ese campo y lo añade al
cuerpo del `POST`. Si el panel usara `XSRF-TOKEN`, la CLI lo extrae de la cookie
y lo URL-decodea; también se acepta `--csrf` o `--csrf-file`. El token se
redacta en la evidencia.

`tools/harvest/panel.py --replay` también hace una sola petición y exige
`--allow-send` para métodos que no sean `GET`. Si la ruta observada difiere de
la del contrato, se actualiza `contracts/` antes de promover.

`--dry-run` muestra las rutas sin abrir red. Si la sesión caducó o murió porque
se entró desde otro dispositivo, el comando responde `needs_relink` y hay que
volver a entrar en el panel y guardar una cookie nueva; no se reintenta a
ciegas. Un `409` es el cooldown de 24 h por UID: no significa que la vía esté
rota. No se automatiza el login de Google del panel con cookies de Google; la
cookie de sesión es suficiente y es menos frágil. `likeff.com.br` no es
`likeff.com`: no se mezclan contratos.

La captura escribe `request.curl` y `response.txt` redactados en
`docs/wire/evidence/<superficie>/<fecha>/`; nunca guarda la cookie. Si el panel
y `/v1` divergen, manda la ruta del contrato.

El 2026-12-21 se ejecutó la captura pendiente con `uid=449151906` y
`regiao=BR`: `conferir` devolvió `ok:true` y un único `POST
/painel/autolike/novo` agregó el ID (`Seus IDs 1`). Evidencia en
`docs/wire/evidence/likeffbr_panel/2026-12-21/`. El panel es un autolike
programado a las 04:05; no se midió delta y el contrato sigue `pendiente`.

## Pipeline integrado, KeyPool y ventanas

El router principal (`TierRegistry.route` → `WirePipeline.dispatch`) aplica en
orden: deduplicación `(uid, superficie, día)`, ventana horaria, puerta
`allow_dispatch`, envío por el adaptador y puerta `allow_charge` sobre el delta
medido. Si todas las superficies están cerradas, la solicitud queda en
`pending.json`; `drain()` la reenvía cuando abre la siguiente ventana.

```bash
# Estado de ventanas y cola pendiente (no envía likes)
python3 tools/harvest/window_watch.py --json

# Extracción de constantes públicas (HTML/JS del navegador)
python3 tools/harvest/bundle.py --keypool

# KeyPool local, permisos 0600, fuera del repositorio
python3 tools/harvest/keypool.py summary
```

`~/.ff_keys.json` guarda las claves públicas halladas (`anon_key`,
`firebase_key`, `turnstile_sitekey`, `supabase_url`, rutas). El pool rechaza
cualquier ruta dentro del repositorio. Los valores completos de una extracción
solo se escriben en `drafts/` (ignorado por git). Nunca copie tokens de
refresco, códigos de proveedor ni sesiones al pool.

`tools/harvest/consts.py` es un wrapper de compatibilidad sobre
`tools/harvest/bundle.py`: conserva el reporte y la validación de Supabase, pero
la extracción y el `fetch` viven en un solo módulo. `tools/harvest/switch_probe.py`
tampoco declara endpoints propios: lee `contracts/mirror.surfaces.yaml` y pasa
por `allow_dispatch` antes de enviar. No mide delta ni promueve evidencia.

```bash
# Sonda de interruptor: método/URL desde el contrato y cupo del pipeline
python3 tools/harvest/switch_probe.py --surface likeff --uid <UID_PROPIO> \
  --region US --dry-run

# Wrapper histórico de constantes (misma extracción que bundle.py)
python3 tools/harvest/consts.py https://likesffx.com
```

`switch_probe.py` devuelve `4` si `allow_dispatch` bloquea, `1` si falla la red
y `0` cuando hay respuesta HTTP o `--dry-run`.

El adaptador `likesffx` usa el host público de Supabase
`https://fuaxlyohbkicivbdillj.supabase.co` por defecto. `LIKESFFX_SUPABASE_URL`
o la clave pública `supabase_url` del KeyPool lo sobrescriben. El endpoint de
envío se resuelve del contrato; `LIKESFFX_SEND_URL` solo existe como override
explícito para pruebas.

En Supabase, `sb_publishable_...` sustituye a la anon key y se envía en el
header `apikey`. El adaptador la toma del pool como `anon_key`; no hace falta
pedirla como variable de entorno. `wire_send.py` carga el pool por defecto:

```bash
python tools/harvest/keypool.py add likesffx 'sb_publishable_...'
PYTHONPATH=backend python tools/wire_send.py --provider likesffx \
  --uid <UID_PROPIO> --region US --dry-run
```

La cuenta operadora se obtiene por la API de Supabase Auth, sin DevTools:

```bash
set -a; . .vps/.env; set +a
python tools/harvest/likesffx_login.py \
  --email <EMAIL_OPERADOR> --password '<SECRETO>' \
  --out ~/.ff_likesffx.json \
  --vault /srv/likes999-galaxy/data/wire/vault.json
```

Guarda email, contraseña y refresh token con permisos `0600`; no los imprime.
El vault recibe solo el refresh token cifrado y es lo que lee el adaptador. Si
la cuenta es nueva y Supabase exige confirmar el email, `--signup` no devuelve
sesión: confirma el correo y repite sin `--signup`.

### Credenciales de usuarios

Los usuarios registrados vinculan su propia cuenta desde
`/v2/perfil/potenciador`. El backend valida el refresh token contra Supabase y
guarda solo el token cifrado en `LIKES999_USER_CREDS_DB` (por defecto
`/data/wire/user_creds.db`). Nunca persiste contraseñas.

```dotenv
LIKES999_USER_CREDS_DB=/data/wire/user_creds.db
LIKES999_USER_CREDS_KEY=...       # opcional; si falta usa la del vault
LIKES999_PUBLIC_LIKE_FALLBACK=operador  # operador | denegar
LIKES999_PUBLIC_BASE_URL=https://griid.online  # redirect_to de Google
```

Tres caminos de vinculación:

1. `Vincular con Google` usa `/auth/v1/authorize` de Supabase y vuelve a
   `/v2/vincular/retorno`, que canjea el `refresh_token` del hash.
2. `Ya entré a likesffx: pegar token` acepta el `refresh_token` copiado del
   Local Storage de `likesffx.com/auth`.
3. `POST /like/link/google` acepta un `id_token` de Google y lo canjea con
   Supabase (`grant_type=id_token`).

El 2026-12-12 el proyecto de Supabase responde
`400 validation_failed: missing OAuth secret` al iniciar el OAuth de Google,
aunque `external.google=true`. El botón queda deshabilitado con ese motivo; el
camino 2 funciona sin configuración adicional. Para habilitar el camino 1 hay
que cargar client ID y secreto OAuth de Google en Supabase. GRIID tampoco tiene
`GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, así que el camino 3 espera un cliente
Google que emita el `id_token`.

`operador` permite que quien no vinculó use la cuenta del servidor (un envío
por ciclo). `denegar` exige vinculación. `cola` no está implementado. Si el
proveedor invalida el refresh dos veces, la fila pasa a `needs_relink` y el
usuario debe volver a vincular.

`wire_send.py` también lee `~/.ff_meter.json` cuando faltan
`WIRE_ACCESS_TOKEN`/`WIRE_OPEN_ID`. `--refresh-meter` está deshabilitado por
T-58: no crea invitados. Importa un medidor existente con
`tools/harvest/meter.py --from-curl` o coloca el JSON en `~/.ff_meter.json`.
`--dry-run` valida superficie, puerta y credenciales sin enviar ni medir.

### Resolver `meter` para la API

Con `LIKES999_PROFILE_RESOLVER=meter`, `POST /api/providers/tiers/route` mide
con el medidor existente (`~/.ff_meter.json` o `LIKES999_METER_FILE`) usando la
región solicitada. El resolver solo lee: no llama a `oauth.register_guest`, no
crea invitados y no resuelve Turnstile. Si falta el token, la región o el
contador, devuelve `None` y el adaptador falla cerrado.

El token de Turnstile no se genera ni se evade desde este repositorio: debe
venir de una sesión legítima del titular de la cuenta. Los envíos reales solo
se permiten con una cuenta propia o con autorización escrita del proveedor.

`config/wire_windows.yaml` define franjas por superficie. Una superficie sin
configuración se considera abierta para no romper el comportamiento previo; una
superficie con `cerrada: true` nunca despacha.

## Verificación de `hyperlikesff` (UID 449151906, US)

La clave y el token nunca se escriben en el repositorio. Use los marcadores
`<TOKEN_REDACTADO>`, `{access_token}`, `{refresh_token}`, `{uid}`, `{region}`,
`{target_uid}`.

1. **Baseline independiente** (lectura del perfil, sin enviar like). Con una
   sesión propia de Garena:
   ```bash
   PYTHONPATH=backend:. python tools/ff_probe.py \
     --token '<TOKEN_REDACTADO>' --open-id '<OPEN_ID>' \
     --uid 449151906 --region US --dry
   ```
   Anote `profile antes: ... likes=<N>`.
2. **Llamada real 2xx** al proveedor Tier C:
   ```bash
   curl -sS -o /tmp/hyperlikesff.json -w '%{http_code}\n' \
     'https://hyperlikesff.com/api/v1/like?key=<TOKEN_REDACTADO>&target=449151906&region=US'
   ```
   Guarde el código y el JSON **sin** la clave; `likes_antes`/`likes_despues`
   de la respuesta son solo `reported`, no confirmación.
3. **Después independiente** (misma sesión, 5-30 s después):
   ```bash
   PYTHONPATH=backend:. python tools/ff_probe.py \
     --token '<TOKEN_REDACTADO>' --open-id '<OPEN_ID>' \
     --uid 449151906 --region US --dry
   ```
   Anote `profile despues: ... likes=<M>`.
4. **Promoción:** solo si el paso 2 devolvió `2xx` **y** `M > N`. Entonces
   registre `verificado_en` y el delta en
   `docs/wire/evidence/hyperlikesff/2026-12-11/README.md` y `meta.yaml`.
   `config/garena.yaml` gobierna los endpoints de Garena, no este proveedor:
   no lo use para fingir una verificación de hyperlikesff. Si más adelante se
   añade una fila de proveedor, exija `procedencia: observado` y
   `verificado_en` no vacío. Si `M == N`, `M < N` o falta el `2xx`, deje
   `verificado_en: ""` y el cobro sigue bloqueado.
