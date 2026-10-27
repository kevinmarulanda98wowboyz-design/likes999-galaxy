# AGENTS.md — LIKES 999

Memoria del repositorio para futuras sesiones de agentes.

## Qué es este proyecto

Plataforma de gestión/validación/auditoría de solicitudes de likes de Free Fire
por UID (foco LATAM). **El envío real está desactivado por diseño**: no existe
proveedor autorizado. Ver `docs/RESEARCH.md`.

## Invariante central (no romper nunca)

Una solicitud **solo** pasa a `confirmado` cuando hay evidencia medida de un
aumento real del contador (`likes_before < likes_after`). Un `HTTP 200` o un
`success: true` del proveedor **jamás** producen `confirmado`. Sin evidencia, el
estado máximo es `no_confirmado`.

Estados válidos: `solicitado`, `enviado`, `simulado`, `confirmado`,
`no_confirmado`, `fallido`, `rechazado`.

## Estructura

- `backend/app/domain.py` — enums de estado/región y modelo ORM.
- `backend/app/validation.py` — validación de UID/región/cantidad y `redact`.
- `backend/app/service.py` — orquestación, dedup, límites, auditoría.
- `backend/app/providers/` — adaptadores. Registro en `__init__.py`.
- `backend/app/main.py` — API FastAPI + panel `/admin`.
- `android/` — app Kotlin + Compose. El APK no contiene secretos.

## Comandos

```bash
# Backend: tests
cd backend && python -m pytest

# Backend: correr
cd backend && uvicorn app.main:app --reload

# Android: tests unitarios
cd android && ./gradlew :app:testDebugUnitTest

# Android: compilar APK debug
cd android && ./gradlew :app:assembleDebug
```

Requiere JDK 17+ y `ANDROID_HOME` con platform 35 y build-tools 35.0.0.
`android/local.properties` (no versionado) apunta a `sdk.dir`.

## Reglas de contribución

1. No añadir adaptadores de proveedores no autorizados. Un proveedor real debe
   cumplir el checklist de `docs/PROVIDERS.md`.
2. No incrustar secretos en el APK ni en el repo. Las claves de proveedor, si
   existen, van en el backend (variables de entorno).
3. No almacenar contraseñas de Free Fire ni tokens de terceros. Redactar
   payloads antes de persistir.
4. Toda operación que cambie estado debe dejar rastro en la tabla de eventos.
5. Añadir pruebas para cada cambio de comportamiento; no usar mocks de lógica
   propia (sí se permite un proveedor simulado, que es código real).
