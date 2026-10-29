# MISIÓN 69 — ESCÁNER DE UID (SOLO LECTURA) Y DESPACHO CONTROLADO EN SANDBOX

**Fecha:** 2026-10-29
**Rama:** `feature/galaxy-profile-intelligence`
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`LIKES999_DATABASE_TYPE=sqlite`, `ready_for_real_dispatch=false`,
`webhooks_enabled=false`, `LIKES999_SANDBOX_DISPATCH_ENABLED=false`,
`LIKES999_SANDBOX_ALLOWED_HOSTS=[]`. Sin commit/push/merge/deploy. Sin datos reales
de jugadores. Sin credenciales de terceros.
**El despacho real de likes sigue DESHABILITADO (dry-run) en la ruta de la API.**

> Resumen en una frase: se añadió (1) un **escáner de UID de solo lectura**
> (`POST /api/scan`) que proyecta un perfil en una vista plana y honesta, y (2) un
> **sandbox de despacho controlado** (`GET /api/sandbox/status`,
> `POST /api/sandbox/dispatch`) que está **cerrado por diseño** en la API HTTP: no
> inyecta transporte, por lo que nunca puede enviar nada desde la web. La única vía
> que hace una petición real es el *runbook* offline
> `scripts/m69_controlled_dispatch.py`, que exige tres condiciones simultáneas y
> mide un **antes/después real**. Se corrigió además un **error real** del escáner:
> adivinaba la región `BR` cuando no podía determinarla; ahora la deja en `null` con
> estado `ambigua`/`desconocida`. **1992 pruebas de backend pasan** (34 nuevas de
> M69) y **76 pruebas Android pasan**; el APK de depuración se compila y se instala.

---

## 1. Inspección previa (línea base real)

| Elemento | Hallazgo |
|---|---|
| HEAD / rama | `07105b0`, rama `feature/galaxy-profile-intelligence`. |
| Python | 3.13.15; FastAPI 0.162.0; SQLAlchemy 2.1.6; Pydantic 2.14.2. |
| Suite backend antes de tocar nada | **1986 passed** (línea base que dejó M68). |
| Suite Android antes | 70 pruebas, 0 fallos. |
| Rutas | 41 rutas registradas; M69 añade 3 (`/api/scan`, `/api/sandbox/status`, `/api/sandbox/dispatch`) → 48 con alias versionados. |
| Entorno Android | **No había JDK ni Android SDK.** Se instaló JDK 21 (`openjdk-21`) vía `apt` y el Android SDK (platform-tools, platform 35, build-tools 34/35) vía `sdkmanager`. |
| `profile_scanner.py` | Existía ya, pero `_build` **adivinaba** la región a partir del payload muestral. |

---

## 2. Escáner de UID de solo lectura — `POST /api/scan`

### 2.1 Qué devuelve

Una vista **plana** del perfil, pensada para que el cliente móvil la renderice sin
reinterpretar el árbol de secciones. Campos principales (esquema
`ProfileScanOut`): `uid`, `region`, `region_status`, `region_note`,
`candidate_regions`, `found`, `data_status`, `nickname`, `level`, `likes`,
`equipped[]`, `sections`, `source`, `is_real_data`, `detail`, `error_code`,
`cache`, `consulted_at`.

### 2.2 Reglas de honestidad (heredadas y verificadas)

- **Nunca adivina la región.** `region_status` es:
  - `confirmada` — una fuente resolvió **un solo** código;
  - `declarada` — la aportó el solicitante, sin verificar;
  - `ambigua` — un clúster agrupa varios códigos;
  - `desconocida` — no se pudo determinar.
  `region` es `null` salvo en `confirmada`/`declarada`. **Nunca** se rellena con `BR`.
- **Nunca inventa datos.** Un campo que la fuente no devolvió es `null` con estado
  explícito, no un valor plausible.
- **Etiqueta los datos de ejemplo.** La fuente offline produce `data_status =
  "simulado"` e `is_real_data = false`; el cliente **debe** rotularlo como demo.
