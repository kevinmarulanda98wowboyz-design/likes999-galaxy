# Protocolo y estado real del wire

Fecha: 2026-12-11. Este documento no promete lo que no está verificado.

## Taxonomía de contratos

Hay dos ejes que no se deben mezclar:

- `contracts/SCHEMA.md`: `observado`, `congelado`, `pendiente`, `descartado`.
  Es la procedencia que exige la puerta de cobro.
- `config/garena.yaml`: `estado: capturado` (forma observada) y
  `verificado_en` (fecha ISO del primer 2xx real). `procedencia: repos`
  significa forma copiada, no verificada.

No se renombra `observado` a `verificado` sin migrar el gate, los contratos y
sus tests. `capturado` no es sinónimo de `verificado`.

## Garena (`config/garena.yaml`)

| Endpoint | Estado real | `verificado_en` | Cobro |
|---|---|---|---|
| `register` / `MajorRegister` | capturado | `2026-12-10` | verificado |
| `login` / `MajorLogin` | capturado, `procedencia: repos` | vacío | no |
| `refresh` | capturado, `procedencia: repos` | vacío | no |
| `like` / `LikeProfile` | capturado, `procedencia: repos` | vacío | no |
| `profile` / `GetPlayerPersonalShow` | capturado, `procedencia: repos` | vacío | no |
| `choose_region` | capturado, `procedencia: repos` | vacío | no |
| `logindata` | capturado, `procedencia: repos` | vacío | no |
| `update_profile` | capturado, `procedencia: repos` | vacío | no |

Observaciones:

- El host de `like`/`profile` está fijado a `client.us` en el YAML. No es una
  región de target: es un host regional. La región del target debe salir del
  perfil (campo 5) y elegir el host; si no, se falla cerrado.
- `config/garena.yaml` usa el marcador `{client_secret}` y el runtime lo lee de
  `GARENA_CLIENT_SECRET`. El `client_secret` de Garena es **público del cliente
  FF**: identifica a la app, no autoriza automatización ni se rota como una
  credencial privada. Se trata como configuración, no como secreto. El valor
  histórico no se imprime ni se copia a la documentación; no se reescribe el
  historial de git para eliminarlo.
- Un `2xx` de `LikeProfile` no confirma: falta `likes_after > likes_before`.

## Prioridad declarada por el titular

El orden es prioridad; solo se intenta el siguiente si el anterior no confirma.
`enabled` aquí significa candidato seleccionable, no cobro ni permiso del
tercero. `limitelike`, `likesff`, `likeff` y `likesffx` son Tier B: la
credencial es del usuario final y la referencia es el README de evidencia.
`hyperlikesff` sigue Tier C por falta de `MIRROR_HYPERLIKESFF_KEY`, no por
permiso.

Nota de implementación: el `WireRouter` actual avanza solo ante `retryable`;
`no_confirmado` es terminal y se persiste en idempotencia. Avanzar a otro
proveedor tras `no_confirmado` exige un ledger de pares distinto; no se hace
en silencio porque podría duplicar el mismo par.

`config/providers.yaml` es la fuente de orden. `enabled` no basta:
`authorized: true` exige `authorization_reference`; sin ella el registro falla
cerrado y el adaptador no está listo. No se implementan espejos ni replay de
tokens de paneles ajenos sin autorización escrita.

```yaml
providers:
  - name: limitelike
    enabled: true
    authorized: true
    authorization_reference: "docs/wire/evidence/limitelike/2026-12-11/README.md"
    tier: B
    medidor: garena
    requiere: sso_code
    nivel_minimo: 50
  - name: likesff
    enabled: true
    authorized: true
    authorization_reference: "docs/wire/evidence/likesff/2026-12-11/README.md"
    tier: B
    medidor: garena
    auth: firebase_refresh
  - name: likeff
    enabled: true
    authorized: true
    authorization_reference: "docs/wire/evidence/likeff/2026-12-11/README.md"
    tier: B
    medidor: garena
    auth: supabase_anon
  - name: likesffx
    enabled: true
    authorized: true
    authorization_reference: "docs/wire/evidence/likesffx/2026-12-11/README.md"
    tier: B
    medidor: garena
  - name: hyperlikesff
    enabled: false
    authorized: false
    tier: C
    falta: MIRROR_HYPERLIKESFF_KEY
```

La autorización Tier B no enciende el cobro: `ready_provider_names()` lista los
candidatos habilitados por doctrina, mientras `ready_adapters()` sigue vacío si
faltan credenciales o el medidor Garena (`GARENA_MAIN_KEY` + `GARENA_MAIN_IV`).

### Medidor y estados (doctrina)

**El medidor es Garena, no el proveedor.** `GetPlayerPersonalShow` leído con
nuestro JWT es la medición independiente. El proveedor reporta; Garena dicta:
`likes_antes`/`likes_despues` del proveedor son datos, y el veredicto solo sale
del perfil (`likes_after > likes_before`).

- `NOT_VIP` y `free_disabled` son **estado de cuenta/plan**, no fallo de wire.
- Un `2xx` del proveedor no confirma entrega; sin delta medido el resultado es
  `no_confirmado`.
- **Tier B no espera permiso, espera credencial.** `missing` solo debe nombrar
  la credencial que falta o `medidor_garena`; nunca `medidor_independiente`.
