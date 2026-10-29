# Misión 32 — GALAXY Profile API Core (núcleo de la API de perfiles)

Fecha: 2026-10-27
Rama: `feature/galaxy-profile-intelligence`
Entregable único de la misión: este documento.

## 1. Objetivo de la misión

Convertir la API de perfiles de LIKES999 GALAXY en el núcleo propio del
producto: una API que acepta un **UID** y devuelve **solo los campos necesarios
para pintar un perfil**, desacoplada del proveedor de datos, con una caché
eficiente y preparada para el futuro.

La misión 30 dejó claro el panorama: **no existe hoy un proveedor autorizado y
operativo** con el que enviar likes, y la fuente de perfil activa sigue siendo
`offline-sample` (datos de ejemplo, `is_real_data: false`). Esta misión **no
activa ningún proveedor**: endurece el núcleo que ya existe para que, cuando
llegue una fuente real, el sistema ya distinga con precisión qué pasó en cada
consulta.

## 2. Punto de partida (lo que ya existía)

Antes de tocar nada, audité el código real:

- `backend/app/player_profile.py` — modelo de perfil; cada campo es un `Field`
  con `value` + `status`; `ProfileFetch` / `ProfileFetchStatus`.
- `backend/app/profile_source.py` — `ProfileSource` (interfaz),
  `OfflineSampleProfileSource` (por defecto) y `HttpProfileSource` (real, apagada
  sin URL + clave; solo emite `GET`).
- `backend/app/galaxy.py` — fachada `GalaxyService` + `ProfileCache` (TTL 300 s,
  tope 512 entradas).
- `backend/app/main.py` — `POST /api/profile` (con clave) y
  `POST /api/public/profile` (sin clave, límite por IP), más
  `POST /api/galaxy/cache/reset`.
- `backend/app/schemas.py` — `ProfileResponseOut` / `PublicProfileResponse`.

La línea base era **939 pruebas en verde**.

## 3. Huecos reales encontrados

Comparando lo que la misión pide con lo que el código hacía, aparecieron cuatro
huecos. No son fallos de seguridad: son omisiones de información que obligan al
cliente a adivinar o que hacen indistinguibles dos situaciones distintas.

### H1 — Todos los errores se veían igual

`status` solo valía `error`. Una credencial rechazada (401/403), un límite
(429), un timeout, un 5xx y un JSON ilegible producían **el mismo** `status`.
Un cliente no podía decir al operador "revisa la clave" frente a "reintenta en
un momento". La misión exige distinguir estos casos.

### H2 — Dos peticiones simultáneas duplicaban la llamada al proveedor

Con la caché fría, dos consultas concurrentes al mismo `(uid, region)` lanzaban
**dos** peticiones al proveedor. Con una fuente real y con cuota, eso es gastar
el doble y arriesgar un 429 evitable. No había *single-flight*.

### H3 — Sin tope de concurrencia ni de tamaño de respuesta

Una ráfaga de UIDs distintos abría tantas peticiones como peticiones entraran.
Y `HttpProfileSource` leía `response.json()` sin límite: un proveedor roto o
hostil podía hacernos bufferizar una respuesta enorme.

### H4 — El cliente tenía que inferir "¿es real, de ejemplo o nada?"

Para responderlo había que combinar `is_real_data` con la clave `source`. Es una
inferencia fácil de equivocar. La misión pide que el estado de los datos sea
explícito.

## 4. Cambios aplicados (aditivos, sin romper contratos)

Todos los cambios **añaden** campos; ninguno elimina ni renombra un campo
existente. Los 939 tests previos siguen pasando sin modificarlos.

### 4.1 Códigos de error precisos — `player_profile.py`

Nuevo `ProfileErrorCode` (14 valores): `fuente_no_configurada`, `uid_invalido`,
`region_requerida`, `region_invalida`, `solicitud_invalida`, `no_encontrado`,
`autenticacion`, `limite_alcanzado`, `saturado`, `timeout`, `error_temporal`,
`respuesta_malformada`, `respuesta_excesiva`, `fuente_error`.

`ProfileFetch` gana `error_code` (que además viaja en `to_dict()`).

### 4.2 Estado de los datos en un solo campo — `player_profile.py`

Nuevo `ProfileDataStatus`: `real_verificado` | `simulado` | `no_disponible`, y el
método `ProfileFetch.data_status(returns_real_data=...)`. Se deriva de los
**mismos dos hechos** que `is_real_data` (adaptador real **y** perfil obtenido),
así que **nunca puede contradecirlo**. Un adaptador real rechazado o que expira
devuelve `no_disponible`, jamás `real_verificado`.