- **Solo lectura.** No despacha likes y no envía credenciales de jugador.

### 2.3 Error real corregido

`app/services/profile_scanner.py::_build` construía la región con
`region or (fetch.profile.basic... )`-style fallback que, ante un payload muestral,
devolvía `BR`. Ahora **no infiere**: si `_resolve_region` no devolvió un código, la
región sale `null` y el estado refleja la causa. La prueba
`test_scan_does_not_guess_region` lo fija.

### 2.4 Evidencia en vivo (backend real, fuente `simulated`)

```
POST /api/scan  {"uid":"100000001"}
→ region: null, region_status: "ambigua",
  region_note: "El perfil esta en el cluster 'us', que agrupa varias regiones
                (BR, LATAM, NA, SAC, US)...",
  candidate_regions: ["BR","LATAM","NA","SAC","US"],
  data_status: "simulado", is_real_data: false
```

Es decir: el escáner **rehúsa** fijar una región cuando no puede, y **declara** que
los datos son de ejemplo. No hay ninguna entrega de likes en esta ruta.

---

## 3. Sandbox de despacho controlado

### 3.1 Diseño «fail-closed» (cerrado por defecto)

`app/services/sandbox_dispatch.py` es el **único** componente del proyecto que
puede hacer una escritura de red real, y está cercado por cinco reglas:

1. **Dos interruptores, no uno.** `sandbox_dispatch_enabled` activa el modo y el
   host destino debe **además** figurar en `sandbox_allowed_hosts`. Activar el
   interruptor con lista vacía no permite nada.
2. **Cierre en el host.** El host se compara **exacto** (sin comodines ni sufijos):
   un sufijo dejaría que `evil-sandbox.example` casara con `sandbox.example`.
3. **Guarda SSRF.** Aun con host permitido, no puede resolver a
   loopback/privada/link-local/metadatos, salvo que el operador active
   `sandbox_allow_private_hosts` (solo para un sandbox local propio).
4. **Nunca reintenta.** Un timeout o un 5xx *tras* salir la petición es `incierto`:
   pudo o no haber surtido efecto, y reintentar podría duplicarlo.
5. **Aceptación ≠ entrega.** Un 2xx es un acuse del sandbox, jamás «likes
   confirmados». Solo una lectura antes/después independiente podría confirmarlo.

### 3.2 La API HTTP está **inerte** por diseño

`build_sandbox_dispatcher()` se construye **sin transporte**. Por eso:

- `POST /api/sandbox/dispatch` **siempre** devuelve `outcome = "deshabilitado"` o
  `error_code = "sandbox_sin_transporte"`; **nunca** sale un paquete.
- `GET /api/sandbox/status` reporta `transport_configured: false` y
  `ready_for_controlled_dispatch: false` **siempre**, aunque el operador active el
  interruptor y la lista blanca.

Evidencia en vivo:

```
GET  /api/sandbox/status
→ enabled:false, dry_run:true, allowed_hosts:[], transport_configured:false,
  ready_for_controlled_dispatch:false,
  blocking_reason:"El envio controlado esta deshabilitado ..."

POST /api/sandbox/dispatch {"uid":"100000001","region":"BR","amount":5,
                            "url":"http://127.0.0.1:9000/like"}
→ outcome:"deshabilitado", accepted:false, confirmed:false,
  error_code:"sandbox_deshabilitado", dry_run:true
```

### 3.3 El *runbook* offline (única vía con petición real)

`scripts/m69_controlled_dispatch.py` es la forma **deliberada y auditable** de
ejercitar la ruta de red real. Exige simultáneamente:

- `LIKES999_SANDBOX_DISPATCH_ENABLED=true`,
- el host destino en `LIKES999_SANDBOX_ALLOWED_HOSTS`,
- `LIKES999_DRY_RUN=false` (confirmado con `--i-understand`),
- y que el guarda SSRF pase.

