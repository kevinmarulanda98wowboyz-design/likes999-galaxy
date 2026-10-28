# Misión 11 — Auditoría de producto y mejora de la web (LIKES 999 GALAXY)

**Fecha:** 2026-10-28
**Alcance:** portal público y panel administrativo (web y móvil).
**Fuera de alcance (a propósito):** bot de WhatsApp, despliegue público, envío
real de likes, proveedores externos, nuevas dependencias.

> Regla de honestidad aplicada en todo el documento: solo se reporta lo que se
> observó ejecutando comandos. Lo que exige un teléfono o una URL pública se
> marca como **pendiente** y no se presenta como verificado.

---

## 1. Estado inicial y final del repositorio

### Inicial (antes de tocar nada)

| Dato | Valor observado |
|---|---|
| HEAD | `60b3b51e381dcc4e2722ce89413b35edfef30fc6` |
| Rama | `master` |
| Árbol | limpio (0 cambios) |
| Remoto | ninguno (`git remote -v` vacío) |
| Commit `60b3b51` presente | sí |
| Historial reciente | `60b3b51` → `0c1e40c` → `165d572` → `932ac57` → `18fb63a` |

Coincide con el estado esperado en el enunciado. No hubo diferencias que
obligaran a detenerse.

### Tecnología real encontrada

- **Backend:** Python + FastAPI, plantillas **renderizadas en servidor** en
  `backend/app/views.py` (una cadena de HTML con CSS embebido, sin framework de
  frontend, sin bundler, sin CDN). El escape obligatorio vive en
  `backend/app/html.py` (`esc`), y es la corrección de un XSS almacenado previo.
- **Portal público:** `/`, `/portal`, `/portal/solicitud`, `/portal/consulta`,
  `/portal/retirar`. Sin autenticación; límites por IP.
- **Panel administrativo:** `/admin`, `/admin/participantes`,
  `/admin/solicitudes`, `/admin/login`, `/admin/logout`. Sesión firmada en
  cookie `HttpOnly` + CSRF para las acciones; HTTP Basic para automatización.
- **Base de datos:** SQLite (`sqlite:///./likes999.db` por defecto; configurable).
- **Android:** Kotlin (APK 0.5.0). No se tocó en esta misión.
- **Proveedores:** solo `simulated` (`performs_real_side_effects = False`). El
  gate de despacho real está **cerrado por defecto** (`fail-closed`).

### Final

| Dato | Valor |
|---|---|
| Archivos modificados | `backend/app/views.py`, `backend/app/main.py`, `backend/tests/test_portal_admin.py` |
| Archivos nuevos | `docs/MISION-11-RESULTADO.md` |
| Documentos actualizados | `docs/LIMITATIONS.md`, `docs/SHA256SUMS.txt` |
| Envío real | sigue **desactivado** |
| Despliegue / push / remoto | **no realizados** |
| Commit final | ver §12 |

---

## 2. Auditoría de la web y problemas detectados

Se levantó un servidor real y aislado (puerto 18912, base desechable en
`/tmp`, `DRY_RUN=true`, UID sintéticos) y se inspeccionaron las páginas reales.

### Lo que ya estaba bien (no se tocó)

- **Separación portal / panel**: correcta. El portal no expone datos de terceros.
- **Escape HTML obligatorio** en todos los valores dinámicos (`esc`).
- **Consentimiento explícito** estricto (`consent == "true"`), retirada y borrado
  de UID e IP probados.
- **Tokens de 256 bits**, guardados solo como SHA-256, mostrados una sola vez;
  la consulta es por token, nunca por UID.
- **CSRF** en todas las acciones del panel; **límite de intentos** de login.
- **`viewport`** presente en todas las páginas; **CSS mobile-first** con reglas
  para objetivos táctiles (≥24 px, WCAG 2.5.8).
- **Estados honestos**: `no_disponible` cuando no hay proveedor; nunca se muestra
  "entrega confirmada" sin evidencia de contador antes/después.
