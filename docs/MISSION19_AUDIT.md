# MISIÓN 19 — Auditoría técnica, endurecimiento y consolidación del núcleo

**Proyecto:** LIKES 999 GALAXY
**Fecha:** 2026-10-28
**Rama de trabajo:** `audit/m19-nucleo`
**Commit de referencia (preservado, sin cambios):** `3f3fed79bbcef7193c25375ef8f5ee8d21ccff9f`
**Estado general:** APROBADO CON PENDIENTES

---

## 1. Resumen ejecutivo

Se inspeccionó el repositorio real, se ejecutó la suite completa y las pruebas
del paquete Termux, se auditaron las áreas de privacidad, consentimiento, red,
base de datos y proveedor, y se aplicaron cinco correcciones justificadas por
hallazgos reproducibles, cada una con su prueba de regresión.

No se desplegó, publicó ni subió nada. No hay remotos. El envío real de likes
sigue desactivado (`dry_run = true`) y el servidor móvil sigue limitado a
loopback. No existe ningún proveedor autorizado, y el sistema lo declara.

Resultado de pruebas: **806 aprobadas, 0 fallidas** (794 de base + 12 nuevas).
Análisis estático (bandit): **0 hallazgos medio/alto**.

---

## 2. Fase cero — preservación y mapa

- Directorio real: `/workspace/project`.
- Rama de auditoría: `audit/m19-nucleo` (creada desde `master`).
- Commit de referencia preservado: `3f3fed79bbcef7193c25375ef8f5ee8d21ccff9f`.
- Árbol limpio al empezar. Sin remotos configurados (`git remote -v` vacío).
- No se añadieron remotos, no se hizo push.

### Inventario: dos superficies distintas

| Superficie | Contenido | Uso |
|---|---|---|
| **Backend completo** (`backend/app/`, `backend/tests/`, `android/`, `deploy/`, `docker/`) | FastAPI, panel admin, API, WhatsApp, Discord | Desarrollo y despliegue completo |
| **Paquete Termux** (`packaging/termux/`, `backend/scripts/portal_server.py`, `backend/scripts/portal_selftest.py`, 21 módulos `app/`) | Portal público mínimo, stdlib + SQLAlchemy | Prueba física en el teléfono |

El paquete Termux contiene **solo** el cierre de importación del portal público.
No incluye el panel admin, la API ni la documentación interactiva: no es que
estén bloqueados, es que no están registrados.

No se incluyeron bases de datos, credenciales ni tokens reales en la copia de
auditoría. `backend/likes999.db` (base de desarrollo) no se tocó.

---

## 3. Fase uno — auditoría de seguridad

### 3.1 Privacidad y aislamiento — SIN HALLAZGOS

| Comprobación | Evidencia | Estado |
|---|---|---|
| Consulta solo con el propio token | `public_portal.get_by_token` busca por `token_hash`; no hay acceso por id | OK |
| Tokens con entropía suficiente | `secrets.token_urlsafe(32)` = 256 bits | OK |
| Tokens no en texto plano | Se guarda solo `sha256(token)` (`token_hash`) | OK |
| Token ajeno no revela existencia | Token inexistente, vacío y retirado devuelven el mismo `None` → 404 idéntico | OK |
| Retirada invalida el token | `erase_submission` marca `state="deleted"`; `get_by_token` lo excluye | OK |
| Retirada idempotente y segura ante concurrencia | Borra campos personales en todas las tablas; repetible | OK |
| No se puede enumerar por UID | No existe ruta pública que liste por UID | OK |
| Logs sin datos personales innecesarios | **HALLAZGO F-M19-1** (ver abajo), corregido | Corregido |

### 3.2 Consentimiento y validación — SIN HALLAZGOS

| Comprobación | Evidencia | Estado |
|---|---|---|
| Consentimiento estricto | `create_submission` exige `consent is not True` → rechaza `"yes"`, `"on"`, `1`, truthy | OK |
| UID estricto | `normalize_uid` solo dígitos, longitud acotada, rechaza bool/float/objeto | OK |
| Región estricta | `normalize_region` contra `allowed_regions`; no se presentan como verificadas | OK |
| Errores sin trazas ni rutas internas | `views.error_page` escapa todo; sin traceback al cliente | OK |

