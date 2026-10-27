# GALAXY CORE — Arquitectura

Estado: 2026-10-27. Proyecto **LIKES 999 GALAXY**.
Verificado contra el código real; no contra informes anteriores.

---

## Qué es y qué no es

Es una plataforma de **gestión, validación y auditoría** de solicitudes de likes
de Free Fire por UID, más un **registro de seguidores voluntarios** y un **motor
de verificación** que distingue lo medido de lo declarado.

**No envía likes reales.** No existe proveedor autorizado. El único proveedor
registrado es `simulated`, que no toca ninguna cuenta. El envío real está
bloqueado por diseño, no por una bandera de configuración.

---

## Diagrama

```
                        ┌──────────────────────────────┐
   Android (Kotlin)     │  X-API-Key (rol)             │
   Panel /admin (Basic) │  autenticacion + autorizacion│
   Bot WhatsApp/Discord │  (app/security.py)           │
                        └───────────────┬──────────────┘
                                        │
              ┌─────────────────────────┼─────────────────────────┐
              │                         │                         │
              ▼                         ▼                         ▼
   ┌────────────────────┐   ┌────────────────────┐   ┌────────────────────┐
   │  FOLLOWER LAB      │   │  LIKE REQUEST      │   │  LIKE VERIFICATION │
   │  app/followers.py  │   │  app/service.py    │   │  app/verification* │
   │                    │   │                    │   │                    │
   │  consentimiento    │   │  valida UID/region │   │  observaciones     │
   │  dedup por UID+reg │   │  dedup + limites   │   │  validez/anomalias │
   │  borrado real      │   │  lee antes/despues │   │  verdicto honesto  │
   └─────────┬──────────┘   └─────────┬──────────┘   └─────────┬──────────┘
             │                        │                        │
             │              ┌─────────▼──────────┐             │
             │              │  PROVIDER GATEWAY  │             │
             │              │  capabilities.py   │             │
             │              │  gateway.py        │             │
             │              │  fail-closed       │             │
             │              └─────────┬──────────┘             │
             │                        │                        │
             ▼                        ▼                        ▼
   ┌───────────────────────────────────────────────────────────────────┐
   │  SQLAlchemy / SQLite (prototipo)                                   │
   │  followers · follower_events · counter_observations                │
   │  like_requests · audit_events · api_clients                        │
   │  Sin contrasenas. Sin tokens. Sin cookies.                         │
   └───────────────────────────────────────────────────────────────────┘
```

---

## Flujo de datos de una solicitud

```
POST /api/requests
   │
   ├─ 1. normalize_uid / normalize_region / normalize_amount
   │        └─ fallo -> status=rechazado, motivo estructurado
   ├─ 2. _check_limits: cooldown por (uid,region), limite/uid/dia,
   │        limite/ip/hora, limite global/hora
   ├─ 3. dispatch_allowed(provider)   <-- LA PUERTA
   │        └─ no autorizado -> status=rechazado, NO se contacta al proveedor
   ├─ 4. persiste como `solicitado`
   ├─ 5. lee contador ANTES (best effort; None si falla)
   ├─ 6. provider.request_likes(dry_run=...)
   ├─ 7. lee contador DESPUES
   └─ 8. decide SOLO con evidencia:
            antes y despues medidos, despues > antes  -> confirmado
            proveedor acepto pero contador no cambio  -> no_confirmado
            no se pudo leer                           -> no_confirmado
            proveedor rechazo o fallo                 -> fallido
```

El paso 8 es el invariante central: `ACEPTADO` del proveedor **nunca** produce
`confirmado`. Ver `docs/PROVIDER-AUTHORIZATION.md`.

---

## Contratos de interfaz

### Proveedor de likes — `app/providers/base.py`

```python
class LikeProvider(abc.ABC):
    key: str
    display_name: str
    version: str
    supports_reading: bool
    supports_dispatch: bool
    regions: tuple[str, ...]
    performs_real_side_effects: bool = True   # el default seguro
    authorized: bool = False                  # el default seguro
    authorization_reference: str = ""
    requires_player_password: bool = False    # rechazado en register()
    capabilities: ProviderCapabilities = NO_CAPABILITIES

    def read_counter(uid, region) -> CounterReading
    def request_likes(uid, region, amount, *, dry_run) -> DispatchResult
    def declared_capabilities() -> ProviderCapabilities
```

### Capacidades — `app/providers/capabilities.py`

```python
class Capability(str, Enum):
    READ_COUNTER, DISPATCH, REGION_DETECTION, PACKAGE_CATALOG,
    COST_ESTIMATE, UID_VALIDATION, STATUS_QUERY, IDEMPOTENCY,
    INDEPENDENT_VERIFICATION
```

