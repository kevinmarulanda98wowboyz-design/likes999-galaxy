# MISIÓN 63 — WEBHOOKS B2B FIRMADOS CON PROTECCIÓN SSRF

**Fecha:** 2026-10-29
**Rama:** `feature/galaxy-profile-intelligence`
**Alcance:** Fase A (auditoría real del entorno) + implementación incremental del
hueco funcional real detectado, con pruebas ejecutables y documentación.
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`ready_for_real_dispatch=false`. Sin commit/push/merge/deploy.

> Resumen en una frase: el proyecto ya tenía cola persistente, licencias, cuotas,
> idempotencia, auditoría y proveedor simulado; **el hueco real era la entrega de
> eventos B2B (webhooks) con firma HMAC y protección SSRF**, y eso es lo que se
> implementó — apagado por defecto, probado offline, sin abrir una sola conexión
> de salida.

---

## 1. Fase A — Auditoría del entorno (hallazgos reales)

Informe completo en **`docs/ENVIRONMENT_AUDIT.md`**. Lo esencial:

| Pregunta | Hallazgo |
|---|---|
| Rama / commit | `feature/galaxy-profile-intelligence` / `07105b0`; 176 cambios locales (no tocados) |
| Frontend | HTML renderizado por el backend (`HTMLResponse`); **no** hay SPA |
| Backend | Python 3.13 + FastAPI, app única, 60 rutas |
| BD | SQLAlchemy 2.0 + **SQLite** (WAL); **sin Alembic** |
| Python / Node | 3.13.15 / v24.21.0 |
| Docker / Compose | 29.9.2 / v5.6.1 (**disponibles**) |
| PostgreSQL / Redis | **ausentes** (`psql`, `redis-server` no existen) |
| Almacenamiento | `/workspace` = 25 GB persistente |
| Procesos en segundo plano | **sí** |
| URL pública / hosting | **UNKNOWN** (el repo no lo declara) |
| Límites CPU/mem | **UNKNOWN** (no expuestos) |
| Cola | SQLite persistente de un solo host; **no** distribuida |

**Conclusión:** el nivel ejecutable hoy es el **Nivel A**. El Nivel B
(Postgres/Redis) no es ejecutable localmente y no se finge; el Nivel C (VPS) queda
**preparado** (ya existen `docker-compose.yml` y `deploy/scheduler/`) pero **no se
contrata ni despliega**.

---

## 2. Qué ya existía (y NO se reconstruyó)

Antes de escribir nada se comprobó qué módulos ya cubrían cada requisito:

| Requisito | Módulo existente | Estado |
|---|---|---|
| Cola de trabajos | `app/task_queue.py` (WAL, `BEGIN IMMEDIATE`, estados) | ya existía |
| Idempotencia | `task_queue.enqueue` + índice único | ya existía |
| Licencias / cuotas | `app/followers.py`, `app/ratelimit.py`, `config.max_*` | ya existía |
| Auditoría | `app/db.py::AuditEvent` | ya existía |
| Proveedor simulado | `app/providers/simulated.py` | ya existía |
| Adaptadores | `app/providers/` (base, gateway, template, discovery, conformance) | ya existía |
| Decodificación de resultados | `app/discrepancy_classifier.py`, `app/operation_verification.py`, `app/result_taxonomy.py` (M62C) | ya existía |
| Seam de notificaciones | `app/integrations.py` (fake en memoria) | **seam, sin entrega real** |
| **Webhooks firmados** | — | **AUSENTE** |
| **Protección SSRF** | — | **AUSENTE** |

El hueco era, por tanto, concreto y verificable: **entrega de webhooks B2B**.

---

## 3. Qué se implementó

### 3.1 `backend/app/webhooks.py` (núcleo, ~640 líneas)

- **Vocabulario de eventos:** `order.queued`, `order.started`, `order.completed`,
  `order.failed`, `order.inconclusive`.
- **Protección SSRF** (`validate_webhook_url`): rechaza esquema distinto de
  http/https, credenciales embebidas, hosts vacíos, `localhost`, hosts de metadatos
  y **cualquier host que resuelva a IP privada, loopback, link-local, reservada o
  multicast**. El resolutor DNS es **inyectable**, de modo que las pruebas no
  dependen de Internet.