### 3.3 Red y superficie de ataque — UN HALLAZGO (BAJO)

| Comprobación | Evidencia | Estado |
|---|---|---|
| Loopback por defecto | `portal_server.py` rechaza cualquier host distinto de loopback (`SystemExit`) | OK |
| Ningún script cambia a 0.0.0.0 | Cero apariciones de `0.0.0.0` en el paquete (verificado en el ZIP) | OK |
| Rutas admin/API/docs ausentes | No registradas → 404 en vivo | OK |
| CORS | No hay middleware CORS; sin cabeceras CORS en respuestas | OK |
| Límite de peticiones por proceso | Documentado como limitación conocida en `ratelimit.py` | Documentado |
| IP no falsificable | `X-Forwarded-For` ignorado salvo `trust_forwarded_for` (off por defecto) | OK |
| Cookie/CSRF | Solo en el panel admin completo, no en el paquete móvil | N/A en móvil |
| Cabeceras de endurecimiento | **HALLAZGO F-M19-6** (faltaban X-Frame-Options y CSP), corregido | Corregido |

### 3.4 Base de datos y persistencia — SIN HALLAZGOS

| Comprobación | Evidencia | Estado |
|---|---|---|
| Transacciones e idempotencia | `begin_immediate` + índice único parcial sobre `idempotency_key` | OK |
| Restricciones de unicidad | `token_hash` único; índice parcial de idempotencia | OK |
| Rutas públicas no exponen la BD | `/health` devuelve `"database": "<oculto>"` | OK |
| Restauración sin sobrescritura | `backup_db.py::restore` rechaza un destino existente | OK |
| Retención y limpieza | `purge_*` idempotentes; `dry_run` cuenta sin borrar | OK |

### 3.5 Proveedor y veracidad — SIN HALLAZGOS

| Comprobación | Evidencia | Estado |
|---|---|---|
| El simulado no puede pasar por real | `performs_real_side_effects=False`; `dispatch_allowed` lo trata como no-real | OK |
| `dry_run` forzado en el servidor | `portal_server.py` impone `LIKES999_DRY_RUN=true` y `PROVIDER=simulated`, o no arranca | OK |
| `NO_DISPONIBLE` honesto | `has_authorized_provider()` → falso sin proveedor autorizado; la página lo dice | OK |
| Ningún mensaje afirma entrega sin evidencia | `service.submit_request` decide por contador antes/después, no por `success:true` | OK |

### 3.6 Hallazgos y gravedad

| ID | Gravedad | Descripción | Evidencia | Estado |
|---|---|---|---|---|
| **F-M19-1** | MEDIA | `log_message` escribía la query string completa; un token en `?token=...` quedaba en el log en texto plano | Prueba en vivo: `[portal] 127.0.0.1 GET /portal/consulta?token=SECRET...` apareció en el log | Corregido |
| **F-M19-2** | MEDIA | La puerta de bandit escaneaba solo `backend/app`; 10 hallazgos MEDIOS en `backend/scripts` (8 B310, 2 B608) nunca se examinaban | `bandit -r scripts` los listaba; la puerta no | Corregido |
| **F-M19-3** | MEDIA (riesgo real BAJO) | SQL construido con f-string en `verify_m13_privacy.py:173` (UID interpolado) | bandit B608 | Corregido |
| **F-M19-4** | BAJA | SQL con nombre de tabla interpolado en `verify_m14_purge.py` | bandit B608 | Corregido |
| **F-M19-5** | BAJA | `urlopen` sin `nosec` justificado en 8 sitios de scripts de verificación | bandit B310 | Corregido |
| **F-M19-6** | BAJA | El portal no enviaba `X-Frame-Options` ni `Content-Security-Policy` | `curl -D -` en vivo | Corregido |

Ninguno de los hallazgos permite enviar likes reales, leer datos de terceros ni
eludir un control del juego. F-M19-1 y F-M19-2 son los de mayor peso: el primero
persistía un secreto; el segundo dejaba ciego al control de calidad.

---

## 4. Fase dos — pruebas ejecutadas

