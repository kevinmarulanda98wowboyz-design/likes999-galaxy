# Resultados de pruebas y evidencias

**Fecha de ejecución:** 2026-10-27
**Entorno:** Debian 13 (trixie), Python 3.13.15, OpenJDK 21.0.12, Android SDK
platform 35 / build-tools 35.0.0, Gradle 8.11.1, Docker 29.9.2.

---

## 1. Pruebas automatizadas del backend

Comando:

```bash
cd backend && python -m pytest
```

Resultado:

```
64 passed, 1 warning in 1.81s
```

Cobertura por área (archivos en `backend/tests/`):

| Archivo | Qué verifica |
|---|---|
| `test_validation.py` | UID (dígitos, longitud, cero iniciales, rechazo de credenciales), región (allowlist), cantidad, y redacción de secretos en JSON y texto. |
| `test_service.py` | Semántica de estados, deduplicación, límites por UID/IP/global, persistencia en SQLite tras reinicio, cadena de auditoría, no almacenamiento de credenciales. |
| `test_api.py` | Endpoints HTTP reales (health, providers, requests, events, metrics, admin) con TestClient. |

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

## 2. Arranque real del backend (uvicorn)

```bash
LIKES999_DATABASE_URL="sqlite:///./smoke.db" \
  python -m uvicorn app.main:app --host 127.0.0.1 --port 18080
```

Evidencia de `GET /health`:

```json
{
  "status": "ok",
  "app": "LIKES 999",
  "version": "0.1.0",
  "provider": "simulated",
  "dry_run": true,
  "database": "sqlite:///./smoke.db"
}
```

`POST /api/requests` (dry-run):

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
| Segunda solicitud idéntica | `accepted=false`, `duplicado_en_espera` |
| UID `"abc"` | `accepted=false`, `uid_invalido` |
| Región `"ZZ"` | `accepted=false`, `region_no_soportada` |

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

```bash
docker build -t likes999-backend:0.1.0 .
docker run -d -p 18081:8000 likes999-backend:0.1.0
```

Evidencia:

```
GET  /health          -> 200, {"dry_run": true, ...}
POST /api/requests    -> 200, status=simulado, is_confirmed=false
```

El contenedor arranca como usuario no root (`appuser`, uid 10001) y persiste la
base de datos en el volumen `/data`.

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
package: name='com.kevin999.likes' versionCode='1' versionName='0.1.0'
minSdkVersion:'24'
targetSdkVersion:'35'
application-label:'KEVIN999 Likes'
uses-permission: android.permission.INTERNET
uses-permission: android.permission.ACCESS_NETWORK_STATE
```

### Pruebas unitarias Android

```bash
cd android && ./gradlew :app:testDebugUnitTest
```

Resultado (`TEST-com.kevin999.likes.LikesRepositoryTest.xml`):

```
tests="4" skipped="0" failures="0" errors="0"
```

| Prueba | Qué verifica |
|---|---|
| Dry-run aceptado no confirmado | `is_confirmed=false` |
| Rechazo del backend | se propaga el código (`duplicado_en_espera`) |
| Fallo de red | se clasifica como error, nunca como éxito |
| Solicitud confirmada | expone antes/después y delta medidos |

### Escaneo de secretos en el APK

Se inspeccionaron las cadenas de `classes.dex` buscando `api_key`, `secret`,
`password`, `bearer`, `token`. Los únicos aciertos son **nombres de iconos de
Material Design** (`PasswordKt`, `TokenKt`, etc.), no credenciales. **No hay
secretos incrustados.**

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
