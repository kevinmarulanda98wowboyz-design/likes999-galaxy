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
- `backend/app/security.py` — claves API (HMAC-SHA256 + pepper), roles, hash de
  contraseña (PBKDF2) y dependencias de FastAPI.
- `backend/app/config.py` — ajustes y `validate_for_environment()` (rechazo de
  arranque inseguro en `production`).
- `backend/app/service.py` — orquestación, dedup, límites, auditoría.
- `backend/app/providers/` — adaptadores. Registro en `__init__.py`.
  - `providers/profile.py` — resolutores de perfil/región (solo lectura).
  - `providers/region_map.py` — mapeo región↔clúster, **de terceros y de baja
    confianza**; solo sirve para razonar sobre ambigüedad.
  - `providers/template.py` — esqueleto para un futuro proveedor legítimo:
    **sin endpoints y deshabilitado**; no puede hacer una petición.
- `backend/app/main.py` — API FastAPI + panel `/admin`.
- `backend/app/whatsapp.py` — **Fase 4.** Parser/planificador/respuesta puros del
  comando `/like UID` del bot. Sin red ni base de datos. Nunca inventa región.
- `android/` — app Kotlin + Compose. El APK no contiene secretos.
- `docker/verify-startup.sh` — verifica arranque normal y rechazo en producción.
- `scripts/hash-artifacts.sh` — regenera `docs/SHA256SUMS.txt`.
- `scripts/build-dist.py` — empaqueta las tres entregas en `dist/`.
- `scripts/serve-dist.py` — regenera `dist/serve/` y sirve la página de descargas.
- `backend/scripts/resolve-matrix.py` — matriz de pruebas del resolutor
  (solo lectura, con servicio simulado local) → `docs/evidence/`.

## Autenticación (Fase 1)

- Rutas de datos: clave API en `X-API-Key` o `Authorization: Bearer`.
- Sin credenciales → `401`; rol insuficiente → `403`.
- Roles: `viewer` (leer) < `operator` (crear solicitudes) < `admin` (clientes).
- Panel `/admin`: HTTP Basic.
- Las claves API se guardan solo como `HMAC-SHA256(pepper, clave)`; la clave en
  claro se muestra una sola vez.
- La app Android pide la clave en tiempo de ejecución y la guarda cifrada
  (`EncryptedSharedPreferences` + Keystore). Nunca va en el APK ni en logs.

## Resolución por UID (Fase 2)

`POST /api/resolve` (y `GET /api/resolve?uid=...`) es **solo lectura** y requiere
rol `viewer`. Devuelve `{resolved, profile:{status, region, candidate_regions,
likes, likes_verified, source, ...}}`.

- Estados: `resuelta` (región única), `ambigua` (clúster con varios códigos →
  `region=null` + candidatas), `no_encontrado`, `uid_invalido`, `indeterminada`.
- **Nunca** se rellena una región por defecto. Un UID mal formado se resuelve a
  `uid_invalido`, no a un `500`.
- Regla clave: `BR`, `SAC`, `US` y `NA` comparten clúster, así que una sonda
  **no puede** elegir entre ellos. La app pide al operador que elija. No
  "arreglar" esto devolviendo una región adivinada.
- El resolutor activo es `offline-catalog` (sin red). `remote-http` existe pero
  está deshabilitado y **cae** en `offline-catalog` si la clave es desconocida.
- Ver `docs/REGION-DETECTION.md`.

## Integración de proveedores (Fase 3)

El envío real sigue **desactivado**. La puerta está codificada y probada:

- `LikeProvider` declara `performs_real_side_effects`, `authorized`,
  `authorization_reference` y `requires_player_password`.
- `register()` **rechaza** adaptadores que pidan contraseña del jugador o que se
  declaren autorizados sin referencia.
- `dispatch_allowed()` es *fail-closed*: un adaptador con efectos reales no
  autorizado **no envía**, ni con `LIKES999_DRY_RUN=false` → rechazo
  `proveedor_no_autorizado`.
- `providers/template.py` es el esqueleto para un futuro proveedor; está **fuera
  del registro por defecto** y no tiene endpoints.
- Contrato completo: `docs/PROVIDER-AUDIT.md` §3.
- Matriz del resolutor: `backend/scripts/resolve-matrix.py` (solo lectura).
- Investigación de "Legacy7": `docs/LEGACYC7-RESEARCH.md` (candidato: LegacyC7,
  no confirmado, no integrable).

## Interfaz de chat `/like UID` (Fase 4)

`backend/app/whatsapp.py` implementa la lógica pura del comando del bot:

- Analiza `/like <uid> [región]`, valida el UID y rechaza cualquier argumento
  tipo contraseña.
- Si el resolutor devuelve `ambigua`, deja `region=null` y lista candidatas: el
  bot **pide al operador que elija**, nunca asume una región.
- La respuesta siempre aclara que no se envió ni cobró nada mientras el envío
  esté desactivado, y la palabra "confirmado" no aparece nunca.
- `POST /api/whatsapp/simulate` (rol `viewer`) devuelve `would_dispatch=false` y
  **no crea filas**. Es solo para revisar el texto que publicaría el bot.

Diseño del transporte real: `docs/WHATSAPP-INTEGRATION.md`.

## Secretos (nunca al repositorio)

`.env` está en `.gitignore`. Usa `.env.example` como plantilla. En `production`
son obligatorios `LIKES999_API_KEY_PEPPER` y las credenciales del panel. Ver
`SECURITY.md`.

## Comandos

```bash
# Backend: tests
cd backend && python -m pytest

# Backend: smoke test (autodetecta el venv)
bash backend/scripts/smoke.sh

# Backend: correr
cd backend && uvicorn app.main:app --reload

# Android: tests unitarios
cd android && ./gradlew :app:testDebugUnitTest

# Android: compilar APK debug
cd android && ./gradlew :app:assembleDebug

# Docker: verificar arranque (3 modos)
bash docker/verify-startup.sh

# Hashes de artefactos
bash scripts/hash-artifacts.sh

# Empaquetar entregas y servir la pagina de descargas
python scripts/build-dist.py
python scripts/serve-dist.py build 12000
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
