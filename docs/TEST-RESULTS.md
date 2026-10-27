# Resultados de pruebas y evidencias

**Fecha de ejecución:** 2026-10-27
**Versión:** backend 0.3.0 · APK 0.3.0 (versionCode 3)
**Entorno:** Debian 13 (trixie), Python 3.13.15, OpenJDK 21.0.12, Android SDK
platform 35 / build-tools 35.0.0, Gradle 8.11.1, Docker 29.9.2.

**Resumen (Fase 3):** 186 pruebas de backend, 29/29 comprobaciones de smoke,
35 pruebas de Android y 8 comprobaciones de arranque Docker. Todas en verde. La
matriz del resolutor añade 16 casos con evidencia en `docs/evidence/`.

> **Fase 3 (validación + preparación de integración).** Se añadió la puerta de
> integración *fail-closed* (`dispatch_allowed`), el adaptador plantilla
> deshabilitado y la matriz reproducible del resolutor. El envío real sigue
> **desactivado**. Ver §7.

---

## 1. Pruebas automatizadas del backend

Comando:

```bash
cd backend && python -m pytest
```

Resultado:

```
186 passed, 1 warning in ~6s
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

Resultado: **29/29 comprobaciones OK** (`SMOKE OK`).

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
android/app/build/outputs/apk/debug/app-debug.apk   (18.0 MB)
```

Verificación con `aapt2 dump badging`:

```
package: name='com.kevin999.likes' versionCode='3' versionName='0.3.0'
compileSdkVersion='35'
sdkVersion:'24'
targetSdkVersion:'35'
uses-permission: android.permission.INTERNET
uses-permission: android.permission.ACCESS_NETWORK_STATE
```

SHA-256 del APK (v0.3.0):
`7bd756e8ffac96768ed198e466a890b9526f1e9a70eda171adfea9821d2e20a3`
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