### 4.3 Clasificación fina en el adaptador HTTP — `profile_source.py`

`HttpProfileSource.fetch` ahora asigna un código por caso: 400 →
`solicitud_invalida`; 404 → `no_encontrado`; 401/403 → `autenticacion`; 429 →
`limite_alcanzado`; 500/502/503/504 → `error_temporal`; otro → `fuente_error`;
timeout → `timeout`; otro fallo de red → `error_temporal`; JSON ilegible →
`respuesta_malformada`; sin URL/clave → `fuente_no_configurada`; sin región →
`region_requerida`.

Nuevo helper `_is_timeout()` (por nombre de clase, sin importar `httpx`, que es
opcional).

### 4.4 Tope de tamaño de respuesta — `profile_source.py`

`HttpProfileSource(max_response_bytes=512_000)` rechaza antes de parsear una
respuesta mayor que el tope, con `respuesta_excesiva`. 512 KB es holgado para un
perfil de unos pocos KB: una respuesta legítima nunca se trunca.

### 4.5 Caché con métricas honestas — `galaxy.py`

`ProfileCache` mantiene contadores (`hits`, `misses`, `stores`, `evictions`,
`expirations`, `hit_rate`) visibles en `describe()`. **Solo cuenta eventos de
caché**: jamás un UID, una región ni una clave. Sigue sin cachear errores ni
"no encontrado", y sigue sin poder marcar un dato de ejemplo como real.

### 4.6 Single-flight y concurrencia acotada — `galaxy.py`

`GalaxyService.fetch_profile` coalesce las consultas concurrentes a la misma
clave: la primera obtiene el dato, las demás esperan su resultado y lo reutilizan
(`cache.coalesced: true`). El líder publica el resultado **exacto** (incluido un
fallo no cacheable), así que un seguidor nunca repite la llamada al proveedor.
La petición al proveedor corre fuera de todo bloqueo y el registro de vuelos solo
se toca bajo `flights_lock`, así que no puede formarse un ciclo ni un proveedor
lento puede bloquear el registro.

`GalaxyService(max_concurrent_fetches=8)` limita las consultas simultáneas con un
`BoundedSemaphore`. Al agotarse los huecos, la llamada **falla en cerrado** con
`error_code=saturado` en vez de acumularse sin límite.

### 4.7 Contrato de API — `schemas.py` y `main.py`

`ProfileResponseOut` gana `error_code: str | None` y
`data_status: str = "no_disponible"`. `_profile_response` los rellena desde el
`ProfileFetch` y la capacidad de la fuente. Un helper `_validation_error_code`
traduce los códigos de `ValidationError` a `ProfileErrorCode` en los dos
endpoints (privado y público).

## 5. Pruebas

### 5.1 Suite completa

```
cd backend && python -m pytest
976 passed, 1 warning
```

(939 previas + 37 nuevas; **ninguna** prueba existente se modificó.)

### 5.2 Pruebas nuevas — `backend/tests/test_m32_profile_api_core.py`

37 pruebas en seis bloques:

1. **Códigos de error** — 401/403→`autenticacion`, 429→`limite_alcanzado`,
   500/503→`error_temporal`, 400→`solicitud_invalida`, 418→`fuente_error`,
   timeout→`timeout`, fallo de conexión→`error_temporal`, JSON roto→
   `respuesta_malformada`, 404→`no_encontrado`, sin configurar→
   `fuente_no_configurada` (y **no** `no_encontrado`), respuesta enorme→
   `respuesta_excesiva`, UID/región inválidos→`uid_invalido`/`region_invalida`.
2. **`data_status`** — real→`real_verificado`; ejemplo→`simulado`; rechazo→
   `no_disponible`; y una propiedad que comprueba que nunca contradice a
   `is_real_data`.
3. **Honestidad de la caché** — no cachea errores ni "no encontrado"; caduca;
   contadores correctos; y `describe()` **no contiene** el UID ni la región.
4. **Single-flight** — 5 hilos concurrentes sobre clave fría → **una** llamada
   al proveedor; los que coalescen van marcados; con caché caliente no se llama
   al proveedor; y un **fallo no cacheable** del líder también se comparte (una
   llamada, no cuatro).
5. **Tope de concurrencia** — con el único hueco ocupado, una clave distinta
   devuelve `saturado` **sin** tocar al proveedor; se expone por la API; y el
   hueco se libera tras un fallo.
6. **`describe()`** — reporta caché y concurrencia sin filtrar la clave.

Todo se ejecuta contra el servicio real y la app FastAPI real; lo único
sustituido es el socket del proveedor (`httpx.MockTransport`), con cargas
**sintéticas**.

