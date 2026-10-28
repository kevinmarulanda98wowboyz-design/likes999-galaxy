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
  - `providers/capabilities.py` — **Fase GALAXY.** Declaración explícita de
    capacidades, regiones y paquetes. **Nada es compatible por defecto**: una
    capacidad no declarada no existe; una lista de regiones vacía significa
    "ninguna", nunca "todas".
  - `providers/gateway.py` — **Fase GALAXY.** Política: comprobación de
    capacidades y región, estimación de coste, clasificación de errores y
    política de reintentos. Regla clave: un error `INCIERTO` (p. ej. timeout)
    **nunca** se reintenta automáticamente; un código desconocido se clasifica
    como `PERMANENTE`, no como inofensivo.
  - `providers/template.py` — esqueleto para un futuro proveedor legítimo:
    **sin endpoints y deshabilitado**; no puede hacer una petición.
- `backend/app/followers.py` — **Fase GALAXY.** Follower Lab: registro de
  seguidores voluntarios. Consentimiento explícito obligatorio y revocable,
  borrado real de datos, dedup por (uid, región), paginación con tope de 100.
  Nunca pide contraseña, cookie ni sesión. Nunca deduce región.
- `backend/app/verification.py` — **Fase GALAXY.** Motor de verificación (lógica
  pura). Distingue procedencia de cada lectura: solo `PROFILE_READ` y `MANUAL`
  son independientes. `PROVIDER_DISPATCH` se guarda pero **nunca confirma**.
  Veredictos: `confirmado`, `sin_cambio`, `descenso`, `inconcluso`,
  `no_verificable`.
- `backend/app/verification_service.py` — **Fase GALAXY.** Persistencia de
  observaciones, supresión de duplicados y evaluación por ids.
- `backend/app/main.py` — API FastAPI + panel `/admin`.
- `backend/app/whatsapp.py` — **Fase 4.** Parser/planificador/respuesta puros del
  comando `/like UID` del bot. Sin red ni base de datos. Nunca inventa región.
- `backend/app/discord_bot.py` — **Fase HYPER LIKE.** Interfaz de Discord:
  parsea menciones y prefijos heredados y **reutiliza** el parser/planificador de
  `whatsapp.py`; añade la tarjeta de resultado antes/después. Lógica pura, sin
  red, sin base de datos y sin acceso a la puerta de envío.
- `android/` — app Kotlin + Compose. El APK no contiene secretos.
- `docker/verify-startup.sh` — verifica arranque normal y rechazo en producción.
- `scripts/hash-artifacts.sh` — regenera `docs/SHA256SUMS.txt`.
- `scripts/build-dist.py` — empaqueta las tres entregas en `dist/`.
- `scripts/build-termux-package.py` — empaqueta el portal mínimo para Android
  (`dist/LIKES999-termux-portal.zip`); lista explícita, sin admin ni secretos,
  `.sh` ejecutables y `MANIFEST.txt` con hashes por ruta relativa.
- `packaging/termux/` — kit del operador: `README.txt` (español), `install.sh`,
  `start.sh`, `status.sh`, `selftest.sh`, `stop.sh`, `cleanup.sh`.
- `backend/scripts/portal_selftest.py` — pruebas funcionales por HTTP real
  (solo biblioteca estándar); usable en Termux sin pytest.
- `backend/scripts/portal_server.py` — servidor del **portal público** para
  Termux/Android. Usa `http.server` de la biblioteca estándar y solo SQLAlchemy
  (sin FastAPI ni pydantic, que no tienen rueda para Bionic). Fuerza `dry_run` y
  el proveedor `simulated`; escucha **solo** en `127.0.0.1` (sin `--allow-lan`);
  solo registra rutas públicas (`/admin`, `/api`, `/docs` dan 404 porque no
  existen). Registra solo la **ruta** en el log, nunca la query string (un token
  en `?token=...` no debe quedar en disco), y añade `X-Frame-Options: DENY` y una
  CSP restrictiva a cada respuesta. Ver `docs/MISION-17-PRUEBA-FISICA-REDMI.md`,
  `docs/MISION-18-KIT-REDMI-TERMUX.md` y `docs/MISSION19_AUDIT.md`.
- `app/sessions.py` — sesiones del panel firmadas (stateless) **con revocación
  persistente** al cerrar sesión (`revoke_session`; `verify_session` la
  comprueba). La revocación se guarda como SHA-256 del token en la tabla
  `revoked_sessions`, así que es visible para todos los workers y sobrevive a un
  reinicio; el registro en memoria queda solo como respaldo si la base falla. El
  backend aplica cabeceras de seguridad a **todas** sus respuestas
  (`_security_headers` en `app/main.py`: `X-Frame-Options`, CSP restrictiva,
  `nosniff`, `Referrer-Policy`, y HSTS **solo** bajo HTTPS si el operador lo
  activa). Ver `docs/MISSION20_ADMIN_AUDIT.md` y `docs/MISSION21_HARDENING.md`.
