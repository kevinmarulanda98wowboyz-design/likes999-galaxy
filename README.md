# LIKES 999

Plataforma de **gestión, validación y auditoría** de solicitudes de likes de
Free Fire por UID, con foco en LATAM/Brasil.

> **Aviso importante.** Este proyecto **no envía likes reales** y no integra
> ningún servicio de venta de likes. La funcionalidad de envío está
> deliberadamente desactivada porque no existe hoy una API pública y autorizada
> de Garena, ni un proveedor cuyas condiciones de uso permitan esta integración.
> Ver `docs/RESEARCH.md` para el informe completo y el bloqueo técnico.
>
> El sistema sí está completo y probado en todo lo demás: validación, límites,
> deduplicación, auditoría, panel de administración, API y app Android. Está
> preparado para enchufar un proveedor legítimo el día que exista uno.

## Contenido

| Ruta | Qué es |
|---|---|
| `backend/` | API FastAPI + SQLite + capa de proveedores + pruebas |
| `android/` | App Android nativa (Kotlin + Jetpack Compose) |
| `docs/RESEARCH.md` | Informe de investigación y bloqueo técnico |
| `docs/PROVIDERS.md` | Tabla comparativa de proveedores evaluados |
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

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
uvicorn app.main:app --reload
# API:   http://127.0.0.1:8000
# Docs:  http://127.0.0.1:8000/docs
# Panel: http://127.0.0.1:8000/admin
```

## Arranque con Docker

```bash
docker compose up --build
# Panel: http://127.0.0.1:8000/admin
```

## Pruebas

```bash
# Backend
cd backend && python -m pytest

# Android (requiere JDK 17+ y el SDK de Android)
cd android && ./gradlew :app:testDebugUnitTest
```

## Compilar el APK

```bash
cd android && ./gradlew :app:assembleDebug
# Salida: android/app/build/outputs/apk/debug/app-debug.apk
```

Detalles de firma para release: `docs/BUILD.md`.

## Seguridad

- El APK **no contiene secretos**; solo habla con tu backend.
- El backend **no guarda contraseñas** de Free Fire, solo el UID (dato público),
  la región y metadatos de la operación.
- Los payloads de proveedor se redactan antes de persistirse.
- Modo simulación por defecto (`LIKES999_DRY_RUN=true`).
- No se implementa evasión de autenticación, CAPTCHA ni controles antiabuso.
