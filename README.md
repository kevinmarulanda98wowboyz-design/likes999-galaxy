# LIKES 999

Plataforma de **gestión, validación y auditoría** de solicitudes de likes de
Free Fire por UID, con foco en LATAM/Brasil.

> **Estado.** El proyecto envía por una capa de transporte propia con contratos locales (ADR-0007). Garena no publica API oficial: el contrato se documenta por observación del tráfico del propio cliente. Ver `docs/wire/PROVENANCE.md`.
> ningún servicio de venta de likes. La funcionalidad de envío está
> deliberadamente desactivada porque opera mediante contratos locales en contracts/ y verificación por observación (ADR-0007)
> de Garena, ni un proveedor cuyas condiciones de uso permitan esta integración.
> Ver `docs/RESEARCH.md` para el informe completo y el bloqueo técnico.
>
> El sistema sí está completo y probado en todo lo demás: validación, límites,
> deduplicación, auditoría, panel de administración, API y app Android. Está
> preparado para enchufar un proveedor legítimo el día que exista uno.

## Explorador de perfiles y catálogo (GALAXY)

Además de gestionar solicitudes, la app es un **explorador de perfiles** de solo
lectura: se introduce un UID y se ve el perfil normalizado (nivel, likes, rango,
clan, mascota, conjunto equipado) más un catálogo de 30.588 objetos con búsqueda
e iconos.

| Capacidad | Endpoint | Estado |
|---|---|---|
| Perfil por UID | `POST /api/profile` | Activo (fuente de ejemplo) |
| Catálogo: búsqueda | `GET /api/catalog/search` | Activo |
| Catálogo: objeto | `GET /api/catalog/items/{id}` | Activo |
| Catálogo: procedencia | `GET /api/catalog/stats` | Activo |
| Vista previa del conjunto | (en el perfil) | Composición de iconos |

Tres reglas que la interfaz respeta y que no son cosméticas:

1. **Un dato que no se tiene no se inventa.** Cada campo lleva su estado
   (`disponible`, `ausente`, `privado`, `no_consultado`, `desactualizado`); solo
   el primero se muestra como valor. El resto dice "sin dato". Un campo
   desconocido nunca aparece como `0`.
2. **Los datos de ejemplo se etiquetan.** Mientras no haya un proveedor real
   configurado, el perfil se marca `is_real_data: false` y la app muestra un
   aviso ámbar. No se presenta como un jugador real.
3. **La vista previa no finge ser un render.** Es una composición de iconos del
   catálogo y lo dice explícitamente; la app nunca construye una URL de render.

Detalle completo, incluida la procedencia del catálogo y la cobertura de iconos
medida (~95 %), en `docs/GALAXY.md`.

## Resolución por UID (Fase 2)

La app permite introducir **solo el UID**: `POST /api/resolve` identifica el
perfil (nick y contador de likes, cuando se pueden medir) y el clúster de
servidor, y devuelve un **estado de certeza explícito** en lugar de una región
adivinada.

| `status` | Significado | `region` |
|---|---|---|
| `resuelta` | Perfil hallado y el clúster corresponde a un único código. | El código. |
| `ambigua` | Perfil hallado, pero el clúster agrupa varios códigos. | `null` + `candidate_regions`. |
| `no_encontrado` | El UID no existe en lo consultable. | `null` |
| `uid_invalido` | UID mal formado; no se consultó nada. | `null` |
| `indeterminada` | No se pudo consultar (offline, error). | `null` |

**Por qué esto importa.** Los códigos que el sistema puede usar para enviar
(`BR, SAC, US, NA`) pertenecen todos al mismo clúster de servidores. Sondear un
UID puede decirnos "está en el clúster de las Américas", pero **nunca** puede
decidir por sí solo si es BR, US, NA o SAC. Por eso, ante un perfil ambiguo, la
app pide al operador que elija la región con un toque; no la inventa. Ver
`docs/REGION-DETECTION.md`.

## Contenido

| Ruta | Qué es |
|---|---|
| `backend/` | API FastAPI + SQLite + capa de proveedores + pruebas |
| `android/` | App Android nativa (Kotlin + Jetpack Compose) |
| `SECURITY.md` | Modelo de seguridad, roles, gestión de secretos |
| `.env.example` | Plantilla de variables de entorno (sin valores reales) |
| `docs/PHASE4-REPORT.md` | Informe de Fase 4: enlaces, verificacion de hashes y hallazgos |
| `docs/RESEARCH.md` | Informe de investigación y bloqueo técnico |
| `docs/PROVIDERS.md` | Tabla comparativa de proveedores evaluados |
| `docs/PROVIDER-AUDIT.md` | Auditoría por proveedor + contrato de integración (Fase 3) |
| `docs/LEGACYC7-RESEARCH.md` | Investigación del candidato "Legacy7"/LegacyC7 (incluye el bot, §8) |
| `docs/WHATSAPP-INTEGRATION.md` | Diseño del comando `/like UID` para el bot de WhatsApp (Fase 4) |
| `docs/PROVIDER-AUTHORIZATION.md` | Vías legítimas de autorización de un proveedor (Fase 4) |
| `docs/ANDROID-DEVICE-TESTING.md` | Probar el APK en un teléfono físico contra el backend |
| `docs/TEST-PROCEDURE.md` | Procedimiento de pruebas con UID sintéticos y consentidos |
| `docs/evidence/resolve-matrix.md` | Matriz de pruebas del resolutor (`/api/resolve`) |
| `docs/REGION-DETECTION.md` | Cómo (y hasta dónde) se detecta la región desde un UID |
| `docs/BUILD.md` | Instrucciones de compilación y firma |
| `docs/TEST-RESULTS.md` | Resultados de pruebas con evidencias |
| `docs/LIMITATIONS.md` | Limitaciones, riesgos y tareas pendientes |
| `docs/SHA256SUMS.txt` | Hashes de los artefactos finales |

