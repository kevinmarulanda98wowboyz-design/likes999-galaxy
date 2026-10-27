# Resultados de pruebas y evidencias

**Fecha de ejecución:** 2026-10-27
**Versión:** backend 0.4.0 · APK 0.4.0 (versionCode 4)
**Entorno:** Debian 13 (trixie), Python 3.13.15, OpenJDK 21.0.12, Android SDK
platform 35 / build-tools 35.0.0, Gradle 8.11.1, Docker 29.9.2.

> **MISIÓN 4 (portal público + panel administrativo).** Se añadió el portal de
> participantes y se reescribió el panel administrativo. **643 pruebas pasan**
> (592 previas + 51 nuevas) y el smoke test cubre **63 comprobaciones** contra
> un servidor real. Se corrigió un **XSS almacenado** confirmado en el panel
> anterior. El envío real sigue **desactivado**. Ver `docs/MISION-4-PORTAL-ADMIN.md`.

> **FASE GALAXY CORE (follower lab + verificacion + gateway).** Se añadieron
> tres módulos: registro de seguidores voluntarios, motor de verificación con
> procedencia de observaciones, y gateway de proveedores con capacidades
> explícitas. **459 pruebas pasan** (369 previas + 90 nuevas) y el smoke test
> cubre 74 comprobaciones. El envío real sigue **desactivado**. Ver §9 al final.

**Resumen (Fase 4):** 232 pruebas de backend, 27/27 comprobaciones de smoke,
35 pruebas de Android, 16 casos de la matriz del resolutor y 8 comprobaciones de
arranque Docker. Todas en verde.

> **Fase 4 (interfaz de chat + regresión del bloqueo).** Se añadió el módulo
> puro de comandos de WhatsApp (`/like UID`), su endpoint de simulación y
> pruebas de regresión que demuestran que **`LIKES999_DRY_RUN=false` no
> desbloquea el envío**. El envío real sigue **desactivado**. Ver §8.

> **Fase 3 (validación + preparación de integración).** Se añadió la puerta de
> integración *fail-closed* (`dispatch_allowed`), el adaptador plantilla
> deshabilitado y la matriz reproducible del resolutor. Ver §7.

---

## 1. Pruebas automatizadas del backend

Comando:

```bash
cd backend && python -m pytest
```

Resultado:

```
232 passed, 1 warning in 7.51s
```

Cobertura por área (archivos en `backend/tests/`):

| Archivo | Qué verifica |
|---|---|
| `test_validation.py` | UID (dígitos, longitud, cero iniciales, rechazo de credenciales), región (allowlist), cantidad, y redacción de secretos en JSON y texto. |
| `test_service.py` | Semántica de estados, deduplicación, límites por UID/IP/global, persistencia en SQLite tras reinicio, cadena de auditoría, no almacenamiento de credenciales. |
| `test_api.py` | Endpoints HTTP reales (health, providers, requests, events, metrics, admin, **resolve**) con TestClient. |
| `test_security.py` | Clave API obligatoria, cabeceras `X-API-Key` y `Bearer`, hash HMAC-SHA256 con pepper, roles `viewer`/`operator`/`admin` (401 sin credenciales, 403 con rol insuficiente), HTTP Basic del panel y rechazo de arranque inseguro en `production`. |
| `test_profile_resolution.py` | **Fase 2.** Mapa de regiones (incluida la marca `INFERRED_REGIONS` para SAC)/clústeres, estados del resolutor (`resuelta`/`ambigua`/`no_encontrado`/`uid_invalido`/`indeterminada`), ambigüedad del clúster US, resolutor remoto deshabilitado por defecto, errores de red/HTTP y selección segura del resolutor activo. **Fase 3:** un clúster desconocido es `indeterminada` (no `ambigua`) y la invariante "`ambigua` siempre trae candidatas". |
| `test_resolve_integration.py` | **Fase 2.** Seam resolución → envío: una región resuelta fuera de la allowlist se rechaza honestamente; las regiones LATAM nunca son resolubles de forma concluyente; el resolutor no crea filas. |
| `test_provider_integration.py` | **Fase 3.** Puerta `dispatch_allowed` (simulado permitido; real no autorizado rechazado; autorizado sin referencia rechazado; autorizado con referencia permitido), rechazos de `register` (contraseña del jugador, autorización sin referencia), plantilla fuera del registro por defecto, rechazo `proveedor_no_autorizado` con `dry_run=false`, dry-run sin red, y el adaptador plantilla contra un cliente falso (2xx→`aceptado`, 429→`rechazado`, 401→`error`, sin fuga de la clave). |
| `test_phase4_regression.py` | **Fase 4.** El bloqueo no se puede configurar para que desaparezca: `dry_run=false` sigue rechazando a un adaptador real no autorizado (y demuestra que **nunca se invoca**, con un contador de llamadas); autodeclararse autorizado sin referencia no sirve; ningún adaptador real entra en el registro por defecto; y una afirmación de éxito del proveedor nunca produce `confirmado` sin delta medido. |
| `test_whatsapp.py` | **Fase 4.** Análisis de `/like UID`: UID normalizado, región explícita, ayuda, mensajes vacíos/desconocidos/inválidos/largos, y **nunca** se acepta un argumento tipo contraseña. Planificación: la región ambigua deja `region=null` y lista candidatas. Respuesta: siempre dice que no se envió nada, y la palabra "confirmado" no aparece. |
| `test_whatsapp_integration.py` | **Fase 4.** El endpoint `/api/whatsapp/simulate` exige autenticación, devuelve `would_dispatch=false` y **no crea ninguna fila** en `like_requests`. |