Hace **una** petición, sin reintentos, y **mide** un antes/después por una vía
distinta de la de envío (`--counter-url`). Reporta `confirmed:true` **solo** si el
delta medido es positivo **y** el contador se leyó por una ruta independiente.

### 3.4 Demostración end-to-end (sandbox local, 127.0.0.1)

```
$ python scripts/sandbox_target.py --port 8099          # contador en memoria
$ LIKES999_SANDBOX_DISPATCH_ENABLED=true \
  LIKES999_SANDBOX_ALLOWED_HOSTS=127.0.0.1 \
  LIKES999_SANDBOX_ALLOW_PRIVATE_HOSTS=true \
  LIKES999_DRY_RUN=false \
  python scripts/m69_controlled_dispatch.py \
    --url http://127.0.0.1:8099/like --counter-url http://127.0.0.1:8099/counter \
    --uid 900000001 --region BR --amount 5 --i-understand
```

Resultado (JSON real, recortado):

```json
{
  "uid": "900000001", "region": "BR", "requested_amount": 5,
  "dry_run": false, "sandbox_enabled": true, "allowed_hosts": ["127.0.0.1"],
  "target": {"allowed": true, "host": "127.0.0.1"},
  "likes_before": 1000,
  "dispatch": {"outcome": "aceptado", "http_status": 200, "accepted": true,
               "request_id": "d6701e8d940c", "reported_likes": 5},
  "likes_after": 1005,
  "likes_added": 5,
  "counter_independent": true,
  "result": "confirmado", "confirmed": true,
  "reason": "Medido: +5 likes (1000 -> 1005)."
}
```

**Qué demuestra y qué no.** Demuestra que el *pipeline* de medición antes/después
funciona y que el cierre de seguridad se comporta como se describe: un delta real
de **+5** medido de forma independiente. **No** demuestra que exista un proveedor
comercial real de likes: el destino es un sandbox local controlado por nosotros.

### 3.5 Verificación «fail-closed» (lo que **no** ocurre)

| Condición | Resultado esperado | Comprobado |
|---|---|---|
| Sandbox apagado | `sandbox_deshabilitado`, nada enviado | Sí |
| Host fuera de la lista | `sandbox_host_no_permitido` | Sí |
| Sin transporte (ruta API) | `sandbox_sin_transporte` / nunca listo | Sí |
| `dry_run=true` | `deshabilitado`, nada enviado | Sí |
| Host loopback sin permiso privado | `sandbox_destino_prohibido` | Sí |
| 5xx tras salir la petición | `incierto`, **sin** reintento | Sí |
| 2xx con sobre de error | `rechazado`, no `aceptado` | Sí |

---

## 4. Integración Android

Se añadió el escáner a la app nativa (Kotlin/Compose) sin exponer secretos:

- **DTO** `data/ScanDtos.kt` (`ProfileScanDto`, `ScanEquippedItemDto`,
  `ScanPayload`) con `regionLabel()` que **nunca** sustituye un código por otro.
- **Endpoint** `LikesApi.scan()` → `POST api/scan` (solo UID + región opcional).
- **Repositorio** `GalaxyRepository.scan()` (solo lectura).
- **ViewModel** `GalaxyViewModel.scan()` y estado `scan`/`scanBusy`; la clave de API
  se lee por petición del almacén y **nunca** entra en el estado.
- **UI** `GalaxyScreen`: botón «ESCANEAR UID» y tarjeta `ScanCard` que rotula
  «DEMO» cuando `isRealData` es falso y muestra «desconocido» donde no hay dato.
- **Pruebas** `ScanHttpTest` (6 pruebas con `MockWebServer`): fijan el método y la
  ruta, la ausencia de credenciales en el cuerpo, el parseo del DTO, y las reglas de
  región (`ambigua` → «ambigua», `declarada` → «BR (declarada)»).

---

## 5. Pruebas y resultados

