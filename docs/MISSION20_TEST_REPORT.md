# MISIÓN 20 — Informe de pruebas

**Proyecto:** LIKES 999 GALAXY
**Fecha:** 2026-10-28
**Rama:** `audit/m20-admin`
**Referencia estable preservada:** `b96a6d440dfe910e2ef276c86c493b2737d20ab8`

Todos los comandos se ejecutaron en este entorno (Debian, Python 3.13, `.venv`
del proyecto). Ninguno sale a Internet, ninguno envía likes reales, ninguno toca
la base de datos de desarrollo `backend/likes999.db` (las pruebas usan SQLite
temporal).

---

## 1. Línea base (antes de tocar nada)

```
$ cd backend && ../.venv/bin/python -m pytest
806 passed, 1 warning in 85.22s
```

806 aprobadas, 0 fallidas. La única advertencia es de FastAPI/Starlette sobre
`httpx` (`StarletteDeprecationWarning`), preexistente y ajena a esta misión.

---

## 2. Reproducción de hallazgos (antes de corregir)

Se condujo la aplicación real con `TestClient` (pila ASGI real, login de cookie
real, CSRF real).

### F-M20-1 — sin cabeceras de seguridad

```
/            -> XFO: None  CSP: (vacio)  XCTO: None  RP: None
/portal      -> XFO: None  CSP: (vacio)  XCTO: None  RP: None
/privacidad  -> XFO: None  CSP: (vacio)  XCTO: None  RP: None
/health      -> XFO: None  CSP: (vacio)  XCTO: None  RP: None
/admin/login -> XFO: None  CSP: (vacio)  XCTO: None  RP: None
```

### F-M20-2 — logout no revoca el token

```
login: 303, token capturado
POST /admin/logout (CSRF correcto) -> 303
GET /admin con el token capturado (cliente limpio) -> 200   <-- sesión viva
```

### F-M20-3 — lecturas JSON sin tope

`/api/requests`, `/api/requests/{id}`, `/api/requests/{id}/events`, `/api/metrics`
y `/api/verification/observations` exigían rol `VIEWER` pero **no** pasaban por
`admin_read_guard`. `/api/followers` sí lo hacía. Confirmado leyendo las
dependencias de cada ruta.

### Controles que ya estaban bien (comprobados, sin hallazgo)

```
GET /admin (Accept: text/html) sin sesion -> 303 -> /admin/login
GET /admin (sin Accept html) sin sesion   -> 401, WWW-Authenticate: Basic
POST /admin/participantes/1/revoke sin sesion -> 401
POST /admin/logout sin CSRF               -> 403
OPTIONS /api/requests con Origin evil     -> 405, sin Access-Control-Allow-Origin
3 logins fallidos                         -> 401, 401, 401 (mensaje generico)
set-cookie de login -> HttpOnly; SameSite=lax; Path=/admin; Max-Age=3600
```

---

## 3. Correcciones y verificación (después)

### F-M20-1 — cabeceras de seguridad

```
/            -> XFO: DENY  XCTO: nosniff  RP: no-referrer  CSP: si
/admin/login -> XFO: DENY  XCTO: nosniff  RP: no-referrer  CSP: si
/health      -> XFO: DENY  XCTO: nosniff  RP: no-referrer  CSP: si
```

### F-M20-2 — revocación en logout

```
GET /admin con el token tras logout -> 401   (revocado)
POST /admin/logout sin CSRF -> 403 y el token sigue valido
```

### F-M20-3 — tope en lecturas JSON

Con `admin_reads_per_hour=3`: `/api/requests` devuelve `200, 200, 200, 429, 429`.
`/api/metrics`, `/api/requests/{id}` y `/api/verification/observations`
comparten presupuesto y devuelven `429` con `detail.code = "limite_lecturas"`.

---

## 4. Pruebas de regresión nuevas

Archivo: `backend/tests/test_m20_admin_audit.py` (14 pruebas).

```
$ ../.venv/bin/python -m pytest tests/test_m20_admin_audit.py -q
..............                                                           [100%]
14 passed, 1 warning in 2.00s
```

Cobertura por hallazgo:

- **F-M20-1** (`test_every_response_carries_hardening_headers` sobre 5 rutas,
  `test_headers_present_on_error_and_redirect_responses`,
  `test_api_json_response_also_carries_headers`,
  `test_handler_can_override_a_default_header`): las cabeceras viajan en páginas,
  redirecciones, `401` y JSON; el middleware no pisa una cabecera puesta a
  propósito.
- **F-M20-2** (`test_logout_revokes_the_session_token`,
  `test_logout_without_csrf_is_refused_and_does_not_revoke`,
  `test_revoke_ignores_malformed_and_forged_tokens`): el logout revoca; un logout
  forjado no invalida; entradas malformadas no envenenan el registro.
- **F-M20-3** (`test_request_list_is_rate_limited_like_followers`,
  `test_metrics_and_observation_history_are_rate_limited`): los endpoints JSON
  respetan el tope y comparten el mismo código de error.
- **Guarda anti-regresión** (`test_dry_run_stays_on_and_simulated_provider_cannot_confirm`):
  `dry_run` sigue activo y una solicitud no se presenta como confirmada.

---

## 5. Suite completa

```
$ ../.venv/bin/python -m pytest
820 passed, 1 warning in 86.97s
```

820 aprobadas (806 de base + 14 nuevas), 0 fallidas, 0 errores.

---

## 6. Análisis estático

```
$ ../.venv/bin/python scripts/bandit_gate.py
...
OK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.

$ ../.venv/bin/python -m bandit -q -r app scripts -f json
total: 29  {'LOW': 29}
```

0 hallazgos medio/alto. Los 29 bajos son los ya conocidos y justificados en M19
(B105 en constantes de prueba, B404/B603 en scripts que lanzan subprocesos
controlados, etc.). No se introdujo ningún hallazgo nuevo.

---

## 7. Verificadores de misión anteriores

```
$ ../.venv/bin/python scripts/verify_m13_privacy.py ; echo rc=$?
RESULTADO: OK
rc=0

$ ../.venv/bin/python scripts/verify_m14_purge.py ; echo rc=$?
RESULTADO: OK
rc=0
```

Ambos verificadores siguen en verde tras los cambios.

---

## 8. Limitaciones de esta evidencia

- No se ejecutó un despliegue multi-worker ni con Redis: la coherencia entre
  workers del registro de revocación y del limitador es una **limitación
  declarada**, no un fallo medido (no hay infraestructura externa permitida).
- No se probó sobre HTTPS real, así que `Strict-Transport-Security` no se añadió
  ni se midió.
- No se ejecutaron rutinas de backup (fuera de alcance; solo se revisó la
  política).

---

## 9. Cómo reproducir

```bash
cd /workspace/project/backend

# Suite completa
../.venv/bin/python -m pytest

# Solo las pruebas de la Misión 20
../.venv/bin/python -m pytest tests/test_m20_admin_audit.py -v

# Puerta de análisis estático
../.venv/bin/python scripts/bandit_gate.py

# Verificadores de privacidad y purga
../.venv/bin/python scripts/verify_m13_privacy.py
../.venv/bin/python scripts/verify_m14_purge.py
```