La advertencia es de Starlette (`httpx` deprecado en `TestClient`); no afecta al
resultado.

### Invariante central verificada

| Prueba | Resultado |
|---|---|
| Dry-run nunca produce `confirmado` | OK |
| Aceptado con delta medido produce `confirmado` | OK |
| Proveedor dice "success" pero el contador no cambia → `no_confirmado` | OK |
| Entrega parcial reporta el delta real (7, no 100) | OK |
| Contador ilegible → `no_confirmado` / `no_verificable` | OK |
| Timeout / error 5xx / cuota 429 → `fallido` | OK |
| Payload con `api_key`/`password` se guarda redactado | OK |

---

## 2. Arranque real del backend (uvicorn) — smoke test con autenticación

Comando (autodetecta el virtualenv):

```bash
bash backend/scripts/smoke.sh
```

Resultado: **27/27 comprobaciones OK** (`SMOKE OK`).

```
1) /health (publico)
  ok   status ok
  ok   dry_run true
  ok   dsn oculto
2) Endpoints de datos exigen autenticacion
  ok   metrics sin clave = 401
  ok   requests sin clave = 401
  ok   clients sin clave = 401
  ok   admin sin clave = 401
  ok   clave invalida = 401
3) POST /api/requests (dry-run, autenticado)
  ok   aceptado
  ok   estado simulado
  ok   no confirmado
4) Validaciones
  ok   UID invalido
  ok   region no soportada
5) Panel admin con credenciales
  ok   admin autenticado = 200
  ok   admin mala clave = 401
6) Gestion de clientes (admin)
  ok   crear cliente = 201
  ok   listar clientes = 200
7) POST /api/resolve (solo UID, solo lectura)
  ok   resolve sin clave = 401
  ok   perfil resuelto
  ok   region unica = IND
  ok   perfil ambiguo no fija region
  ok   perfil ambiguo reporta estado
  ok   UID invalido en resolve
  ok   UID desconocido
8) Proveedores: el envio real esta desactivado
  ok   solo simulated registrado
  ok   simulated no tiene efectos reales
  ok   ningun proveedor autorizado
SMOKE OK
```

`GET /health` (público, sin credenciales):

```json
{
  "status": "ok",
  "app": "LIKES 999",
  "version": "0.3.0",
  "provider": "simulated",
  "dry_run": true,
  "database": "<oculto>"
}
```

`POST /api/requests` (dry-run, autenticado):

```json
{
  "accepted": true,
  "request": {
    "id": 1, "uid": "123456789", "region": "BR",
    "status": "simulado", "provider": "simulated",
    "requested_amount": 50, "likes_before": null, "likes_after": null,
    "likes_added": null, "is_confirmed": false, "latency_ms": 5
  }
}
```

Rechazos comprobados por HTTP:

| Caso | Respuesta |
|---|---|
| Sin clave API | `401` |
| Clave API inválida | `401` |
| Rol `viewer` creando solicitud | `403` |
| Segunda solicitud idéntica | `accepted=false`, `duplicado_en_espera` |
| UID `"abc"` | `accepted=false`, `uid_invalido` |
| Región `"ZZ"` | `accepted=false`, `region_no_soportada` |

### Resolución de perfil por UID (Fase 2)

`POST /api/resolve` con solo el UID. Respuesta de un perfil concluyente:

```json
{
  "resolved": true,
  "profile": {
    "uid": "200000002", "status": "resuelta", "nickname": "IndiaPlayer",
    "region": "IND", "likes": 555, "source": "offline-catalog:1.0.0",
    "candidate_regions": ["IND"],
    "detail": "Perfil encontrado en el cluster 'ind'.",
    "likes_verified": true, "resolver": "offline-catalog"
  }
}
```

Respuesta de un perfil ambiguo (clúster de las Américas) — **la región queda en
`null` a propósito**:

```json
{
  "resolved": false,
  "profile": {
    "uid": "100000001", "status": "ambigua", "nickname": "JugadorBR",
    "region": null, "likes": 1234, "source": "offline-catalog:1.0.0",
    "candidate_regions": ["BR", "LATAM", "NA", "SAC", "US"],
    "detail": "El perfil esta en el cluster 'us', que agrupa varias regiones (...). No se puede fijar una sola sin que la aporte el usuario.",
    "likes_verified": true, "resolver": "offline-catalog"
  }
}
```

| Entrada | `status` | `region` |
|---|---|---|
| `200000002` | `resuelta` | `IND` |
| `100000001` | `ambigua` | `null` (+ 5 candidatas) |
| `abc` | `uid_invalido` | `null` |
| `999999999` | `no_encontrado` | `null` |
| sin clave API | `401` | — |

Cadena de auditoría de la solicitud 1 (`GET /api/requests/1/events`):

```
solicitado -> solicitado   "Solicitud validada y aceptada."
solicitado -> simulado     "Modo simulacion: no se envio nada."
```

Métricas (`GET /api/metrics`): `total_requests=4`, `by_status={rechazado:3,
simulado:1}`, `confirmed_requests=0`.

Panel `/admin`: renderiza el HTML con la marca KEVIN999, el aviso de modo
simulación y la advertencia de que nada se muestra como confirmado sin
evidencia.

---

## 3. Persistencia en SQLite

Prueba `test_request_survives_reload`: se crea una solicitud, se rebinda el
motor a la misma ruta de archivo (simulando un proceso nuevo) y se relee la
fila con sus campos (`uid`, `status`, `likes_added`) intactos. **OK.**

---

## 4. Despliegue en Docker

Script reproducible: `docker/verify-startup.sh` (construye la imagen y ejecuta
las tres comprobaciones).

```bash
bash docker/verify-startup.sh
# DOCKER VERIFY OK
```

| Comprobación | Resultado |
|---|---|
| Imagen construida | OK |
| Arranque normal (dry-run): `/health` responde | OK |
| `dry_run=true` y DSN oculto en `/health` | OK |
| Sin clave API → `401`; con clave → `200` | OK |
| `LIKES999_ENV=production` sin secretos → el contenedor **termina** (`exited`) | OK |
| El log explica el rechazo (`Configuracion insegura: ...`) | OK |
| `LIKES999_ENV=production` con secretos válidos → arranca y responde | OK |

Evidencia del rechazo (extracto del log):

```
Configuracion insegura: LIKES999_API_KEY_PEPPER es obligatorio en produccion: sin el,
un volcado de la base de datos expondria las claves API. | Define
LIKES999_ADMIN_PASSWORD_HASH (preferido) o LIKES999_ADMIN_PASSWORD: el panel de
administracion no puede quedar sin credenciales en produccion.
RuntimeError: Configuracion insegura para el entorno: ...
```

Código de salida del contenedor rechazado: **3**.

El contenedor arranca como usuario no root (`appuser`, uid 10001) y persiste la
base de datos en el volumen `/data`. El compose publica el puerto solo en
`127.0.0.1`.

> **Salvedad del entorno de pruebas.** En este contenedor de desarrollo el
> usuario no pertenece al grupo `docker`, así que la verificación se ejecutó con
> `sudo bash docker/verify-startup.sh`. En una máquina normal, el usuario del
> grupo `docker` lo ejecuta sin `sudo`. No es una limitación del proyecto.

---

## 5. App Android

### Compilación del APK de depuración

```bash
cd android && ./gradlew :app:assembleDebug
```

Resultado:

```
BUILD SUCCESSFUL in 3m 1s
37 actionable tasks: 37 executed
```

Artefacto:

```
android/app/build/outputs/apk/debug/app-debug.apk   (18.1 MB)
```

Verificación con `aapt2 dump badging`:

```
package: name='com.kevin999.likes' versionCode='4' versionName='0.4.0'
compileSdkVersion='35'
minSdkVersion:'24'
targetSdkVersion:'35'
uses-permission: android.permission.INTERNET
uses-permission: android.permission.ACCESS_NETWORK_STATE
```