- Un `refresh.modo: credencial` sin contraseña pero con `refreshToken` cae al
  modo `token`; solo queda `revocada` si no hay ninguna de las dos credenciales.
- Un `2xx` aislado no verifica: el verificador exige baseline estable y
  `delta > 0`; `tools/tier_b_verify.py` sale `0` solo en ese caso.
- Tier C no se activa leyendo el JavaScript del panel: la clave de un tercero
  exige autorización escrita y se guarda fuera del repositorio.

## Adaptadores y contratos observados

| Adaptador | Servicio | Contrato observado | Fecha | Estado |
|---|---|---|---|---|
| `LikesFFXAdapter` | `likesffx` | `POST /api/likes/send` con `{uid, operationId, turnstileToken}` | 2026-12-11 | local; sin verificación end-to-end |
| `GarenaClient` | Garena | `config/garena.yaml`; `register` con 2xx real | 2026-12-10 | `register` verificado; resto capturado/repos |
| `sso.py` (helper) | Garena SSO | `auth_url` → code → exchange | 2026-12-11 | `app_id` 100067 y redirect `gop100067://auth/` confirmados; `exchange` devuelve `_keys`; falta code real |
| — | `limitelike` | `/api/verificar` + `/api/enviar` + job | 2026-12-11 | Tier B autorizado; contrato de frontend; falta baseline/delta real |
| `LikeFFProvider` | `likeff` | `POST /functions/v1/free-likes-claim` con `{player_id, device_id}` | 2026-12-11 | adaptador mínimo; el delta lo dicta Garena |
| — | `likesff.app` | `/api/LIKE-SITE` | 2026-12-11 | Tier B autorizado; `NOT_VIP`; sin delta |
| — | `hyperlikesff` | `/api/v1/like` | 2026-12-11 | Tier C; falta `MIRROR_HYPERLIKESFF_KEY` |

## Servicios, sin mezclar

| Servicio | Contrato conocido | Estado | Qué falta |
|---|---|---|---|
| `likesffx` | Supabase refresh + `POST /api/likes/send` con `operationId` y Turnstile | adaptador local; sin verificación end-to-end | baseline y delta reales |
| `likesff.app` | `/api/session` + `POST /api/LIKE-SITE?id=<uid>&region=BR` | `NOT_VIP`; delta 0 | cuenta/plan; no es bug de wire |
| `hyperlikesff` | `GET /api/v1/like?key=...&target=...&region=...` | sin key | `MIRROR_HYPERLIKESFF_KEY` |
| `LimiteLike` | `POST /api/verificar` con code de Garena; `POST /api/enviar` con `target_uid`; `GET /api/enviar/job` | frontend leído; sin permiso | autorización y API estable |
| Garena SSO | `auth_url` -> code -> exchange -> `MajorLogin` | helper local; `app_id`/redirect confirmados | probar `exchange` con un code real |

## Code SSO: client_id y redirect

Diseño del flujo web (pegar URL o callback HTTPS): [`SSO-WEB.md`](SSO-WEB.md).

Un authorization code está atado al `app_id` y `redirect_uri` que lo emitieron.
Un code obtenido autorizando en la web de LimiteLike pertenece a **su** cliente:
no se puede canjear con nuestro `sso.exchange` usando otro `app_id`/redirect;
Garena responderá `invalid_grant`.

- Para probar LimiteLike hoy: el code se entrega a su web o a su
  `/api/verificar`; su servidor lo canjea y retiene el token. Es un test de su
  motor, no de nuestro SSO.
- Para producción propia: hay que autorizar contra **nuestro** `app_id` y
  `redirect_uri` (extraídos del APK) y canjear con `sso.exchange`. El code de
  LimiteLike no sirve para esa ruta.
- El code es de un solo uso y no se guarda. No se pega en el chat, en un issue ni
  en un log.

### Endpoints SSO (2026-12-11, por verificar)

| Paso | Candidato | Estado |
|---|---|---|
| Autorización | `https://sso.garena.com/universal/login` | por verificar |
| Autorización | `https://sso.garena.com/api/oauth/authorize` | por verificar |
| Canje | `https://sso.garena.com/api/oauth/token` | por verificar |
| Canje | `https://account.garena.com/api/oauth/token` | por verificar |

- `auth_url(..., json_mode=True)` añade `format=json` para que el code llegue
  en el cuerpo y no en el redirect `gop100067://auth/`.
- El redirect debe ser exactamente `gop100067://auth/`; un slash de más da
  `invalid_grant`.
- `exchange()` prueba las rutas de canje en orden y solo acepta una respuesta
  con `access_token`; no incluye cuerpos ni el code en los errores.
- `tools/sso_probe.py` lee el code por stdin (sin eco) y prueba las rutas sin
  imprimir tokens.
- `invalid_grant` en todas las rutas apunta a redirect/caducidad, no a wire.

## Incógnitas que no se pueden afirmar todavía

- LimiteLike acepta un `code` en su frontend; **no** verificamos el exchange real
  contra Garena.
- Que “nivel < 50 no cuenta” es una regla de ese sitio, no una medición nuestra.
- `NOT_VIP` es estado de cuenta/plan; no se arregla con parámetros de wire.
- No hay permiso para reutilizar el backend de LimiteLike ni su motor.

## Regla de envío

Ningún adaptador abre la conexión de escritura sin `likes_before`. Si no hay
`likes_after`, el resultado es `no_confirmado`, nunca `ok`.