### 5.3 Evidencia de ejecución real

Arranqué el backend de verdad y consulté la API en vivo:

```
uvicorn app.main:app --host 127.0.0.1 --port 8899
GET  /                  -> 200
GET  /consulta          -> 200
POST /api/public/profile {"uid":"100000001","region":"BR"}
     status=completa  error_code=None  data_status=simulado
     region_status=declarada  cache.hit=False -> True en la 2ª
POST /api/public/profile {"uid":"abc","region":"BR"}
     status=error  error_code=uid_invalido  data_status=no_disponible
POST /api/public/profile {"uid":"100000001","region":"XX"}
     status=error  error_code=region_invalida
POST /api/public/profile {"uid":"100000001"}
     status=completa  region_status=ambigua  (el resolutor no inventa región)
```

La caché devolvió `hit: True` en la segunda consulta idéntica y
`data_status: simulado` en ambas: un dato de ejemplo cacheado **sigue** siendo de
ejemplo.

## 6. Invariantes de seguridad (verificados tras los cambios)

```
dry_run            = True
active_provider    = simulated
profile_source     = offline-sample
profile_api_key    = ''
profile_api_base_url = ''
```

- El envío real sigue **desactivado** (`dry_run=True`, proveedor `simulado`).
- La API de perfil es de **solo lectura** y no toca ningún proveedor de envío.
- Ningún secreto entra en una respuesta pública (la prueba de fuga de la misión
  27 sigue verde).
- La app Android no se toca en esta misión.

## 7. Limitaciones y tareas pendientes

1. **Sigue sin haber proveedor real.** La fuente activa es `offline-sample`. Los
   códigos de error nuevos están probados contra el contrato documentado y contra
   respuestas simuladas, no contra un proveedor real (no existe uno autorizado).
2. **El *single-flight* es por proceso.** Con varios workers, dos procesos pueden
   aún hacer dos llamadas para la misma clave fría. Un bloqueo distribuido
   requeriría la base de datos; queda fuera de esta misión.
3. **El tope de concurrencia es por proceso** (8 por defecto, ajustable). No es
   un límite global.
4. **`error_code` y `data_status` son campos nuevos**: cualquier cliente antiguo
   que asuma un conjunto fijo de claves debe actualizarse (los campos son
   aditivos, así que un cliente que ignore claves desconocidas no se rompe).
5. **La caché sigue siendo en memoria**: se pierde al reiniciar y no se comparte
   entre workers.

## 8. Hash SHA-256 de los archivos finales

```
edc1c3e3b5dcdced53fe906b4f504748841fc56302764e3ebec1e75c28f80456  backend/app/player_profile.py
c5993a564e40793f70e6bc0d0ce6e16d25647f11e57bec4c8ac2ecd37df398b2  backend/app/profile_source.py
eaf1ae476cf59e683c8d77cfe7622ac14e2e4bfeb491dc5a32c287c4fb6022ef  backend/app/galaxy.py
9da7eb9570b0b3d56c6ecf59a00e405a75ce26e4f171bf42db712a56efa6bb61  backend/app/schemas.py
63b72f0e9601edd65e1b2b8dfc7d998c317075b39d5b8c59b85490ef932527d2  backend/app/main.py
19cb0ec6bc612f1dc11ccb256ba361f8a76cc8ab4a80a346f8dce627e6c3200e  backend/tests/test_m32_profile_api_core.py
```

## 9. Restricciones respetadas

- Rama `feature/galaxy-profile-intelligence`; **sin** commit, push, merge ni
  despliegue.
- Sin cambios de configuración ni de base de datos más allá de lo autorizado.
- `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` intactos.
- Sin contraseñas, tokens ni claves en el código ni en la API.
- Un solo entregable escrito: este documento.

## 10. Recomendación técnica

El núcleo de la API de perfiles queda **listo para una fuente real**: ya
distingue con precisión cada desenlace y coalesce el trabajo duplicado. El
siguiente paso de mayor valor **no** es más código de esta capa, sino conseguir
una **fuente de perfil de solo lectura autorizada** (ver
`docs/MISSION30_FREE_PROFILE_API_DISCOVERY.md`, candidato GamesKinbo) y
configurarla como `LIKES999_PROFILE_SOURCE=remote-http` con su URL y clave en el
backend. Con eso, los códigos de error y `data_status` aquí añadidos pasarían de
estar probados contra un contrato a estar observados contra un servicio real, que
es exactamente lo que hoy no podemos afirmar.

**El envío real de likes sigue sin vía legítima y sigue desactivado.** Nada en
esta misión cambia eso.