- **Prevención de duplicados** en el backend: cooldown de 900 s por UID+región e
  índice único de idempotencia.

### Problemas detectados (reales, verificados)

| # | Problema | Evidencia | Gravedad |
|---|---|---|---|
| **A** | **No existía página de inicio.** `GET /` devolvía `404 {"detail":"Not Found"}`. Quien llegaba a la raíz veía JSON crudo. | `curl -w '%{http_code}' /` → `404` | Media (producto) |
| **B** | **Envío duplicado silencioso.** Un segundo envío del mismo UID+región se mostraba como **"Solicitud registrada"** con un token nuevo, y **no explicaba el motivo** del rechazo. El estado interno era `rechazada` (`duplicado_en_espera`), pero el participante no lo veía. | 2º POST → 200, estado `rechazada`, sin mensaje de motivo | Media (UX/confianza) |
| **C** | **Panel sin sesión devolvía JSON crudo.** Una navegación de navegador a `/admin` recibía `401 {"detail":"Autenticacion requerida."}` en vez del formulario de login. Inusable en móvil. | `curl -H 'Accept: text/html' /admin` → 401 JSON | Media (UX) |

Nota: **A** y **C** eran incoherencias entre lo que el backend permite y lo que
la interfaz ofrece, exactamente lo que la misión pide detectar.

### Comprobaciones que NO se pudieron ejecutar

- **Prueba en teléfono físico** (Redmi 15C): no hay dispositivo ni `adb` en este
  entorno. Documentada, no ejecutada.
- **Prueba desde otro dispositivo en red de confianza / URL pública**: requiere
  un despliegue autorizado, que no se hizo.

---

## 3. Mejoras aplicadas y justificación

Tres cambios pequeños, reversibles y probados. Ninguno añade dependencias.

### A. Página de inicio pública en `/`

- Nueva vista `views.landing()` y ruta `GET /`.
- Explica qué hace la plataforma **hoy**, enlaza a registro y consulta, y dice
  con claridad que **no hay entrega de likes disponible** mientras no exista
  proveedor autorizado.
- Reutiliza el CSS existente; añade solo un estilo de botón (`.btn`).
- **Por qué:** es el primer contacto del seguidor; un 404 JSON no comunica nada.

### B. Motivo real en solicitudes rechazadas

- `views.portal_submission()` acepta `rejection_reason` y, cuando el estado es
  `rechazada`, muestra "Solicitud no aceptada" con el motivo y **no** el mensaje
  de éxito.