- **Firmas HMAC-SHA256** sobre `timestamp.body`, con cabeceras
  `X-LIKES999-Signature`, `X-LIKES999-Timestamp`, `X-LIKES999-Event-Id` y
  **ventana anti-replay**; comparación en tiempo constante.
- **Payload honesto:** `confirmed` es explícito y el estado se declara; nunca se
  atribuye una entrega no verificada.
- **Reintentos acotados** con backoff exponencial y **jitter de PRNG
  criptográfico**, tope de 30 s. Un `4xx` (salvo `429`) **no** se reintenta.
- **Idempotencia** por `(suscripción, event_id)`: un mismo evento no se reentrega.
- **Almacén SQLite propio** (`webhooks.db`, WAL) separado de la BD principal, para
  que una entrega no bloquee una transacción de solicitud.
- **Apagado por defecto:** con `enabled=False` **no se abre red**; cada entrega se
  registra como `omitida_deshabilitado`.

### 3.2 `backend/app/webhook_routes.py` (API)

Rutas bajo `/api/webhooks`, **todas autenticadas por clave de API**:

| Método | Ruta | Rol mínimo |
|---|---|---|
| GET | `/api/webhooks/events` | cualquier cliente |
| POST | `/api/webhooks/subscriptions` | `operator` |
| GET | `/api/webhooks/subscriptions` | cualquier cliente |
| DELETE | `/api/webhooks/subscriptions/{id}` | `operator` |
| GET | `/api/webhooks/deliveries` | cualquier cliente |
| POST | `/api/webhooks/test` | `operator` |

Detalles de seguridad: el **secreto de firma se devuelve una sola vez** (en la
creación) y nunca más; el listado lo omite por completo. Las consultas se filtran
por `client_id`, de modo que un cliente no ve recursos de otro; la desactivación
devuelve `404` uniforme para no revelar existencia.

### 3.3 Integración y configuración

- Router montado en `app/main.py` (una línea, sin tocar rutas existentes).
- `app/config.py`: cinco ajustes nuevos, **todos con valor por defecto seguro**
  (`webhooks_enabled=False`).
- `.env.example`: variables documentadas.

---

## 4. Decisiones de diseño (y por qué)

1. **Almacén separado en SQLite, no en la BD principal.** Una entrega de webhook
   es un efecto externo lento; mezclarla con las transacciones de solicitud
   acoplaría la latencia. El aislamiento es deliberado.
2. **Transporte inyectable.** Las 49 pruebas se ejecutan **sin red**. Un webhook
   mal probado es una fuga de datos, no una función.
3. **SSRF se valida dos veces:** al crear la suscripción **y** en el momento del
   envío. La segunda comprobación cubre **DNS rebinding** (el nombre resolvía
   público al registrar y privado al enviar). Hay una prueba para ese caso.
4. **`4xx` no se reintenta.** Reintentar un `404` no lo arregla; solo amplifica.
   `429` sí se reintenta, porque es transitorio.
5. **Apagado por defecto, igual que el dispatch de likes.** El invariante de
   dry-run se aplica al **egreso**: una prueba no puede provocar tráfico saliente.

---

## 5. Resultados de las pruebas (ejecutados)

| Prueba | Comando | Resultado real |
|---|---|---|
| Suite completa | `../.venv/bin/python -m pytest` | **1783 passed**, 1 warning |
| Suite M63 | `../.venv/bin/python -m pytest tests/test_m63_webhooks.py -q` | **49 passed** |
| Puerta bandit | `../.venv/bin/python scripts/bandit_gate.py` | **exit 0** (0 medio/alto) |
| Smoke | `bash scripts/smoke.sh` | **SMOKE OK** |
| Invariantes | `../.venv/bin/python scripts/galaxy_engine.py status` | `verdict: bloqueado` |