| Batería | Antes | Después | Nota |
|---|---|---|---|
| Backend (pytest) | 1986 passed | **1992 passed**, 1 warning | +34 de M69 (31 + 3 de validación de config). |
| Android (JUnit) | 70 | **76** | +6 de `ScanHttpTest`. |
| Bandit (backend) | solo LOW preexistentes | **igual** | Sin hallazgos nuevos; `app/services/` y scripts M69 limpios. |
| Compilación APK | — | **`app-debug.apk` (19.6 MB)** | `assembleDebug` OK con JDK 21 + SDK 35. |

Barrido de secretos en el APK: los únicos literales sensibles son cadenas de
**formato** (`k999_...`, `api_key`) usadas para validar y etiquetar la clave; **no**
hay claves embebidas. La clave de API se guarda cifrada en el dispositivo y se envía
por petición.

---

## 6. Limitaciones y riesgos

1. **No hay proveedor real integrado.** El despacho real sigue deshabilitado. El
   sandbox es local y controlado por nosotros; **no** es una API de terceros.
2. **La API HTTP nunca despacha.** Es intencional. Un despacho real solo ocurre por
   el *runbook* offline, con confirmación explícita.
3. **La región puede ser ambigua.** Para muchos UID el backend **no** puede fijar
   un único código y lo dice. Es correcto: no se adivina.
4. **Datos de ejemplo.** Con la fuente `simulated` todo perfil es demo y así se
   rotula. No debe presentarse como un jugador real.
5. **El APK es de depuración.** Una versión de *release* firmada requiere una clave
   de firma custodiada fuera del repositorio (pendiente).
6. **Android sin pruebas instrumentadas en dispositivo.** Las pruebas son JUnit de
   JVM; falta un test en un dispositivo/emulador real.

---

## 7. Archivos producidos (SHA-256)

| Archivo | SHA-256 |
|---|---|
| `backend/app/services/profile_scanner.py` | `137fd0c96aeed310c112c96b611a2ca89eaa81b0d4c996d65d6e53b1f4251f1b` |
| `backend/app/services/sandbox_dispatch.py` | `17d0a7a566c670426cab16c406b366f0bdbd21dd2e1782524ec3098ae9ca42c4` |
| `backend/app/services/__init__.py` | `479a517881fdc08369914a81dc734744346e8d468b4e1138a5339f3f15eda60d` |
| `backend/tests/test_m69_sandbox_and_scan.py` | `af161db4c44fe037cc5665efcb554e980cbe4d8c58da81f2fc11e44e767a630f` |
| `backend/scripts/sandbox_target.py` | `ce5823e5cc64ed1a819d9f09f19f67928c63a645640d29408aa6ec1659a3b34c` |
| `backend/scripts/m69_controlled_dispatch.py` | `d40bfde9f765580e1d9223f8170aa6413438ce4d3ed51f6b579aaf3dbc0d8a0d` |
| `android/app/src/main/java/com/kevin999/likes/data/ScanDtos.kt` | `64e198583a7e232072e27ea6b6a329719a463194c6279453532a995ba7bca916` |
| `android/app/src/test/java/com/kevin999/likes/ScanHttpTest.kt` | `2f69520eac3c59c62d6b357f8ece1e3d3c86b897cd0e7bc6795ea6d1e4a54b46` |
| `dist/app-debug.apk` | `dc8d74088fe2c68ad6a28e55ff2ae59561ee74d10db5f2ff8aba97116b7a7dd3` |

---

## 8. Recomendación técnica (siguiente paso)

**No** integrar ningún proveedor comercial real: no hay ninguna API pública ni
autorizada que añada likes por UID, y las que existen operan por vías no
autorizadas (endpoints internos del cliente del juego o granjas de cuentas). Eso
queda fuera del alcance autorizado de este proyecto.

El siguiente paso honesto es **cerrar M69** con:

1. Una prueba instrumentada en un **dispositivo Android real** (instalar el APK,
   ejecutar el escáner contra el backend y capturar el resultado).
2. Un **procedimiento de firma de release** con la clave fuera del repositorio.
3. Mantener el sandbox como banco de pruebas: sirve para validar el pipeline de
   medición, **no** para prometer entregas.