SHA-256 del APK (v0.4.0):
`3917eeb98d7ef9d51a4a9544eff95ab8fc54b56d9889cf49905d30cfa74b65fe`
(reproducible con `bash scripts/hash-artifacts.sh`).

### Pruebas unitarias Android

```bash
cd android && ./gradlew :app:testDebugUnitTest
```

Resultado: **35 pruebas, 0 fallos, 0 errores** (`BUILD SUCCESSFUL`).

| Clase | Pruebas | Qué verifica |
|---|---|---|
| `ApiKeyHandlingTest` | 18 | Validación del formato (`k999_<prefijo>_<secreto>`): clave válida, vacía, prefijo incorrecto, partes insuficientes, secreto corto. El mensaje de error y el `mask` nunca exponen la clave. Almacén: ida y vuelta, borrado, recorte de espacios, guardar en blanco limpia. ViewModel: arranca sin clave, rechaza clave inválida sin guardarla, la clave en claro nunca entra en el estado de UI, y un envío sin clave se bloquea antes de tocar la red. |
| `ApiAuthHttpTest` | 7 | Contra un `MockWebServer` real: la clave se envía como cabecera `X-API-Key`, se omite si no hay clave, `401`→`Unauthorized`, `403`→`Forbidden`, el mensaje de error nunca repite la clave, `500`→`NetworkError` con el código. |
| `LikesRepositoryTest` | 10 | Dry-run aceptado no confirmado; rechazo del backend propagado; fallo de red nunca clasificado como éxito; solicitud confirmada expone antes/después y delta. **Fase 2:** un perfil resuelto lleva una región única; un perfil ambiguo deja `region = null` y expone candidatas; un fallo de resolución se propaga como fallo, nunca como perfil. **Fase 3:** el proveedor simulado nunca se reporta como autorizado; las banderas de autorización sobreviven a la deserialización del JSON del backend; un campo desconocido de un backend más nuevo no rompe la app. |

> **Bug real encontrado y corregido en esta fase.** `ApiAuthHttpTest` se colgaba
> de forma indefinida. Un volcado de hilos mostró el bloqueo en
> `MockWebServer.takeRequest()`: la prueba usaba `runTest`, cuyo reloj virtual no
> espera la E/S de red real. Se corrigió usando `runBlocking` con timeouts
> explícitos, el patrón correcto para MockWebServer.
>
> Al arreglarlo apareció un **segundo bug de producción**: `LikesApi` construía
> Moshi sin `KotlinJsonAdapterFactory`, así que **toda** petición fallaba con
> `Unable to create @Body converter`. El proyecto no usa KSP, de modo que el
> adaptador de reflexión debe registrarse explícitamente. Sin esta corrección la
> app no habría podido hablar con el backend nunca.

### Escaneo de secretos en el APK

Se descomprimió el APK y se buscaron cadenas con el prefijo de clave
(`k999_`), además de patrones `apiKey=`, `password=`, `secret=`. Resultado: **sin
coincidencias**. La clave API no está incrustada; la introduce el operador en
tiempo de ejecución y se guarda cifrada con `EncryptedSharedPreferences`
(respaldo en el Android Keystore). El interceptor de logging usa nivel `BASIC`:
registra método y URL, nunca cabeceras ni cuerpos.

---

## 6. Resumen de la matriz de pruebas

| Proveedor | Versión | Endpoint | Región | UID | HTTP | Likes antes→después | Confirmado | ms |
|---|---|---|---|---|---|---|---|---|
| simulated | 1.0.0 | `POST /api/requests` (dry-run) | BR | 123456789 | — | n/a | No (`simulado`) | 5 |
| simulated | 1.0.0 | `POST /api/requests` (dry-run) | SAC | 777888999 | — | n/a | No (`simulado`) | 5 |
| simulated | 1.0.0 | interno (test) | BR | 123456789 | 200 | 100→130 | Sí (`confirmado`) | — |
| simulated | 1.0.0 | interno (`no_change`) | BR | 123456789 | 200 | X→X | No (`no_confirmado`) | — |
| — | — | proveedor real | — | — | — | — | **No existe proveedor autorizado** | — |

> La fila "proveedor real" está vacía a propósito: no se realizaron pruebas de
> envío real porque no hay un proveedor autorizado (ver `docs/RESEARCH.md` §8).

---

## 7. Fase 3: matriz del resolutor y puerta de integración

### 7.1 Matriz reproducible del resolutor (`/api/resolve`)

Comando:

```bash
python backend/scripts/resolve-matrix.py
```

