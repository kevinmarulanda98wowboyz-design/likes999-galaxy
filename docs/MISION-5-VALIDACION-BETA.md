# MISIÓN 5 — Validación end-to-end y preparación para beta (LIKES 999 GALAXY)

Fecha: 2026-10-27
Base: commit `4dc1a96` (Misión 4)
Estado: implementado, probado y verificado en vivo. **5 defectos reales**
encontrados y corregidos, cada uno con prueba de regresión.

---

## 1. Punto de partida comprobado

| Comprobación | Resultado |
|---|---|
| HEAD | `4dc1a96` (rama `master`) |
| Árbol de trabajo | limpio antes de empezar |
| Suite existente | 643 pruebas, todas verdes |
| Módulos previos | Gateway, Verification Engine, Follower Lab, portal y panel — intactos |

No se reconstruyó nada. Todo se añade encima de lo existente.

---

## 2. Método

La Misión 4 verificó los módulos por separado. La Misión 5 los recorre **como
los usaría una persona real**, contra un servidor vivo y una base de datos real.
Se recorrieron tres caminos:

- **Participante (B):** portal público, sin credenciales.
- **Administrador (C):** panel, con sesión, CSRF y caducidad.
- **Móvil (D):** las mismas páginas a 360, 390 y 400 px con Chromium headless.

Cada hallazgo se reprodujo antes de corregirse, y cada corrección lleva una
prueba que falla si el defecto vuelve.

---

## 3. Defectos encontrados y corregidos

### D-M5-1 — La IP del participante sobrevivía a la retirada de consentimiento

**Severidad:** media (privacidad, GDPR/LGPD).
**Dónde:** `app/public_portal.py::withdraw`.

Al retirar el consentimiento se borraban el UID, los contadores y el estado,
pero **la dirección IP se quedaba** en la fila. La IP es dato personal, y una
vez retirado el consentimiento no hay base legal para conservarla ligada a esa
fila: el limitador de abuso vive en memoria y se indexa por IP, no por fila, así
que no la necesita.

**Corregido:** `withdraw` pone `client_ip = ""`. Prueba de regresión añadida.

### D-M5-2 — El login del panel no tenía límite de intentos

**Severidad:** alta (autenticación).
**Dónde:** `app/main.py::admin_login_submit`.

Veinte intentos fallidos seguidos devolvían veinte `401`, sin freno: la
contraseña del panel se podía atacar a velocidad de red.

**Corregido:** nuevo `check_login_attempt` en `ratelimit.py`, con su variable
`LIKES999_ADMIN_LOGIN_ATTEMPTS_PER_HOUR`. Comprobado en vivo: los intentos 1–5
dan `401`; el 6.º devuelve **`429`** con «Demasiados intentos. Reintenta en 3600
segundos.»

### D-M5-3 — `X-Forwarded-For` falsificable reiniciaba los límites

**Severidad:** media (evasión de control).
**Dónde:** `app/main.py::_client_ip`.

La IP del cliente se tomaba de `X-Forwarded-For` **sin condiciones**. Como esa
cabecera la controla quien envía la petición, rotar su valor daba un cubo de
límite nuevo en cada intento y anulaba el límite de D-M5-2.

**Corregido:** ahora es opt-in mediante `LIKES999_TRUST_FORWARDED_FOR` (por
defecto `false`). Verificado con `--no-proxy-headers`: rotar la cabecera ya no
evade el límite (el 6.º intento sigue dando `429`). Nota: uvicorn, por su parte,
ya solo confía en `X-Forwarded-For` cuando viene de `127.0.0.1`; esta corrección
es una capa extra que no depende de ese detalle del servidor.

### D-M5-4 — `/docs` y `/openapi.json` exponían todo el mapa de rutas

**Severidad:** media (divulgación de información).
**Dónde:** `app/main.py` (construcción de `FastAPI`).

La documentación interactiva estaba servida sin autenticación y enumeraba las
43 rutas, incluidas las del panel de administración. No filtraba secretos, pero
le daba a un atacante el inventario completo.