Un proveedor que no declara una capacidad **no la tiene**. Una lista de regiones
vacía significa "ninguna", nunca "todas".

### Gateway — `app/providers/gateway.py`

| Función | Devuelve | Regla |
|---|---|---|
| `check_capability(caps, cap)` | `GatewayDecision` | Deniega si no está declarada |
| `check_region(caps, region)` | `GatewayDecision` | Deniega si no está declarada |
| `estimate_cost(caps, amount)` | `CostEstimate` | `known=False` si no hay precio |
| `classify_error(code, http)` | `ErrorClass` | Desconocido → `PERMANENTE` |
| `check_retry(caps, class, ...)` | `GatewayDecision` | `INCIERTO` → nunca reintenta |
| `can_confirm(caps)` | `GatewayDecision` | Exige verificación independiente |

### Verificación — `app/verification.py`

```python
class ObservationSource(str, Enum):
    PROFILE_READ        # independiente
    PROVIDER_DISPATCH   # NO independiente
    MANUAL              # independiente
    SIMULATED           # NO independiente
```

`INDEPENDENT_SOURCES = {PROFILE_READ, MANUAL}`. Solo dos lecturas
independientes con `después > antes` producen `confirmado`.

Verdictos: `confirmado`, `sin_cambio`, `descenso`, `inconcluso`,
`no_verificable`.

---

## Esquema de datos

Migración ligera en `app/db.py` (`_apply_lightweight_migrations`): añade
columnas nuevas a bases existentes sin herramienta de migración, apropiado para
un prototipo SQLite. Reversible: cada columna nueva tiene `DEFAULT`.

| Tabla | Propósito | Datos sensibles |
|---|---|---|
| `like_requests` | Solicitudes y su resultado | Ninguno (UID es público) |
| `audit_events` | Historial append-only de estados | Ninguno |
| `api_clients` | Clientes autenticados | Solo `HMAC-SHA256(pepper, clave)` |
| `followers` | Seguidores voluntarios | UID público; consentimiento con fecha |
| `follower_events` | Historial de cambios del seguidor | Ninguno |
| `counter_observations` | Lecturas del contador con procedencia | Ninguno |

---

## Endpoints implementados

| Método | Ruta | Rol | Efecto |
|---|---|---|---|
| GET | `/health` | público | lectura |
| POST | `/api/resolve` | viewer | lectura |
| GET | `/api/whoami` | cualquiera | lectura |
| POST | `/api/profile` | viewer | lectura |
| GET | `/api/catalog/search` | viewer | lectura |
| GET | `/api/catalog/items/{id}` | viewer | lectura |
| GET | `/api/catalog/stats` | viewer | lectura |
| POST | `/api/requests` | operator | **puede despachar** (bloqueado por la puerta) |
| GET | `/api/requests` | viewer | lectura |
| GET | `/api/requests/{id}` | viewer | lectura |
| GET | `/api/requests/{id}/events` | viewer | lectura |
| GET | `/api/metrics` | viewer | lectura |
| GET/POST | `/api/clients` | admin | gestión |
| POST | `/api/clients/{id}/revoke` | admin | gestión |
| POST | `/api/followers` | operator | escritura (registro) |
| GET | `/api/followers` | viewer | lectura paginada |
| GET | `/api/followers/stats` | viewer | lectura |
| GET | `/api/followers/{id}` | viewer | lectura |
| POST | `/api/followers/{id}/state` | operator | escritura |
| DELETE | `/api/followers/{id}` | operator | escritura (borrado) |
| GET | `/api/followers/{id}/events` | viewer | lectura |
| POST | `/api/verification/observations` | operator | escritura |
| GET | `/api/verification/observations` | viewer | lectura |
| POST | `/api/verification/evaluate` | viewer | lectura |
| GET | `/api/verification/policy` | viewer | lectura |
| POST | `/api/gateway/estimate` | viewer | **solo lectura** |
| GET | `/admin` | Basic | panel |

Ningún endpoint nuevo tiene efectos reales. `/api/gateway/estimate` y todo
`/api/verification/*` son de solo lectura y el smoke test lo comprueba
comparando `total_requests` antes y después.

---

## Cómo ejecutar

```bash
cd backend
python -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt
LIKES999_API_KEY_PEPPER=dev-pepper-not-a-secret \
LIKES999_BOOTSTRAP_API_KEY=k999_boot_... \
  ../.venv/bin/uvicorn app.main:app --port 12000
```

Pruebas:

```bash
cd backend
../.venv/bin/python -m pytest -p no:warnings    # 459 pruebas
bash scripts/smoke.sh                            # SMOKE OK
```