Resultado: **16 casos**, evidencia en `docs/evidence/resolve-matrix.json` y
`docs/evidence/resolve-matrix.md`. El script levanta el backend real (uvicorn) y
un **servicio de perfil simulado local** (stdlib, sin red externa), y ejercita
todos los estados del resolutor en modo solo lectura.

| Caso | Resolutor | HTTP | Estado | Región |
|---|---|---|---|---|
| perfil válido (región única) | offline-catalog | 200 | `resuelta` | IND |
| perfil ambiguo (clúster US) | offline-catalog | 200 | `ambigua` | `null` + candidatas |
| UID inexistente | offline-catalog | 200 | `no_encontrado` | `null` |
| UID inválido | offline-catalog | 200 | `uid_invalido` | `null` |
| región explícita del operador | — | — | `no_aplica` | BR (humano) |
| remoto: región única | remote-http | 200 | `resuelta` | IND |
| remoto: clúster ambiguo | remote-http | 200 | `ambigua` | `null` |
| remoto: clúster desconocido | remote-http | 200 | `indeterminada` | `null` |
| remoto: perfil inexistente | remote-http | 200 | `no_encontrado` | `null` |
| remoto: error del servicio (500) | remote-http | 200 | `indeterminada` | `null` |
| remoto: JSON inválido | remote-http | 200 | `indeterminada` | `null` |
| remoto: timeout | remote-http | 200 | `indeterminada` | `null` |
| remoto: servicio no disponible | remote-http | 200 | `indeterminada` | `null` |
| remoto: sin credencial | remote-http | 200 | `indeterminada` | `null` |
| remoto: sin credencial (red) | remote-http | — | `sin_llamada_de_red` | — |
| resolutor mal configurado | offline-catalog (fallback) | 200 | `resuelta` | IND |

Casos exigidos por el encargo y su cobertura:

| Caso exigido | Cubierto por |
|---|---|
| UID válido | perfil válido (offline) / remoto: región única |
| Perfil inexistente | UID inexistente / remoto: perfil inexistente |
| Timeout | remoto: timeout (servicio lento + timeout=1 s) |
| Proveedor de consulta no disponible | remoto: servicio no disponible (conexión rechazada) |
| Región ambigua | perfil ambiguo / remoto: clúster ambiguo |
| Región seleccionada explícitamente | región explícita del operador (`no_aplica`) |

> **Resolver un perfil no es enviar likes.** Ninguna fila de esta matriz toca el
> pipeline de envío; todas son `POST /api/resolve`. El backend corrió con
> `LIKES999_DRY_RUN=true` y no se usó ningún UID real: los perfiles provienen del
> catálogo offline o del servicio simulado local.

### 7.2 Puerta de integración (`dispatch_allowed`)

Comprobado por pruebas (`test_provider_integration.py`, 18 pruebas) y por el
bloque 8 del smoke:

| Escenario | Resultado |
|---|---|
| Adaptador simulado (sin efectos reales) | permitido |
| Adaptador real **no autorizado**, `dry_run=false` | **rechazado** (`proveedor_no_autorizado`) |
| Adaptador `authorized=true` **sin referencia** | **rechazado** en el registro |
| Adaptador `authorized=true` con referencia | permitido por la puerta |
| Adaptador que pide contraseña del jugador | **rechazado** en el registro |
| Plantilla en el registro por defecto | **no está** (solo `simulated`) |

### 7.3 Lo que sigue sin poder probarse

- **Envío real:** imposible. No existe proveedor autorizado; el candidato
  "LegacyC7" no expone API (`docs/LEGACYC7-RESEARCH.md`).
- **Antes/después con datos reales:** requiere un proveedor con lectura de
  contador, que hoy no existe. La ruta está implementada y probada con el
  adaptador simulado, no con datos reales.

---

## 8. Fase 4: interfaz de chat y regresión del bloqueo

### 8.1 Suites nuevas

| Suite | Pruebas | Qué fija |
|---|---|---|
| `tests/test_phase4_regression.py` | 9 | El bloqueo de envíos no se puede configurar para que desaparezca. |
| `tests/test_whatsapp.py` | 31 | Análisis, planificación y respuesta del comando `/like UID`. |
| `tests/test_whatsapp_integration.py` | 6 | El endpoint de simulación no tiene efectos secundarios. |

Total backend tras la Fase 4: **232 pruebas, 0 fallos**.

```bash
cd backend && ../.venv/bin/python -m pytest
# 232 passed, 1 warning in 7.51s
```

### 8.2 La regresión que importa: `dry_run=false` no desbloquea nada