- `app/shared_state.py` — estado compartido y persistente (M21): revocación de
  sesión y contadores de rate limit, en la base de datos que ya usa el backend
  (sin Redis ni servicio nuevo). El incremento es un UPSERT atómico. Ver
  `docs/MISSION21_HARDENING.md`.
- `app/ratelimit.py` — límite por cliente/IP sobre `shared_state` (con respaldo
  por proceso si la base no está disponible).
- `scripts/serve-dist.py` — regenera `dist/serve/` y sirve la página de descargas.
- `backend/scripts/resolve-matrix.py` — matriz de pruebas del resolutor
  (solo lectura, con servicio simulado local) → `docs/evidence/`.
- `backend/scripts/backup_db.py` — respaldo en caliente de SQLite (permisos
  600/700) y restauración a una ruta **nueva** (`--restore`/`--dest`, nunca
  sobrescribe). Ver `docs/MISION-9-AUDITORIA.md`.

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

## Interfaz de Discord `/like UID` (Fase HYPER LIKE)

`backend/app/discord_bot.py` añade la variante Discord sin duplicar la lógica:

- Quita la mención inicial (`<@123>`, `<@!123>`) y normaliza prefijos heredados
  (`!like`, `.likes`, `!likeff`) antes de delegar en `whatsapp.parse_command`.
- Reconoce `/cuota` además de `/like` y `/ayuda`.
- **Tarjeta de resultado** (`render_result_card`): la cabecera dice
  `CONFIRMADO` solo si el estado es `confirmado` **y** el contador medido subió.
  Con una sola condición, dice `NO CONFIRMADO` y explica por qué en palabras.
- Un contador no medido se imprime como `no medido`, nunca como `0`. El delta
  mostrado se deriva de los dos contadores medidos, no del campo que envíe el
  llamante.
- `POST /api/discord/simulate` y `POST /api/discord/result-card` (rol `viewer`)
  no despachan y **no crean filas**; el smoke test lo comprueba.

Investigación y estado del proveedor: `docs/HYPERLIKE-RESEARCH.md` y
`docs/DISCORD-INTEGRATION.md`.

## Explorador de perfiles y catálogo (Fase GALAXY)

Añade la consulta de perfil por UID y un catálogo de objetos. **Todo es de solo
lectura** y el envío de likes sigue desactivado.

- `backend/app/player_profile.py` — modelo de perfil normalizado. Cada campo es
  un `Field` con `value` + `status`. Solo `status=disponible` produce un valor
  visible; `ausente`/`privado`/`no_consultado`/`desactualizado` se muestran como
  "sin dato". **No convertir un campo desconocido en `0` ni en cadena vacía.**
- `backend/app/catalog.py` — catálogo de objetos. La ranura se **deriva** de
  metadatos (tipo de colección, tipo de objeto, pista del icono); lo que no se
  puede clasificar queda en `otro`. Sin `catalog.json` carga un catálogo vacío y
  lo declara en `problems[]` en vez de fallar.
- `backend/app/profile_source.py` — fuentes `offline-sample` (por defecto, datos
  de ejemplo marcados `is_real_data: false`) y `remote-http` (deshabilitada sin
  URL y clave; emite **solo `GET`**).
- `backend/app/galaxy.py` — fachada + caché TTL acotada (512 entradas, 300 s).
  Solo cachea éxitos y reporta `hit`/`age_seconds`.
- `backend/catalog/catalog.json` — 30.588 objetos, versión `2025-09-06`.
  Regenerar con `backend/scripts/import-catalog.py`.
- `docs/GALAXY.md` — diseño completo, incluida la vista previa del conjunto.

Endpoints (rol `viewer` salvo indicación): `POST /api/profile`,
`GET /api/catalog/search`, `GET /api/catalog/items/{id}`,
`GET /api/catalog/stats`, `POST /api/galaxy/cache/reset` (rol `operator`).

Reglas de esta fase que **no** hay que "arreglar":

1. Sin región y con clúster compartido → `region_ambiguous: true` +
   `candidate_regions`; **nunca** una región por defecto.
2. Un objeto desconocido devuelve `200` con `known: false`, no un `404`.
3. `image_url` es nullable y sale de un CDN de terceros (cobertura medida ~95 %).
   Nunca sustituir el icono de un objeto por el de otro ni por un recurso
   genérico.
4. La vista previa del conjunto **nunca** construye una URL de render: sin un
   servicio verificado, el modo es composición de iconos y **siempre** lleva el
   aviso de que no es un render oficial.
5. Los datos de ejemplo se etiquetan siempre (`is_real_data: false` + aviso).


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

# Backend: validacion end-to-end (levanta su propio servidor y BD temporal)
cd backend && python scripts/e2e_validate.py

# Backend: auditoria de desbordamiento en movil (Chromium por CDP)
cd backend && python scripts/mobile_audit.py http://127.0.0.1:8000 [cookie]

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