Cobertura de la suite M63 (49 casos): 15 URLs SSRF peligrosas, aceptación de IP
pública y de host que resuelve privado, firma correcta/incorrecta/alterada/expirada,
payload honesto, almacén, despachador deshabilitado (sin red), entrega firmada,
idempotencia, reintento tras fallo transitorio, fallo persistente, `404` sin
reintento, `429` con reintento, **DNS rebinding bloqueado en el envío**, filtrado
por evento suscrito y rutas HTTP (401, 403, 400, secreto una vez, desactivación
con alcance por cliente).

### 5.1 Dos hallazgos de la propia puerta de seguridad, corregidos de raíz

Bandit marcó dos hallazgos LOW en el código nuevo, y **ambos se corrigieron en el
código** en lugar de añadirlos a la lista de excepciones:

- **B105** (contraseña incrustada): la representación pública de una suscripción
  ya **no tiene** campo `secret` (antes llevaba `"redactado"`).
- **B311** (PRNG no criptográfico): el jitter del backoff usa ahora
  `secrets.randbelow`, no `random.random`.

---

## 6. Limitaciones y riesgos

| Limitación | Impacto | Estado |
|---|---|---|
| Sin Postgres/Redis locales | La cola sigue siendo de un solo host | Documentado; Nivel B no ejecutable hoy |
| Webhooks apagados por defecto | No hay entrega real de eventos | **Deliberado**: no hay receptor verificado |
| Hosting y límites **UNKNOWN** | No se puede afirmar capacidad de producción | Marcado UNKNOWN en la auditoría |
| SQLite sin alta concurrencia de escritura | Techo de escalado | WAL + `BEGIN IMMEDIATE`; honesto |
| `follow_redirects=False` | Una URL que redirige no se sigue | Deliberado: evita saltos a destinos no validados |

**Riesgo residual aceptado:** si en el futuro se habilita `LIKES999_WEBHOOKS_ENABLED=true`,
el receptor debe verificar la firma y la ventana anti-replay. El módulo lo
documenta y expone `verify_signature` para el lado receptor.

---

## 7. Reversión

La misión es **aditiva y sin despliegue**. Para revertir:

```bash
rm backend/app/webhooks.py backend/app/webhook_routes.py \
   backend/tests/test_m63_webhooks.py docs/MISSION63_WEBHOOKS.md
# y quitar las dos líneas de webhook_routes en backend/app/main.py
```

No hay migración de datos: `webhooks.db` se crea solo si se usa el subsistema. Las
rutas existentes no se modificaron.

---

## 8. Próximo paso recomendado

1. **No habilitar webhooks** hasta que exista un receptor propio con verificación
   de firma. El modo deshabilitado ya es útil: registra la intención y audita.
2. **Nivel B condicionado:** si el hosting gratuito ofrece Postgres/Redis, verificar
   **cuotas y persistencia primero**, y solo entonces integrarlos por variables de
   entorno.
3. **Conectar eventos de pedido** (`order.*`) al ciclo real de `task_queue` para que
   un cambio de estado emita el webhook correspondiente, en una misión futura.
4. **Mantener** el dispatch de likes deshabilitado y los tres invariantes.

---

## 9. Archivos producidos

| Archivo | Qué es |
|---|---|
| `backend/app/webhooks.py` | Núcleo: firmas, SSRF, reintentos, almacén, despachador |
| `backend/app/webhook_routes.py` | Rutas API autenticadas |
| `backend/tests/test_m63_webhooks.py` | 49 pruebas |
| `docs/ENVIRONMENT_AUDIT.md` | Auditoría real del entorno (Fase A) |
| `docs/MISSION63_WEBHOOKS.md` | Este documento |
| `backend/app/main.py` | +1 import, +1 `include_router` |
| `backend/app/config.py` | +5 ajustes con valor por defecto seguro |
| `.env.example` | +variables documentadas |

**SHA-256:** ver `docs/SHA256SUMS.txt` (regenerar con `bash scripts/hash-artifacts.sh`).

> Conclusión: se auditó el entorno real, se identificó el hueco funcional exacto y
> se implementó con 49 pruebas que pasan, sin abrir una sola conexión de salida y
> sin tocar los invariantes. Se distingue con claridad lo implementado y probado de
> lo que sigue siendo **UNKNOWN** o **no ejecutable hoy**.