`test_phase4_regression.py` ataca la puerta desde todos los ángulos:

| Escenario | Resultado esperado | Verificado |
|---|---|---|
| `dry_run=false` + adaptador real no autorizado | rechazado, **adaptador nunca invocado** | Sí |
| Adaptador que se autodeclara autorizado sin referencia | rechazado | Sí |
| Adaptador real en el registro por defecto | **imposible** | Sí |
| Adaptador que pide contraseña del jugador | rechazado en el registro | Sí |
| Proveedor que dice "success" y el contador no cambia | `no_confirmado`, `is_confirmed=false` | Sí |
| Contador ilegible | `no_confirmado`, `no_verificable` | Sí |

El caso clave usa un adaptador que **cuenta sus propias invocaciones**. Si la
puerta fallara, el contador sería mayor que cero y la prueba fallaría de forma
inequívoca. Con la puerta funcionando, el valor es exactamente `0`.

### 8.3 Interfaz `/like UID`

El módulo `backend/app/whatsapp.py` es puro (sin red, sin base de datos). Lo
comprobado:

- `/like 123456789` → plan con UID normalizado y `region_status: falta`.
- `/like 123456789 BR` → `region_status: seleccionada`.
- `/like abc`, `/like`, `/like 1 2 3`, mensaje de 500 caracteres → rechazado con
  motivo, sin excepción.
- Un resolutor **ambiguo** deja `region = null` y lista candidatas: el bot pide
  al operador que elija, **nunca** asume una región.
- La respuesta incluye siempre "Nada fue enviado ni cobrado" mientras el envío
  esté desactivado, y "sin verificar" en el caso (futuro) de envío.
- La palabra "confirmado" **no aparece** en ninguna respuesta del bot.

### 8.4 Endpoint de simulación

```bash
curl -s -X POST http://127.0.0.1:8000/api/whatsapp/simulate \
  -H "X-API-Key: <viewer>" -H "Content-Type: application/json" \
  -d '{"message":"/like 123456789 BR"}'
```

Comprobado: exige autenticación (401 sin clave); devuelve `would_dispatch:
false`; y **no crea ninguna fila** en `like_requests` (aserción sobre la base de
datos, no una suposición).

### 8.5 App Android (0.4.0)

```bash
cd android && ./gradlew --offline assembleDebug testDebugUnitTest
```

Resultado: **BUILD SUCCESSFUL**; **35 pruebas, 0 fallos, 0 errores**.

Escaneo de secretos del APK 0.4.0 (inspección de las 122 entradas del ZIP):

| Patrón | Archivos con coincidencia | Interpretación |
|---|---|---|
| `apiKey=` | 0 | — |
| `password=` | 0 | — |
| `secret=` | 0 | — |
| `k999_` | 2 | **Solo texto de formato**: el mensaje de validación (`Debe empezar por "k999_"`) y la etiqueta de UI (`Clave de API (k999_...)`). Ninguna clave real. |
| `X-API-Key` | 1 | Nombre de la cabecera HTTP. No es un secreto. |

Conclusión: **no hay ninguna credencial incrustada**. Las coincidencias son
cadenas de formato y nombres de cabecera, no valores. La clave la introduce el
operador en tiempo de ejecución y se guarda cifrada con
`EncryptedSharedPreferences` (respaldo en el Android Keystore).

### 8.6 Docker

`docker/verify-startup.sh`: **8/8 comprobaciones OK** (arranque en modo prueba,
rechazo en producción sin secretos, arranque en producción con secretos).
Requiere `sudo` en este entorno; es una limitación del sandbox, no del proyecto.

### 8.7 Lo que la Fase 4 **no** demuestra

- **No** se ha enviado ningún like real. Sigue sin haber proveedor autorizado.
- **No** se ha instalado el APK en un teléfono físico (no hay ninguno conectado
  a este entorno). El procedimiento está documentado en
  `docs/ANDROID-DEVICE-TESTING.md` y marcado como *pendiente de verificar en
  dispositivo*.
- **No** se ha conectado un bot real de WhatsApp. Solo se probó su lógica de
  decisión y su endpoint de simulación.
- **No** se ha probado ningún UID de terceros: solo sintéticos.

---

## 9. Fase GALAXY CORE — resultados

**Fecha:** 2026-10-27. Ejecutado sobre el código de esta fase.

### 9.1 Suite completa

```
$ cd backend && ../.venv/bin/python -m pytest -p no:warnings
459 passed in 19.61s
```