- `main.py` pasa `row.error_message` en los dos puntos de llamada.
- **Por qué:** no mostrar la causa de un rechazo parece un fallo del sistema y
  rompe la confianza. El mensaje guardado es de cara al usuario (p. ej. "Espera
  900 segundos") y no revela detalle interno.

### C. Redirección a login para navegadores en el panel

- Excepción interna `PanelLoginRequired` + manejador que responde `303` a
  `/admin/login`.
- Se dispara **solo** cuando `Accept` contiene `text/html` (navegador). Los
  clientes de script (que envían `*/*`) siguen recibiendo el **401 JSON**, así
  que el contrato de la API no cambia.
- **Por qué:** el panel es de uso humano; en móvil, un JSON 401 no permite
  iniciar sesión.

### Lo que deliberadamente NO se cambió

- No se reescribió el CSS ni el código de seguridad (funciona y está probado).
- No se añadieron dependencias, JS, CDN ni framework de frontend.
- No se tocó la retención, el consentimiento ni el gate de envío real.
- No se tocó el APK (0.5.0) ni su versión.
- La versión del backend sigue en `0.4.0`: un cambio de versión no aportaba
  valor funcional aquí. **Recomendación** en §10.

---

## 4. Archivos modificados

| Archivo | Cambio |
|---|---|
| `backend/app/views.py` | +`landing()`, estilo `.btn`, `portal_submission(..., rejection_reason)` |
| `backend/app/main.py` | +ruta `GET /`, +`PanelLoginRequired` y su manejador, redirección de navegador en `_panel_user`, paso de `rejection_reason` |
| `backend/tests/test_portal_admin.py` | +3 clases de prueba (12 casos) para los cambios |
| `docs/LIMITATIONS.md` | entrada de la Misión 11 |
| `docs/MISION-11-RESULTADO.md` | este informe (nuevo) |
| `docs/SHA256SUMS.txt` | hashes regenerados |

Diff: 3 archivos de código, +203 / −5 líneas.

---

## 5. Comandos ejecutados y resultados reales

```text
# Estado
git rev-parse HEAD                      -> 60b3b51e381dcc4e2722ce89413b35edfef30fc6
git status --porcelain | wc -l          -> 0
git remote -v                           -> (vacío)

# Servidor aislado de inspección (puerto 18912, base /tmp, DRY_RUN=true)
curl -w '%{http_code}' /                -> 200 (antes: 404)
curl -w '%{http_code}' /portal          -> 200
curl -w '%{http_code}' /portal/consulta -> 200
curl -w '%{http_code}' /admin/login     -> 200
curl -H 'Accept: text/html' /admin      -> 303 -> /admin/login
curl -H 'Accept: */*' /admin            -> 401 (contrato sin cambios)

# Pruebas
python -m pytest tests/test_portal_admin.py -k Mission11  -> 12 passed
python -m pytest                                         -> 700 passed, 1 warning
bash backend/scripts/smoke.sh                            -> SMOKE OK
python scripts/e2e_validate.py                           -> 27 ok, 0 fallos
python scripts/beta_rehearsal.py                         -> 39 ok, 0 fallos
python -m bandit -r app -ll -f json                      -> 0 hallazgos

# Auditoría móvil (Chromium por CDP), 7 rutas x 3 anchos (360/390/400)
/ (nueva), /portal, /portal/consulta, /admin/login,
/admin, /admin/participantes, /admin/solicitudes
-> SIN DESBORDAMIENTO; 0 objetivos táctiles < 24px
```

Antes de los cambios: **688 passed**. Después: **700 passed** (688 + 12 nuevas),
sin regresiones.

---

## 6. Resultado del análisis de seguridad y regresiones

- **Bandit** (`-ll`): **0 hallazgos**.
- **Smoke, E2E y ensayo de beta**: todos en verde (17/17, 27/27, 39/39 bloques).
- **Regresiones comprobadas** (cubiertas por la suite y el smoke):
  - consentimiento explícito obligatorio;
  - aislamiento (no se puede consultar por UID ni ver datos ajenos);
  - retirada de consentimiento borra UID e IP;
  - tokens no predecibles y no reutilizables;
  - **envío real sigue bloqueado** (`no hay proveedor autorizado`).
- **Seguridad de los cambios:**
  - `/` reutiliza el mismo limitador público por IP que `/portal` (sin vía nueva
    de abuso).
  - El motivo de rechazo ya se guardaba; solo se muestra al propio titular.
  - La redirección del panel **no** debilita la autenticación: sin sesión válida
    el acceso sigue denegado; solo cambia la *forma* de la respuesta para
    navegadores. Los clientes no-navegador siguen viendo 401.
- No se bajó ningún control para hacer pasar una prueba.

---

## 7. Revisión de procesos residuales (Fase 6)

Se revisaron los PID indicados **antes** de actuar:

| PID | PPID | Comando | cwd | Puerto | Base de datos | `DRY_RUN` |
|---|---|---|---|---|---|---|
| 52605 | 1 (huérfano) | `uvicorn app.main:app` | `backend` | 18091 (loopback) | `/tmp/m6b/m.db` | true |
| 68323 | 1 (huérfano) | `uvicorn app.main:app` | `backend` | 18801 (loopback) | `/tmp/m8_live.db` | true |

- Identidad **inequívoca**: mismo proyecto (`app.main:app`), directorio de trabajo
  del proyecto, PPID=1 (pruebas abandonadas), bases **desechables en `/tmp`**,
  sin datos reales, y ninguna tarea activa dependía de ellos.
- Se detuvieron **solo esos dos** con `kill 52605 68323` (sin comandos generales
  sobre todos los procesos Python/Uvicorn). Tras la señal quedaron en estado
  `defunct` (zombi) y sus puertos dejaron de responder; `init` los recogerá.
- **No se borró ninguna base de datos ni carpeta temporal**: `/tmp/m6b/m.db` y
  `/tmp/m8_live.db` siguen en disco.
- El servidor de pruebas de esta misión (puerto 18912) también se detuvo.

---

## 8. Instrucciones para la prueba física desde Android

Se distinguen tres niveles. Solo el primero está cubierto por la automatización.

### 8.1 Pruebas automatizadas (hechas aquí, en este entorno)

```bash
cd backend && python -m pytest
bash scripts/smoke.sh
python scripts/e2e_validate.py
python scripts/beta_rehearsal.py
python scripts/mobile_audit.py http://127.0.0.1:8000
```

La auditoría móvil usa Chromium por CDP y ya verifica 360/390/400 px en todas
las rutas. **No sustituye** a un teléfono real.

### 8.2 Prueba local desde el navegador del teléfono (sin URL pública)

1. Levanta el backend escuchando en la red local (modo de prueba, sin cambiar
   `DRY_RUN`):
   ```bash
   cd backend
   export LIKES999_DRY_RUN=true
   export LIKES999_API_KEY_PEPPER="pepper-de-prueba-al-menos-16-chars"
   export LIKES999_ADMIN_USERNAME=admin
   export LIKES999_ADMIN_PASSWORD="clave-de-prueba"
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
2. Averigua la IP local del equipo (`hostname -I` o `ip addr`).
3. En el teléfono, **en la misma red Wi-Fi de confianza**, abre
   `http://<IP-LOCAL>:8000/`.
4. Recorre: inicio → registrar (UID sintético) → guardar token → consultar →
   retirar. Marca cada paso en `docs/ANDROID-TEST-CHECKLIST.md`.

> Esto expone el backend a **tu red local**, no a Internet. No lo hagas en una
> red pública.

### 8.3 Prueba desde otro dispositivo o con URL pública

Requiere un **despliegue autorizado** con HTTPS, proxy inverso y gestión de
secretos (§9, Fase futura 2). **No se hizo.** No expongas el backend directamente
a Internet ni desactives autenticación para facilitar la prueba.

> **La prueba física solo se considera completada cuando la persona operadora la
> realiza en el Redmi 15C y reporta el resultado.** Aquí no se ejecutó.

---

## 9. Hoja de ruta actualizada

### Fase futura 1 — Web (casi completa)

- [x] Página de inicio pública con propósito y estado honestos.
- [x] Registro con consentimiento, confirmación sin prometer entrega.
- [x] Acceso privado por token; consulta solo de lo propio.
- [x] Retirada y borrado.
- [x] Mensajes claros para servicio no disponible, errores y repetidos.
- [ ] **Prueba física** en Android (operador).
- [ ] Revisión de accesibilidad con lector de pantalla (no ejecutada).
- [ ] Página de privacidad con **datos de contacto reales del responsable**
      (no se inventan; pendiente de que el operador los aporte).

### Fase futura 2 — Entorno de prueba

Antes de cualquier despliegue público: HTTPS, proxy inverso de confianza
(`trust_forwarded_for` solo tras él), gestión de secretos, copias y restauración
(ver `docs/BACKUP-POLICY.md`), registros, actualizaciones y controles
administrativos. **No asumir que un servidor local es alcanzable fuera de la red
del operador.**

### Fase futura 3 — Beta privada

Bloqueada hasta: (a) pasar la prueba física y (b) cerrar los criterios de
`docs/BETA-READINESS.md`. La invitación debe decir qué se prueba, qué datos se
guardan, cómo retirar el consentimiento y que **no hay entrega real** mientras no
exista proveedor autorizado. Sin invitaciones automáticas ni recolección de datos
de grupos de WhatsApp.

### Fase futura 4 — Bot de WhatsApp

Evaluar primero opciones **oficiales** (WhatsApp Business Platform): requisitos,
costes, permisos, políticas y alojamiento. El bot debe usar **el mismo backend**
y las mismas reglas de negocio. Prohibido: sesiones de WhatsApp Web extraídas,
credenciales personales o mecanismos que evadan controles de la plataforma.

### Fase futura 5 — Likes reales

Investigar un proveedor **autorizado y verificable** (condiciones de uso, costes,
límites, privacidad, fiabilidad, pruebas de entrega). No habilitar envíos reales
sin autorización y evidencia de entrega. Si no hay vía viable, mantener el
producto como **gestor de solicitudes** y comunicar la limitación.

### Fase futura 6 — Crecimiento y sostenibilidad

Solo tras validar el producto: analítica respetuosa con la privacidad, costes de
operación, monetización transparente y escalabilidad. Nada de anuncios, pagos,
recompensas o referidos sin analizar antes sus implicaciones.

---

## 10. Riesgos pendientes y decisión sobre el siguiente paso

### Riesgos / limitaciones vigentes

1. **Prueba física Android pendiente** (bloqueo principal para la beta).
2. **Sin proveedor autorizado**: el envío real seguirá bloqueado; el producto es
   un gestor de solicitudes, y así se comunica.
3. **Sin página de privacidad con contacto real** del responsable (no se
   inventan datos; los debe aportar el operador).
4. **Limitador por IP en memoria** y **sesiones sin almacén revocable**: aceptable
   para prototipo; requiere almacén compartido antes de escalar.
5. **SQLite** no es adecuado para producción concurrente.
6. **Versión del backend** (`0.4.0`) no refleja el cambio: recomendación menor,
   sin impacto funcional.

### Recomendación del siguiente paso

No abrir la beta todavía. El siguiente paso de mayor valor y menor riesgo es la
**prueba física en el Redmi 15C** usando el checklist existente, porque es el
único control que no se puede automatizar y el que más desbloquea. Después,
aportar los datos de contacto reales y una página de privacidad mínima.

No iniciar la Misión 12 automáticamente.

---

## 11. Resumen corto

- **Qué funciona:** portal de registro y seguimiento por token, retirada y
  borrado, panel con sesión+CSRF, límites, y bloqueo del envío real. Suite de
  **700 pruebas** en verde, smoke/E2E/ensayo OK, Bandit limpio.
- **Qué se mejoró:** (A) página de inicio pública en `/` (antes 404 JSON);
  (B) el motivo real en solicitudes rechazadas (antes se veía como "registrada");
  (C) navegación de navegador sin sesión en el panel va al login (antes JSON 401).
- **Qué no se pudo verificar:** prueba en teléfono físico, prueba en red de
  confianza / URL pública, accesibilidad con lector de pantalla.
- **Qué debe hacer el operador:** probar en el Redmi 15C con el checklist, aportar
  datos de contacto para privacidad, y decidir la política de copias. Los dos
  procesos `uvicorn` residuales ya fueron detenidos.
- **¿Sigue bloqueado para beta?** **Sí.** Falta la prueba física y cerrar los
  criterios de `docs/BETA-READINESS.md`.
- **Commit final y árbol:** ver §12 (commit de cierre, árbol limpio).

---

## 12. Commit final

| Dato | Valor |
|---|---|
| Commit de contenido de la misión | `9d9ff5c08e785b167e07fd71e82a82266341d606` |
| Commit de registro del informe | `a00aaeab12c05515efacc865b031499953174abb` |
| HEAD final de la rama | el último commit de `master` (incluye solo la actualización de este informe) |
| Rama | `master` |
| Árbol tras el commit | limpio (0 cambios) |
| Remoto | ninguno (sin `push`, sin despliegue) |
| HEAD previo | `60b3b51` (Misión 10) |