| Conjunto | Comando | Resultado |
|---|---|---|
| Suite completa (antes) | `python -m pytest -q` | 794 aprobadas, 0 fallidas |
| Suite completa (después) | `python -m pytest -q` | **806 aprobadas, 0 fallidas** |
| Paquete Termux M17+M18 | `pytest tests/test_m17_*.py tests/test_m18_*.py` | 38 aprobadas |
| Nuevas M19 | `pytest tests/test_m19_*.py` | 12 aprobadas |
| Self-test en vivo (paquete) | `python portal_selftest.py` | 26 ok, 0 fallos |
| Puerta bandit (alcance ampliado) | `python scripts/bandit_gate.py` | 0 medio/alto, 29 bajos justificados |
| Manifest del paquete | `sha256sum -c MANIFEST.txt` | 29 OK, 0 fallos |

No se debilitó, omitió ni marcó como aprobada ninguna prueba. La única prueba
descartada durante el desarrollo fue un regex propio que resultó frágil (daba
falsos positivos sobre `sys.path.insert` y `dict.update`); se sustituyó por la
comprobación autoritativa de bandit y se documentó el motivo en el test.

### Analizadores estáticos

- **bandit**: 0 medio/alto en `backend/app` + `backend/scripts`.
- No disponibles en este entorno (no instalados, no se instalaron): `ruff`,
  `mypy`, `flake8`, `pip-audit`, `shellcheck`. No se declara haberlos ejecutado.

---

## 5. Fase tres — correcciones aplicadas

Todas son cambios pequeños, revisables, con prueba de regresión.

1. **`portal_server.py`** — `log_message` registra solo la ruta (`urlparse(path).path`),
   nunca la query string. *Regresión:* `test_m19_hardening.py::TestLogHasNoQueryString`.
2. **`portal_server.py`** — `_send` añade `X-Frame-Options: DENY` y una CSP
   restrictiva (`default-src 'none'; style-src 'unsafe-inline'; ...`), válida
   porque las páginas no tienen scripts ni recursos externos.
   *Regresión:* `TestSecurityHeaders`.
3. **`verify_m13_privacy.py`** — `rows()` acepta parámetros; la consulta del UID
   duplicado usa `?` en vez de f-string. *Regresión:* `TestSqlFindingsFixed`.
4. **`verify_m14_purge.py`** — `_counts()` usa sentencias explícitas por tabla,
   sin interpolar nombres. *Regresión:* `TestSqlFindingsFixed`.
5. **`bandit_gate.py`** — alcance por defecto `backend/app` **y** `backend/scripts`;
   conjunto explícito de hallazgos bajos conocidos; `KNOWN_MEDIUM` para
   exenciones puntuales. *Regresión:* `test_m19_bandit_gate.py`.
6. **`nosec B310` justificado** en los 8 `urlopen` de loopback de los scripts de
   verificación (mismo precedente que `portal_selftest.py`).

No se rediseñó la interfaz. No se añadieron dependencias. No se cambió el
esquema de base de datos. No se cambió el comportamiento del usuario.

---

## 6. Fase cuatro — compatibilidad Termux / Android

| Comprobación | Resultado |
|---|---|
| Rutas funcionan desde `$HOME` en Termux | `start.sh` usa `$HOME/likes999-termux.db`; el runner resuelve `app` desde su propia ruta | OK |
| Sin rutas absolutas del entorno OpenHands | Cero apariciones de `/workspace`, `/home/openhands` en el paquete | OK |
| Inicio/parada predecibles | `start.sh` detecta puerto ocupado; `stop.sh` usa `pgrep -f portal_server.py` (no "python") | OK |
| Los scripts no borran datos accidentalmente | `cleanup.sh` borra solo `likes999-termux.db`, `-wal`, `-shm` y el log | OK |
| BD de prueba separada de datos futuros | Nombre dedicado `likes999-termux.db`, distinto de la de desarrollo | OK |
| Manifest reproducible | Dos builds consecutivos dan el mismo SHA-256 (`3dda7f3b...`) | OK |
| Hashes corresponden al contenido final | 29/29 OK tras extraer | OK |
| No requiere root | Solo Python + SQLAlchemy de rueda pura; sin permisos especiales | OK |
| Interfaz usable en móvil | CSS con `@media(max-width:640px)`, `viewport`, objetivos táctiles ≥24px | OK |