| Suite | Resultado |
|---|---|
| Pruebas totales | **459 passed** |
| Nuevas en esta fase | **90** |
| Preexistentes | **369** (todas siguen pasando) |
| Fallos preexistentes | **0** |

### 9.2 Pruebas nuevas por archivo

| Archivo | Pruebas | Módulo |
|---|---|---|
| `test_acceptance_scenarios.py` | 30 | Los 20 escenarios obligatorios |
| `test_gateway.py` | 22 | Provider Gateway |
| `test_followers.py` | 22 | Follower Lab |
| `test_verification.py` | 16 | Verification Engine |

### 9.3 Los 20 escenarios obligatorios

Todos en `tests/test_acceptance_scenarios.py`, numerados según la misión.

| # | Escenario | Prueba | Qué comprueba |
|---|---|---|---|
| 1 | UID inválido | `test_scenario_01_invalid_uid` | `accepted=false`, `uid_invalido`, estado `rechazado` |
| 2 | Región ambigua | `test_scenario_02_ambiguous_region_returns_candidates_not_a_guess` | `region=None`, varias candidatas, sin adivinar |
| 2b | Región no admitida | `test_scenario_02b_unsupported_region_code_is_rejected` | `region_no_soportada` |
| 3 | Perfil inexistente | `test_scenario_03_unknown_uid_is_not_found_not_invented` | `no_encontrado`, sin datos inventados |
| 4 | Fuente no disponible | `test_scenario_04_*` | `no_confirmado`; `no_verificable` |
| 5 | Datos obsoletos | `test_scenario_05_stale_observation_blocks_confirmation` | Observación vieja → no confirma |
| 6 | Contrato incompleto | `test_scenario_06_provider_declaring_no_capabilities_is_refused` | Sin capacidades → todo denegado |
| 7 | Región no admitida (proveedor) | `test_scenario_07_provider_region_mismatch_is_refused` | `US` denegado si solo declara `BR` |
| 8 | Proveedor real sin autorización | `test_scenario_08_*` | `dispatch_allowed=False`; pipeline rechaza |
| 9 | Autorización sin referencia | `test_scenario_09_authorization_without_reference_is_blocked` | `False`, motivo «referencia» |
| 10 | Proveedor que pide contraseña | `test_scenario_10_password_demanding_provider_is_rejected_at_registration` | `proveedor_prohibido` |
| 11 | HTTP 200 sin entrega verificada | `test_scenario_11_http_200_does_not_confirm` | `http_status=200` y aun así `no_confirmado` |
| 12 | Incremento calculado por el proveedor | `test_scenario_12_*` | `confirmed=False`, `inconcluso` |
| 13 | Solicitud duplicada | `test_scenario_13_*` | Cooldown; observación duplicada → 409 |
| 14 | Timeout con resultado desconocido | `test_scenario_14_timeout_marks_the_request_failed_not_confirmed` | `fallido`, no confirmado |
| 15 | Reintento potencialmente duplicado | `test_scenario_15_uncertain_error_is_never_auto_retried` | `INCIERTO` → nunca reintenta |
| 16 | Precio no publicado | `test_scenario_16_*` | `known=False` |
| 17 | Cuota insuficiente | `test_scenario_17_*` | `fallido`; límite diario por UID |
| 18 | Retirada del consentimiento | `test_scenario_18_*` | Borrado real, `404`, fuera de listados |
| 19 | Fallo de persistencia | `test_scenario_19_persistence_failure_does_not_confirm` | La excepción se propaga; nada se declara exitoso |
| 20 | Saltarse fail-closed | `test_scenario_20_*` | Dry-run off + no autorizado → rechazado |

### 9.4 Prueba explícita: ninguna ruta de error habilita el envío real

```python
# test_scenario_20_dry_run_off_with_unauthorized_provider_cannot_dispatch
set_setting("dry_run", False)          # se apaga la simulacion
register(TemplateLikeProvider())       # proveedor con efectos reales
result = submit_request(...)
assert result.accepted is False
assert result.request.status == "rechazado"

# test_scenario_20b_default_configuration_still_has_no_real_provider
assert [p.key for p in list_providers()] == ["simulated"]
assert all(p.performs_real_side_effects is False for p in list_providers())
```

### 9.5 Smoke test

```
$ bash scripts/smoke.sh
74 comprobaciones, todas ok
SMOKE OK
```

Secciones nuevas: 12) Follower Lab, 13) Verification Engine, 14) Provider
Gateway. Cada módulo de solo lectura se verifica comparando `total_requests`
antes y después: ninguno crea solicitudes.

