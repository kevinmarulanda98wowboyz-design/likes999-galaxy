# MISIÓN 4 — Portal público y panel administrativo (LIKES 999 GALAXY)

Fecha: 2026-10-27
Base: commit `a22b59a` (Misión 3)
Estado: implementado, probado y verificado en vivo. Árbol limpio tras el commit.

---

## 1. Punto de partida comprobado

| Comprobación | Resultado |
|---|---|
| HEAD | `a22b59a15cb5fb2b375b3afc9544e9695f0ec31f` (rama `master`) |
| Árbol de trabajo | limpio antes de empezar |
| Suite existente | 592 pruebas, todas verdes |
| Módulos previos | Provider Gateway, Like Verification Engine, Follower Lab, autenticación por roles, límites, retención — intactos |

No se reconstruyó nada. Todo lo de la Misión 4 se añade encima de lo existente.

### Defecto real encontrado en la auditoría

**D-M4-1 — XSS almacenado en el panel `/admin`.** El panel antiguo interpolaba
valores de la base de datos directamente en el HTML:

```python
# app/main.py (versión anterior) — eliminado
"<td>{}</td>".format(r.uid)
```

Un UID como `<script>alert(1)</script>` se guardaba tal cual y se ejecutaba en
el navegador del administrador. Se confirmó de forma empírica antes de tocar
nada: la respuesta contenía el `<script>` sin escapar. **Corregido**: todo valor
dinámico pasa por `app/html.py::esc`, y hay pruebas que lo fijan.

---

## 2. Qué se construyó

### 2.1 Portal público (`/portal`, sin autenticación)

| Ruta | Método | Función |
|---|---|---|
| `/portal` | GET | Página de entrada: formulario, aviso de datos guardados |
| `/portal/solicitud` | POST | Crea la solicitud; muestra el token una sola vez |
| `/portal/consulta` | GET | Formulario de consulta por token |
| `/portal/consulta` | POST | Muestra una solicitud por token |
| `/portal/retirar` | POST | Retira el consentimiento y borra los datos |

Características:

- **Solo UID + región + consentimiento.** Nunca se pide contraseña ni código.
- **Token de seguimiento de 256 bits** (`secrets.token_urlsafe(32)`). Solo se
  guarda su **SHA-256**; el valor en claro se muestra una vez y no se persiste.
- **Sin enumeración.** No existe consulta por UID ni por id secuencial. Un token
  desconocido y uno retirado devuelven el mismo `404`.
- **Consentimiento estricto.** Se acepta únicamente el literal `"true"` del
  checkbox; `"on"`, `"1"` o `"yes"` no cuentan.
- **Retirada real.** Borra UID, región, apodo, contadores y mensajes de error, y
  marca la fila como `deleted`.
- **Estados honestos.** `recibida`, `en_cola`, `no_disponible`,
  `enviada_por_proveedor`, `confirmada`, `rechazada`, `error`. Con el proveedor
  simulado, el portal dice `no_disponible` y avisa de que no se enviará nada.
- **Límites por IP**: 60 lecturas/hora y 20 escrituras/hora (configurables).

### 2.2 Panel administrativo (`/admin`, protegido)

| Ruta | Método | Autorización |
|---|---|---|
| `/admin/login` | GET/POST | Público (verifica credenciales) |
| `/admin/logout` | POST | Sesión + CSRF |
| `/admin` | GET | Sesión o HTTP Basic |
| `/admin/participantes` | GET | Sesión o HTTP Basic |
| `/admin/participantes/{id}` | GET | Sesión o HTTP Basic |
| `/admin/participantes/{id}/validate` | POST | **Sesión + CSRF** |
| `/admin/participantes/{id}/state` | POST | **Sesión + CSRF** |
| `/admin/participantes/{id}/revoke` | POST | **Sesión + CSRF** |
| `/admin/solicitudes` | GET | Sesión o HTTP Basic |

- **Sesión por cookie firmada** (`app/sessions.py`): `HttpOnly`, `SameSite=Lax`,
  `Secure` fuera de desarrollo, caducidad configurable (1 hora por defecto).
  HMAC-SHA256 sobre `usuario|expiración|nonce`. Comparación en tiempo constante.
- **CSRF** derivado de la firma de la sesión, atado a esa sesión, sin almacenamiento.
- **HTTP Basic sigue aceptándose** para automatización y pruebas, **pero no para
  cambios de estado**: un navegador reenvía Basic automáticamente, que es
  justamente lo que el CSRF evita. Cambios de estado exigen sesión + CSRF.
- **UID enmascarado en los listados** (`1234*****`). El detalle sí muestra el UID
  completo, porque es un registro individual al que el admin tiene derecho.
- **Búsqueda por UID exacta**: una búsqueda parcial devuelve vacío, para no
  permitir recorrer la tabla.
- **Escape HTML en todo** (corrige D-M4-1).
- **Sin secretos en el navegador**: el HTML se renderiza en el servidor; no hay
  JavaScript que reciba claves ni tokens de API.

### 2.3 Interfaces futuras (`app/integrations.py`)

Seams desacoplados, **inertes por defecto**:

- `NotificationChannel` — para una futura integración compatible con WhatsApp.
- `RewardProvider` — para un futuro sistema de recompensas/anuncios.

Ambos con `performs_real_side_effects = False` y `authorized = False`. No se
implementa ninguna integración, no se inventan endpoints y no se añade ninguna
dependencia externa nueva salvo `python-multipart` (necesaria para que FastAPI
lea formularios HTML; sin ella los endpoints `Form(...)` fallan al arrancar).

---

## 3. Arquitectura

```
app/
  main.py            rutas HTTP: API + portal + panel
  sessions.py        NUEVO  sesiones firmadas y CSRF
  views.py           NUEVO  HTML del portal y del panel
  html.py            NUEVO  escape obligatorio
  public_portal.py   NUEVO  servicio del portal (token, consentimiento, retirada)
  integrations.py    NUEVO  seams para WhatsApp y recompensas
  domain.py          +PublicStatus, +RequestSource.PUBLIC_PORTAL
  db.py              +PublicSubmission
  ratelimit.py       +check_bucket/check_public_read/check_public_write
  config.py          +secreto de sesión, +límites públicos, +retención pública
  followers.py       +uid_exact en list_followers
```

`PublicSubmission` guarda `token_hash` (SHA-256, único, indexado), nunca el token.

---

## 4. Seguridad y privacidad

| Riesgo | Mitigación |
|---|---|
| XSS almacenado | Escape obligatorio en `app/html.py`; probado |
| CSRF | Token ligado a la sesión; obligatorio en cambios de estado |
| Fijación de sesión | La sesión se crea solo tras verificar credenciales |
| Enumeración | Sin ids secuenciales; búsqueda exacta; respuestas uniformes |
| Fuerza bruta | Límites por IP en portal y panel; mensajes genéricos |
| Fuga por cookie | `HttpOnly`, `SameSite=Lax`, `Secure` fuera de desarrollo |
| Secretos en cliente | HTML renderizado en servidor; sin claves en JS |
| CORS | No hay middleware CORS: solo mismo origen |
| Secretos por defecto | Producción exige `SESSION_SECRET` (≥32) y cookie `Secure` |

**Qué se guarda:** UID público, región declarada, estado, resultados medidos,
IP del intento, fechas y consentimiento.
**Cuánto:** los registros con consentimiento retirado se purgan pasada la ventana
(`public_retention_days`, 30 por defecto; `0` desactiva).
**Cómo se elimina:** retirada inmediata de datos personales en el momento;
purga física con `POST /api/public/purge` (rol admin).

---

## 5. Pruebas

| Conjunto | Resultado |
|---|---|
| Suite completa | **643 pasan** (592 base + 51 nuevas) |
| `tests/test_portal_admin.py` | 39 pruebas nuevas |
| `tests/test_integrations_seams.py` | 9 pruebas nuevas |
| `tests/test_api.py`, `test_security.py` | 3 pruebas actualizadas |
| bandit | 0 alto, 0 medio, 1 bajo (B311 preexistente, RNG del simulador) |
| `scripts/smoke.sh` | **SMOKE OK** — 63 comprobaciones contra servidor real |

Cobertura de la entrega solicitada: UID válido/inválido/fuente no disponible,
idempotencia, seguimiento y protección de datos ajenos, límites y abuso, roles,
revocación/eliminación/retención, estados vacíos y regresión completa.

### Verificación en vivo (servidor uvicorn real)

- Portal: creación → token de 43 caracteres → consulta `200` → retirada → token
  invalidado (`404`). Estado mostrado: `no_disponible`, nunca `confirmada`.
- Panel: login `303` con cookie `HttpOnly` → dashboard `200` con aviso
  `SIMULACION` → cambio de estado con CSRF válido `303` → sin CSRF `403`.
- XSS: `<script>alert(1)</script>` guardado como UID → **0 apariciones crudas**
  en la página, `&lt;scr` presente.

---

## 6. Limitaciones

1. **No hay proveedor autorizado.** El envío real está deshabilitado por diseño.
   El portal lo declara y no finge un envío.
2. **Sin verificación de likes reales** en el portal: los contadores aparecen
   solo si un lector los aporta.
3. **Límite por IP en memoria**: se reinicia con el proceso y no se comparte
   entre instancias. Para producción multi-instancia hace falta un almacén común.
4. **Sin migraciones formales**: se usa `create_all` + migraciones ligeras.
5. **Sin notificaciones ni recompensas**: solo los seams.
6. **`python-multipart` es una dependencia nueva** (imprescindible para formularios).
7. **El panel no tiene 2FA ni gestión de usuarios múltiples**: un único usuario
   administrador configurado por entorno.

---

## 7. Siguiente paso recomendado

1. Confirmar por escrito la autorización de un proveedor de likes real y
   registrar `authorization_reference` en su adaptador.
2. Sustituir el limitador en memoria por Redis (o equivalente) antes de
   desplegar más de una instancia.
3. Añadir 2FA al panel si va a quedar expuesto en Internet.
4. Conectar el seam `NotificationChannel` a la integración de WhatsApp cuando se
   verifiquen sus condiciones de uso.