**No se declara que el nuevo paquete haya sido probado físicamente en Android.**
Solo puede afirmarlo el usuario tras instalarlo y ejecutarlo. Lo verificado aquí
es: el paquete se extrae, arranca, responde, pasa el self-test y aplica las
correcciones, todo dentro de este entorno.

---

## 7. Entregables

| # | Entregable | Ubicación |
|---|---|---|
| 1 | Informe de auditoría | `docs/MISSION19_AUDIT.md` (este archivo) |
| 2 | Informe de pruebas | `docs/MISSION19_TEST_REPORT.md` |
| 3 | Correcciones + regresión | `backend/scripts/portal_server.py`, `verify_m13_privacy.py`, `verify_m14_purge.py`, `bandit_gate.py`, `tests/test_m19_*.py` |
| 4 | Manifest actualizado | dentro del ZIP (`MANIFEST.txt`) |
| 5 | ZIP de prueba nuevo | `dist/LIKES999-termux-portal.zip` |
| 6 | SHA-256 del ZIP | ver abajo |
| 7 | Instrucciones de actualización desde Android | `docs/MISSION19_TEST_REPORT.md` §Actualización |
| 8 | Riesgos pendientes | §9 de este informe |

**SHA-256 del paquete final:**
`3dda7f3b6dd0b10d1fe01a99539603cc7da66c56764a0860f3127e79144b1f89`
(84 929 bytes, 30 archivos)

El SHA-256 anterior (`f29e9c63...`) corresponde a la copia que el usuario ya
probó. **Esa copia no debe modificarse**: el ZIP nuevo es un archivo aparte.

---

## 8. Qué se comprobó y qué queda pendiente

**Comprobado aquí:** todo lo de las secciones 3, 4 y 6, con los comandos y
resultados del informe de pruebas. Las correcciones están cubiertas por pruebas
que pasan.

**Pendiente (no verificable en este entorno):**

1. Instalación y ejecución del ZIP nuevo en el Redmi (solo el usuario).
2. Capturas de la interfaz en el navegador móvil.
3. Confirmación de que `/admin`, `/api`, `/docs` siguen en 404 en el dispositivo.
4. Prueba de integración con un proveedor real: **imposible**, no hay proveedor
   autorizado. Sin él, no hay prueba real consentida con antes/después.
5. Cabeceras de seguridad del panel admin completo (fuera del alcance móvil de
   esta misión; el backend completo no se auditó a fondo aquí).

---

## 9. Riesgos pendientes

| Riesgo | Severidad | Nota |
|---|---|---|
| No hay proveedor autorizado | Alta (para el objetivo de "enviar likes") | Bloqueante del objetivo principal; el sistema es honesto al respecto |
| Límite de peticiones por proceso | Baja | Tras varios workers el límite efectivo se multiplica; requiere Redis (documentado) |
| Verificación de contador autoinformada | Media | El proveedor simulado declara `INDEPENDENT_VERIFICATION`; un proveedor real debe aportar una lectura independiente o el resultado queda `no_confirmado` |
| Identidad del responsable de privacidad sin rellenar | Media | Bloquea la beta pública por diseño; no se inventa identidad legal |
| `ruff`/`mypy`/`pip-audit` no ejecutados | Baja | No instalados; no se declara haberlos corrido |
| Cobertura del escáner limitada a app+scripts | Baja | `backend/tests` y `android/` no pasan por bandit |

---

## 10. Recomendación técnica

**Siguiente paso:** actualizar el paquete en el Redmi con el ZIP nuevo (siguiendo
las instrucciones del informe de pruebas), preservando la copia anterior, y
devolver evidencia (capturas y el 404 de las rutas administrativas). Con eso se
cierra el criterio 8 de la misión.

En paralelo, y como trabajo de fondo: seguir buscando un proveedor con
autorización verificable. Mientras no exista, el valor del sistema es un núcleo
fiable, privado y honesto —no una promesa de entrega— y así debe presentarse.