Ejecutado **3 veces seguidas** para confirmar repetibilidad. La primera versión
usaba un puerto fijo y fallaba si quedaba un servidor huérfano; ahora el script
pide un puerto libre al sistema operativo.

### 9.6 Seguridad

```
$ pip-audit -r requirements.txt
No known vulnerabilities found

$ bandit -r app
Total lines of code: 6238
Low: 1   Medium: 0   High: 0
```

El hallazgo B311 (`simulated.py:25`) es intencional: `random` determinista para
contadores reproducibles. Detalle en `docs/SECURITY-REVIEW.md`.

### 9.7 Lo que la Fase GALAXY **no** demuestra

- **No** se ha enviado ningún like real. Sigue sin haber proveedor autorizado.
- **No** existe una fuente real de verificación: el motor está probado con
  observaciones inyectadas. Su entrada real no existe todavía.
- **No** se ha modificado el APK ni probado en dispositivo en esta fase.
- **No** hay pruebas de carga ni de concurrencia.
- **No** se ha validado ningún UID real: `validation_state` queda en `pendiente`
  porque no hay fuente autorizada que valide.

---

## 10. MISIÓN 2 — Auditoría integral (2026-10-27)

**Resultado:** **529 pruebas en verde** (459 previas + 70 nuevas) y **SMOKE OK**.

### 10.1 Suites nuevas

| Archivo | Pruebas | Propósito |
|---|---|---|
| `tests/test_audit_regressions.py` | 15 | Una prueba por defecto corregido (D1–D6) |
| `tests/test_e2e_flows.py` | 38 | Los 15 flujos end-to-end A–O por HTTP real |
| `tests/test_security_phase3.py` | 17 | Seguridad dinámica: secretos, auth, inyección |

### 10.2 Defectos corregidos

Ocho defectos encontrados con sondeos reproducibles y corregidos. El más grave
(D1) permitía que un proveedor se "confirmara a sí mismo": el pipeline leía el
contador del mismo adaptador que despachaba y no consultaba `can_confirm` del
gateway. Detalle completo, evidencia antes/después y código en
`docs/MISION-2-AUDIT.md`.

| Id | Gravedad | Resumen |
|---|---|---|
| D1 | **Crítico** | Confirmación sin verificación independiente |
| D2 | Alto | El borrado dejaba `uid` y región |
| D3 | Alto | Carrera: 4 filas por 6 registros concurrentes |
| D4 | Medio | `idempotency_key` ignorada |
| D5 | Medio | `uid=%` enumeraba todos los registros |
| D6 | Medio | Proveedor no registrado = 500 |
| D7 | Alto | `consent: "yes"` se coaccionaba a `True` |
| D8 | Bajo | `fail_mode` inválido se ignoraba en silencio |

### 10.3 Seguridad

`bandit`: **0 alto, 0 medio, 1 bajo** (sin cambios). El hallazgo bajo (B311) es
el RNG determinista del simulador, no criptografía. Añadidas 17 pruebas
dinámicas: ningún secreto se filtra, todo endpoint exige clave, los
metacaracteres SQL son inertes, y **ningún campo de la petición puede abrir el
despacho real**.

---

## 11. MISIÓN 3 — Registro de participantes (2026-10-27)

**Resultado:** **592 pruebas en verde** (529 previas + 63 nuevas) y **SMOKE OK**.

### 11.1 Suite nueva

| Archivo | Pruebas | Propósito |
|---|---|---|
| `tests/test_participant_registry.py` | 63 | Los 12 casos obligatorios de la misión |

### 11.2 Cambios funcionales (tres huecos reales)

| Id | Hueco | Corrección |
|---|---|---|
| H1 | Sin política de retención ni purga | `purge_expired_deleted`, `POST /api/followers/purge` (admin), `follower_retention_days` |
| H2 | Enumeración por rol `viewer` sin tope | `admin_read_guard`: tope por cliente en 4 lecturas, 429 + `Retry-After` |
| H3 | `validation_state` con 4 estados, solo 1 alcanzable | `validate_uid` + `POST /api/followers/{id}/validate`; solo un resolver autoritativo valida |

### 11.3 Decisiones de honestidad

- Solo un resolver que **declare** `is_authoritative` puede producir `validado`
  o `no_encontrado`. El catálogo offline no lo es: nunca afirma nada sobre un
  UID real. `verified_region` solo se escribe con región única confirmada.
- El limitador es **por proceso**, no distribuido, y así se documenta.
- Se descartó y revirtió un cambio al endpoint de eventos que rompía el
  contrato deliberado del flujo D (la auditoría permanece legible y sin UID).