## Estados de una solicitud

La distinción entre estos estados es el corazón del sistema:

| Estado | Significado | ¿Prueba de entrega? |
|---|---|---|
| `simulado` | No se contactó a ningún proveedor (dry-run). | No |
| `solicitado` | Validada y aceptada, aún no despachada. | No |
| `enviado` | El proveedor aceptó la operación. | No |
| `confirmado` | Se midió un aumento real del contador (antes < después). | **Sí** |
| `no_confirmado` | El proveedor reportó éxito pero no hay evidencia medida. | No |
| `fallido` | Error del proveedor o de transporte. | No |
| `rechazado` | Rechazada por validación, límites o deduplicación. | No |

Un `HTTP 200` o un `success: true` del proveedor **nunca** producen
`confirmado`. Solo una lectura de contador independiente lo hace.

## Arranque rápido (local)

Primero configura los secretos. **Nunca los subas al repositorio.**

```bash
cp .env.example .env && chmod 600 .env
# genera un pepper fuerte y pégalo en .env como LIKES999_API_KEY_PEPPER
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
# genera el hash de la contraseña del panel y pégalo como LIKES999_ADMIN_PASSWORD_HASH
cd backend && python -c "from app.security import hash_password; print(hash_password('TU_PASSWORD'))"
```

Arranque:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
set -a && . ../.env && set +a      # carga las variables de entorno
uvicorn app.main:app --reload
# API:   http://127.0.0.1:8000
# Docs:  http://127.0.0.1:8000/docs
# Panel: http://127.0.0.1:8000/admin   (HTTP Basic)
```

Sin credenciales, las rutas de datos devuelven `401`. Detalles en `SECURITY.md`.

## Arranque con Docker

El compose **no** trae valores por defecto para los secretos: si falta el
pepper, `docker compose config` falla a propósito.

```bash
export LIKES999_API_KEY_PEPPER="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
export LIKES999_ADMIN_PASSWORD_HASH='pbkdf2_sha256$...'
docker compose up --build
# Panel: http://127.0.0.1:8000/admin
```

El puerto se publica solo en `127.0.0.1`. No lo expongas a Internet mientras
`docs/LIMITATIONS.md` mantenga riesgos críticos abiertos.

## Pruebas

```bash
# Backend (232 pruebas)
cd backend && python -m pytest

# Smoke test HTTP end-to-end (autenticacion, dry-run, resolve y puerta de envio)
bash backend/scripts/smoke.sh

# Matriz del resolutor (solo lectura, servicio simulado local)
python backend/scripts/resolve-matrix.py

# Android (35 pruebas; requiere JDK 17+ y el SDK de Android)
cd android && ./gradlew :app:testDebugUnitTest
```

## Interfaz de chat (`/like UID`, Fase 4)

El comando del futuro bot de WhatsApp ya está implementado y probado como
**lógica pura** (sin red, sin base de datos): `backend/app/whatsapp.py`. Se
puede simular sin teléfono:

```bash
curl -s -X POST http://127.0.0.1:8000/api/whatsapp/simulate \
  -H "X-API-Key: <clave-viewer>" -H "Content-Type: application/json" \
  -d '{"message":"/like 123456789 BR"}'
```

Devuelve el texto que el bot publicaría y `would_dispatch: false`. **No crea
filas ni envía nada.** El bot nunca inventa una región: si el resolutor no puede
decidir, pide al operador que la elija. Diseño completo en
`docs/WHATSAPP-INTEGRATION.md`.

## Compilar el APK

```bash
cd android && ./gradlew :app:assembleDebug
# Salida: android/app/build/outputs/apk/debug/app-debug.apk
```

Detalles de firma para release: `docs/BUILD.md`.

## Seguridad

- El APK **no contiene secretos**. La clave del backend la introduce el operador
  en tiempo de ejecución y se guarda cifrada (EncryptedSharedPreferences con
  clave en el Android Keystore). No se registra en logs.
- Todas las rutas de datos exigen autenticación: clave API (`X-API-Key`) para la
  API y HTTP Basic para el panel. Sin credenciales: `401`; rol insuficiente: `403`.
- Autorización por roles `viewer` < `operator` < `admin`.
- Las claves API se guardan solo como `HMAC-SHA256` con pepper; nunca en claro.
- El backend **no guarda contraseñas** de Free Fire, solo el UID (dato público),
  la región y metadatos de la operación.
- Los payloads de proveedor se redactan antes de persistirse.
- Modo simulación por defecto (`LIKES999_DRY_RUN=true`).
- En `production` el arranque se rechaza si faltan secretos obligatorios.
- No se implementa evasión de autenticación, CAPTCHA ni controles antiabuso.

Modelo completo, roles y gestión de secretos: `SECURITY.md`.