**Corregido:** interruptor `LIKES999_ENABLE_API_DOCS`, desactivado por defecto
en producción. Prueba `TestApiDocsExposure` añadida.

### D-M5-5 — El panel desbordaba horizontalmente en móvil

**Severidad:** media (usabilidad).
**Dónde:** `app/views.py` (CSS y cabecera del panel).

Auditoría con Chromium headless a 360/390/400 px: las páginas `/admin`,
`/admin/participantes` y `/admin/solicitudes` tenían `scrollWidth` de 442–450 px
sobre un viewport de 360 px. La causa: `.row > *` no podía encogerse
(`min-width: auto`) y la fila de navegación usaba `flex: 0 0 auto`.

**Corregido:** `.row > * { min-width: 0 }`, la navegación puede encogerse y
envolverse. Tras la corrección, **cero desbordamiento** en las nueve
combinaciones de página × ancho.

### D-M5-6 — El despliegue en producción no arrancaba

**Severidad:** media (despliegue).
**Dónde:** `docker-compose.yml`.

`config.py` exige `LIKES999_SESSION_SECRET` en producción, pero el compose no la
pasaba: el contenedor habría muerto al arrancar. Verificado: sin la variable,
`validate_for_environment()` devuelve 1 problema; con ella, 0.

**Corregido:** el compose la exige y se documentó en `.env.example` y
`docs/BUILD.md`.

---

## 4. Verificaciones en vivo (extracto)

Todas contra un servidor uvicorn real y SQLite real.

| Comprobación | Resultado |
|---|---|
| El token se guarda solo como `sha256(token)` | el texto en claro no aparece en la BD |
| Consulta por UID en lugar de token | `404` (no hay enumeración) |
| Token desconocido o ya retirado | `404` |
| Retirada de consentimiento | `200`; UID, IP y contadores borrados; estado `deleted` |
| Segundo intento de retirada | `404` (idempotente) |
| Login con CSRF inválido | `403` |
| Caducidad de sesión (TTL=2 s) | `401` tras expirar |
| Escape XSS en el panel | sin `<script>` crudo; valor escapado presente |
| Estado del envío | `no_disponible`; nunca «Entrega confirmada» |
| Auditoría `bandit` sobre `app/` | 0 hallazgos medios o altos |

---

## 5. Pruebas y artefactos

| Artefacto | Qué hace |
|---|---|
| `backend/scripts/e2e_validate.py` | Recorre los caminos participante y admin contra un servidor vivo. **27/27 comprobaciones.** |
| `backend/scripts/mobile_audit.py` | Audita desbordamiento horizontal con Chromium por CDP. |
| `backend/scripts/smoke.sh` | Añadidas 8 comprobaciones de las defensas nuevas. |
| `backend/tests/test_portal_admin.py` | Pruebas de regresión de D-M5-1..4. |

| Métrica | Antes | Ahora |
|---|---|---|
| Pruebas | 643 | **649** |
| Smoke | OK | **OK** (con 8 comprobaciones nuevas) |
| E2E | no existía | **27/27** |

---

## 6. Estado de la beta

**Listo:** backend, portal, panel, límites, sesiones, retirada, auditoría,
despliegue reproducible y documentación. La suite completa está verde y las
pruebas de extremo a extremo pasan.

**Sigue bloqueado por diseño:** el envío real de likes. No existe un proveedor
autorizado (ver `docs/PROVIDER-AUTHORIZATION.md`), así que el sistema gestiona,
audita y muestra el estado `no_disponible`, y **no finge enviar**. Esto es una
decisión, no un fallo: la puerta `dispatch_allowed` rechaza por código cualquier
adaptador con efectos reales que no esté autorizado.

**Pendiente antes de exponer a Internet:**

1. Mover los límites en memoria a un almacén compartido (Redis) si se despliega
   más de una instancia.
2. 2FA para el panel (hoy hay un único usuario por entorno).
3. Revisión de privacidad del texto del portal por parte de quien opera el
   servicio.
