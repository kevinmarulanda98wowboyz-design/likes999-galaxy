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
| 409 | `duplicado_hoy` | Ese UID ya tuvo un envío confirmado hoy (UTC) |
| 429 | `limite_ip` | Demasiadas escrituras públicas desde la misma IP |
| 502 | `sin_delta`, `sin_baseline`, `cloudflare_403`… | El proveedor no confirmó entrega |
| 503 | `sin_adaptador`, `sin_auth`, `ventana_cerrada`… | Falta credencial, medidor o ventana |

Un `200` exige que el medidor independiente observe `likes_after > likes_before`.
Un 2xx del proveedor por sí solo **no** confirma nada.

## Deduplicación

- Por UID y día UTC: contador persistente en `rate_limit_counters` con ventana
  de 86 400 s (alineada a medianoche UTC). No se pierde al reiniciar.
- Por IP: `check_public_write`, ventana de una hora.
- En proceso: un candado evita dos peticiones simultáneas del mismo UID.

El contador de UID se marca **solo después** de un `ok` medido, así que un fallo
de credencial o de medidor no bloquea el reintento.

## Variables

```dotenv
LIKESFFX_SUPABASE_ANON_KEY=...
LIKESFFX_REFRESH_TOKEN=...        # cuenta operadora; rota en cada uso
LIKES999_WIRE_VAULT_KEY=...       # Fernet estable, obligatorio en producción
LIKES999_WIRE_VAULT=/data/wire/vault.json
LIKES999_WIRE_IDEMPOTENCY=/data/wire/idem.json
LIKES999_WIRE_STATE_DIR=/data/wire/state
LIKES999_WIRE_EVIDENCE_DIR=/data/wire/evidence
GARENA_MAIN_KEY=...
GARENA_MAIN_IV=...
LIKES999_PROFILE_RESOLVER=meter   # o un resolver con lectura real
```

`LIKESFFX_TURNSTILE_TOKEN` es solo una semilla para la CLI; el endpoint público
no la necesita.

Sin `LIKES999_WIRE_VAULT_KEY` se usa una clave efímera por proceso: el refresh
token rotado se pierde y el segundo envío falla. En producción la clave y la
ruta del vault deben ser estables y persistentes.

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

- El VPS no tiene hoy `LIKESFFX_*` ni un medidor válido en el contenedor. El
  endpoint queda desplegado y honesto: responde `sin_adaptador` o `sin_auth`
  hasta que el operador aporte esas credenciales. No se inventó ninguna.
- `limite_dia: 1` se aplica por superficie/adaptador, no por cuenta. Con una
  sola cuenta operadora hay **un despacho al día**; el dedup por UID es una
  segunda barrera, no un multiplicador. Para atender a más usuarios hay que
  añadir cuentas operadoras y rotarlas en el registro (no implementado).
- El medidor de `tools/harvest/meter.py` solo importa una sesión con
  `--from-curl` (T-58); el importador deja `open_id` vacío y `meter_likes` lo
  exige. Hasta corregir eso, el medidor no puede confirmar el delta y el
  endpoint falla cerrado con `sin_baseline`.
