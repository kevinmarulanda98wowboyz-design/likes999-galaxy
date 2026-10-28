# MISIÓN 15 — Auditoría de preparación para beta y plan de ejecución

**Proyecto:** LIKES 999 GALAXY (backend 0.4.0 · APK 0.5.0)
**Fecha:** 2026-10-28
**Commit base auditado:** `be82673` (Misión 14)
**Autores (roles):** arquitecto senior · ingeniero de seguridad · responsable de QA
**Estado del envío real:** **bloqueado** (único proveedor `simulated`)

> Este documento responde a una sola pregunta: **¿está el sistema listo para
> invitar voluntarios a una beta privada, y cómo se ejecuta esa beta paso a
> paso?** Se apoya en la inspección del repositorio, la ejecución de la suite y
> las pruebas operativas, todas reproducibles con los comandos de §9. No
> sustituye a los informes de misión; los verifica.

---

## 0. Respuesta corta

**El software está listo; la beta sigue BLOQUEADA por dos comprobaciones
humanas y dos operativas, ninguna dependiente de terceros.** La auditoría
encontró y corrigió **dos defectos reales** (uno de privacidad, uno de
evidencia de QA). Con las correcciones, la suite sube a **747 pruebas** y todos
los ensayos pasan.

| Bloqueo | Tipo | ¿Depende de terceros? |
| --- | --- | --- |
| Prueba física en un Android real (Redmi 15C) | Verificación humana | No |
| Confirmar la política de copias | Decisión del operador | No |
| Hoja de invitación para voluntarios | Redacción | No |
| Identidad del responsable de datos | Decisión legal/operativa | No |

Si la beta se plantea **solo como gestión y seguimiento** (sin entrega de
likes), estos cuatro puntos son lo único pendiente. Si se pretenden **likes
reales**, falta además un proveedor autorizado, que **no existe** (ver
`docs/PROVIDER-AUTHORIZATION.md`).

---

## 1. Alcance y método

**Qué se auditó.** El repositorio en `be82673`, su suite de pruebas, sus
ensayos operativos y su documentación de preparación
(`BETA-READINESS.md`, `SECURITY-REVIEW.md`, `ANDROID-TEST-CHECKLIST.md`,
`BACKUP-POLICY.md`, `LIMITATIONS.md`, `PROVIDER-AUTHORIZATION.md`).

**Cómo.** Cuatro ángulos, en este orden:

1. **Arquitectura y contrato** — rutas, separación de proveedores, máquina de
   estados, idempotencia, control de duplicados.
2. **Seguridad y privacidad** — autenticación de rutas, CSRF, sesión, borrado
   de datos, límites, exposición de secretos.
3. **QA y evidencia** — ¿los "OK" de los ensayos prueban lo que dicen probar?
4. **Operación** — compilación del APK, despliegue, purga, copias.

**Qué no se hizo, por diseño.** No se envió ningún like real; no se contactó a
ningún proveedor; no se desplegó ni se hizo *push* a ningún remoto; no se
tocaron datos de terceros. Todos los UID usados son sintéticos.

---

## 2. Estado verificado (con evidencia)

Todo lo de esta tabla se ejecutó en este entorno y es reproducible.

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Suite completa | `pytest` | **747 passed**, 1 aviso |
| Humo contra servidor real | `bash scripts/smoke.sh` | **SMOKE OK** |
| Validación end-to-end | `python scripts/e2e_validate.py` | **27 ok, 0 fallos** |
| Ensayo de beta | `python scripts/beta_rehearsal.py` | **39 ok, 0 fallos** |
| Gate de seguridad | `python scripts/bandit_gate.py` | **sin hallazgos medio/alto** |
| Dependencias | `pip-audit -r requirements.txt` | **0 vulnerabilidades** |
| Evidencia de privacidad | `python scripts/verify_m13_privacy.py` | **OK** |
| Evidencia de purga | `python scripts/verify_m14_purge.py` | **OK** |
| Auditoría móvil (real) | `python scripts/mobile_audit.py http://127.0.0.1:PORT` | **sin desbordamiento** a 360/390/400 px |
| Hashes de artefactos | `bash scripts/hash-artifacts.sh` | **194 OK / 0 fallos** |

### 2.1 Arquitectura: contrato de envío (fail-closed)

Verificado por lectura de código y por pruebas:

- `dispatch_allowed()` **falla cerrado**: un proveedor real necesita
  autorización escrita y referencia verificable; el único proveedor registrado
  es `simulated` (`performs_real_side_effects=False`).
- `has_authorized_provider()` → `False`.
- `requires_player_password` está **prohibido** a nivel de registro.
- La máquina de estados (`simulado → solicitado → enviado → confirmado /
  no_confirmado / fallido / rechazado`) separa lo **confirmado** (cambio real
  antes/después) de lo **no confirmado**. Un `success: true` del proveedor nunca
  se presenta como entrega.

### 2.2 Seguridad: rutas y sesión

- **Todas** las rutas de datos exigen rol (`/api/requests`, `/api/metrics` →
  `viewer`; `/api/clients` → `admin`). Ninguna responde sin credenciales.
- CSRF obligatorio en todos los POST del panel; sesión firmada; cookie
  manipulada → 401.
- Secretos: no hay `.env` versionado; el `.gitignore` cubre `.env`, `*.apk`,
  `*.db` y `local.properties`; el APK no contiene secretos de servidor (clave en
  runtime, cifrada).
- `validate_for_environment()` exige *pepper*, contraseña de panel, secreto de
  sesión y cookie segura **en producción**; en `dev` no bloquea.

### 2.3 Android

- 15 fuentes Kotlin reales (UI + datos), **sin stubs**: los dos únicos aciertos
  de la palabra "placeholder" son comentarios sobre cómo se dibuja un hueco
  cuando falta un dato, no código falso.
- 5 pruebas unitarias Kotlin presentes (`android/app/src/test/...`).
- **APK de depuración presente y hash-verificado**
  (`android/app/build/outputs/apk/debug/app-debug.apk`,
  SHA-256 `f1a81a22…b42cc`), **versionCode 4**.
- **Advertencia de frescura:** el código fuente ya está en **versionCode 5 /
  versionName 0.5.0**, pero el APK precompilado es **versionCode 4**. El APK no
  está rastreado en git. **En este entorno no hay JDK ni Android SDK**, así que
  no se puede recompilar aquí: hay que **reconstruir el APK en un equipo con el
  SDK** antes de instalarlo en el teléfono.

---

## 3. Hallazgos

### F-M15-1 — Privacidad: la retirada no borraba la región ni los resultados (CORREGIDO)

**Severidad: media (honestidad de privacidad).**

**Qué promete el sistema.** La página `/privacidad` y el texto de consentimiento
dicen, literalmente: *«Al retirar el consentimiento se borran tu UID, tu region,
tu IP y los resultados de **todas** las tablas donde aparezcan»*
(`backend/app/views.py:190` y `:392`).

**Qué hacía de verdad.** `privacy.erase_submission()` vaciaba `uid`, `client_ip`,
`response_excerpt`, `error_message` e `idempotency_key` en `like_requests`, y los
resultados en `public_submissions`. Pero **no** borraba:

- `like_requests.region` — seguía valiendo p. ej. `"BR"`;
- `like_requests.likes_before / likes_after / likes_added` — los resultados
  seguían ahí, y una fila `confirmado` retirada **seguía sumando** a
  `confirmed_likes_total` en `/api/metrics`;
- `counter_observations.region` — seguía ahí.

**Reproducción (antes de la corrección).** Con un UID sintético y un resultado
simulado de 100→110:

```text
ANTES  retirada: uid='920000001' region='BR' likes_before=100 likes_after=110 likes_added=10
DESPUES retirada: uid=''          region='BR' likes_before=100 likes_after=110 likes_added=10
```

El UID desaparecía, pero la **región** (dato personal según la propia política) y
los **resultados** (el objeto de la promesa) sobrevivían, contradiciendo el texto
publicado.

**Corrección.** `_blank_request_fields()` ahora también vacía `region` y pone a
`None` `likes_before/after/added`; las `counter_observations` pierden `uid` **y**
`region`. Se conserva `status` para que las métricas agregadas por estado sigan
funcionando. Dos pruebas nuevas lo fijan
(`test_withdrawal_erases_region_and_results_too`,
`test_withdrawal_erases_observation_region`).

**Evidencia (después de la corrección, en vivo):**

```text
like_requests:     uid='' region='' likes_before=None likes_after=None likes_added=None status='simulado'
public_submissions: uid='' declared_region='' client_ip='' state='deleted'
```

**Por qué se corrigió el código y no el texto.** El texto publicado es el
contrato con el voluntario. En un proyecto cuyo eje es la privacidad, la promesa
manda: se ajusta la implementación, no se rebaja la promesa.

### F-M15-2 — QA: la auditoría móvil daba "OK" aunque la página no cargara (CORREGIDO)

**Severidad: media (evidencia engañosa).**

`scripts/mobile_audit.py` medía desbordamiento horizontal y, si el cuerpo estaba
vacío, igualmente imprimía **"SIN DESBORDAMIENTO"**. Ejecutado sin servidor
apuntaba a una página de error del proxy (`forms=0`) y aun así **pasaba**. Un
"OK" que no distingue "no desborda" de "no cargó" no es evidencia.

**Corrección.** La medición ahora devuelve `title` y `bodyLen`; el script
considera **fallo** cualquier página sin cuerpo o sin formularios, e imprime
`SIN CARGAR`. Verificado en ambos sentidos:

```text
sin servidor  -> [360px] /portal  SIN CARGAR title='127.0.0.1' forms=0  ... RESULTADO: FALLO
con servidor  -> [400px] /portal  OK viewport=400 scrollWidth=400 forms=1 ... RESULTADO: SIN DESBORDAMIENTO
```

### F-M15-3 — Documentación: referencia de commit obsoleta (CORREGIDO)

`docs/BETA-READINESS.md` citaba `0c1e40c` (Misión 9) como commit de referencia;
el HEAD real era `be82673`. Actualizado a `be82673` (base M14) para que la
referencia sea verificable.

### Hallazgos menores (no bloqueantes, documentados)

- **Objetivo táctil pequeño.** Un enlace del portal ("Ver la página de
  privacidad") mide 18 px de alto; WCAG 2.5.8 pide ≥ 24 px. Es un enlace de
  texto secundario, no una acción crítica. Se anota para la fase de pulido.
- **Límite de tasa en memoria.** El contador de lecturas admin vive en el proceso:
  con varios *workers* el límite efectivo es por *worker*. Ya documentado como
  siguiente paso (Redis). No bloquea una beta de un solo proceso.
- **APK desactualizado** respecto al fuente (ver §2.3): hay que recompilar.

---

## 4. Correcciones aplicadas en esta misión

| Archivo | Cambio |
| --- | --- |
| `backend/app/privacy.py` | F-M15-1: borra `region` y `likes_*` en `like_requests`; borra `region` en `counter_observations`; *docstrings* alineados |
| `backend/tests/test_m13_privacy_erasure.py` | +2 pruebas de regresión del borrado de región y resultados |
| `backend/scripts/mobile_audit.py` | F-M15-2: la página sin cargar cuenta como fallo |
| `docs/BETA-READINESS.md` | F-M15-3: referencia de commit corregida |

Ninguna corrección toca el contrato de envío (sigue *fail-closed*), ni añade
proveedores, ni activa el envío real.

---

## 5. Matriz de preparación para la beta

Estados: **Cumplido** · **Parcial** · **Pendiente** · **No aplica (bloqueado por
diseño)**.

| # | Requisito | Estado | Evidencia / bloqueo |
| --- | --- | --- | --- |
| 1 | Consentimiento explícito, sin él → 400 | Cumplido | e2e + smoke |
| 2 | Retirada borra UID, región, IP y resultados | **Cumplido (corregido)** | F-M15-1 + 2 pruebas nuevas |
| 3 | Token solo como hash, mostrado una vez | Cumplido | revisión de `public_portal.py` |
| 4 | Aislamiento entre participantes | Cumplido | e2e (UID→404, token ajeno→404) |
| 5 | Rutas de datos exigen credenciales | Cumplido | revisión de `main.py` |
| 6 | CSRF y sesión firmada en el panel | Cumplido | revisión + smoke |
| 7 | Límites de tasa y control de duplicados | Cumplido | suite + `service.py` |
| 8 | Envío real *fail-closed*, sin proveedor real | Cumplido | `providers/__init__.py` |
| 9 | Confirmado ≠ no confirmado | Cumplido | máquina de estados + pruebas |
| 10 | Restauración de copias probada | Cumplido | `BACKUP-POLICY.md` §5 |
| 11 | Política de copias confirmada por el operador | **Pendiente** | decisión humana |
| 12 | Purga de retención ejecutable | Cumplido (manual) | `run_purge.py`, `deploy/scheduler/` |
| 13 | Prueba física en Android real | **Pendiente** | sin JDK/SDK/adb en este entorno |
| 14 | APK al día (versionCode 5) | **Pendiente** | APK precompilado es v4 |
| 15 | Hoja de invitación al voluntario | **Parcial** | contenido definido; falta redactar |
| 16 | Identidad del responsable de datos | **Pendiente** | `LIKES999_PRIVACY_CONTROLLER/CONTACT` |
| 17 | Proveedor autorizado para likes reales | **No aplica** | no existe; bloquea solo la entrega real |

**Lectura de la matriz.** Los puntos 1–10 y 12 están listos y verificados. La
beta privada de **gestión y seguimiento** se desbloquea resolviendo 11, 13, 14,
15 y 16. El punto 17 solo importa si se prometen likes reales, cosa que hoy no
se puede prometer.

---

## 6. Plan de ejecución de la beta privada

Fases secuenciales. Cada una tiene un criterio de salida verificable.

### Fase B0 — Cierre técnico (responsable: equipo; sin dependencias externas)

1. Recompilar el APK de depuración en un equipo con JDK 21 + Android SDK 35 y
   confirmar `versionCode 5 / versionName 0.5.0`.
2. Regenerar `docs/SHA256SUMS.txt` y registrar el nuevo hash del APK.
3. *(Opcional)* Fijar el objetivo táctil de 18 px a ≥ 24 px.

**Salida:** APK v5 instalable + hashes actualizados.

### Fase B1 — Validación en dispositivo (responsable: operador con el Redmi 15C)

1. Ejecutar `docs/ANDROID-TEST-CHECKLIST.md` de principio a fin.
2. Registrar cada resultado (OK/FALLO) en el propio checklist.

**Salida:** checklist completo con evidencia. Es el requisito de mayor peso.

### Fase B2 — Decisiones operativas (responsable: operador)

1. Confirmar `docs/BACKUP-POLICY.md` y decidir copias manuales o programadas.
2. Definir `LIKES999_PRIVACY_CONTROLLER` y `LIKES999_PRIVACY_CONTACT` y revisar
   `/privacidad` (que deja de mostrar el marcador de "pendiente").
3. Redactar la hoja de invitación con el contenido de `BETA-READINESS.md` §5.

**Salida:** política confirmada + identidad publicada + hoja redactada.

### Fase B3 — Ensayo sintético (responsable: equipo + operador presente)

1. Arrancar con `bash backend/scripts/run_test_server.sh` (dry-run, proveedor
   simulado, base desechable).
2. Recorrer el flujo completo con UID **sintéticos**: registrar → consultar →
   retirar → verificar borrado.
3. Previsualizar la purga con `python backend/scripts/run_purge.py --dry-run`.

**Salida:** flujo completo verificado en vivo con datos no reales.

### Fase B4 — Beta privada con voluntarios (responsable: operador)

1. Invitar a un grupo pequeño (p. ej. 5–10 personas) con la hoja de B2.
2. **Dejar claro que NO se envían likes**: la beta prueba el flujo de registro y
   seguimiento.
3. Recoger solo UID que cada voluntario consienta; sin contraseñas.
4. Ejecutar la purga según la política de B2.

**Salida:** informe de la beta con incidencias y métricas del panel.

### Fase B5 — Hacia el público (condicionada)

Bloqueada hasta: proveedor autorizado (si se entregan likes reales),
verificación independiente del contador, limitador distribuido, 2FA en el panel,
firma de *release* del APK y revisión jurídica. Ver `BETA-READINESS.md` §8.

---

## 7. Riesgos y limitaciones

| Riesgo | Impacto | Mitigación actual |
| --- | --- | --- |
| No hay proveedor autorizado | No se pueden entregar likes reales | Envío *fail-closed*; la beta es de gestión |
| Prueba en dispositivo no ejecutada | Un fallo real de UI pasaría desapercibido | Checklist B1 pendiente |
| APK precompilado desactualizado | Se instalaría una versión vieja | Recompilar (B0) |
| Límite de tasa en memoria | Burlable con varios *workers* | Documentado; beta de un proceso |
| Objetivo táctil de 18 px | Molestia de usabilidad menor | Anotado para pulido |
| Base SQLite en concurrencia | No apta para carga alta | Suficiente para beta pequeña |

Ninguna de estas limitaciones se oculta en la interfaz: el sistema **nunca**
presenta una cantidad estimada como entrega confirmada.

---

## 8. Criterios de aceptación de la misión

1. **Código reproducible** — el repositorio arranca y pasa la suite. **Sí (747).**
2. **Backend arranca** — `uvicorn app.main:app`. **Sí** (humo/e2e/ensayo).
3. **Solicitudes por UID validadas** — consentimiento, formato, límites. **Sí.**
4. **Proveedores separados por adaptadores** — `providers/`. **Sí.**
5. **Pruebas simuladas pasan** — 747 + 27 + 39. **Sí.**
6. **Resultados reales ≠ no confirmados** — máquina de estados. **Sí.**
7. **Regiones, límites y dependencias documentados** — `LATAM-PROVIDER-RESEARCH.md`,
   `LIMITATIONS.md`. **Sí.**
8. **App instalable en dispositivo de prueba** — **pendiente** (B1, sin hardware).
9. **Prueba real consentida antes/después** — **no aplica**: no hay proveedor
   autorizado. Se informa con evidencia en vez de fingir.
10. **Sin proveedor viable, sistema de gestión funcional** — **sí**: se entrega
    el sistema completo de gestión, sin simular envíos.

---

## 9. Comandos reproducibles

```bash
# Suite completa
cd backend && ../.venv/bin/python -m pytest

# Ensayos operativos
bash backend/scripts/smoke.sh
cd backend && ../.venv/bin/python scripts/e2e_validate.py
cd backend && ../.venv/bin/python scripts/beta_rehearsal.py
cd backend && ../.venv/bin/python scripts/bandit_gate.py

# Evidencia de privacidad y purga
cd backend && ../.venv/bin/python scripts/verify_m13_privacy.py
cd backend && ../.venv/bin/python scripts/verify_m14_purge.py

# Auditoría móvil (necesita un servidor real; si no lo hay, FALLA a propósito)
bash backend/scripts/run_test_server.sh 18084 &
cd backend && ../.venv/bin/python scripts/mobile_audit.py http://127.0.0.1:18084

# Hashes de los archivos finales
bash scripts/hash-artifacts.sh
```

---

## 10. Recomendación técnica sobre el siguiente paso

**Recompilar el APK (Fase B0) y ejecutar la validación en el Redmi 15C (Fase
B1).** Son los dos únicos pasos que no dependen de terceros y que hoy impiden
invitar. En paralelo, el operador resuelve B2 (copias, identidad, hoja). Con B0,
B1 y B2 cerrados, la beta privada de **gestión y seguimiento** puede lanzarse sin
tocar el envío real.

**No recomiendo** conectar ningún proveedor ni activar el envío real: sigue sin
existir autorización verificable, y hacerlo rompería la invariante central del
proyecto (un "OK" del proveedor no es una entrega demostrada).

---

## 11. Limitaciones de esta misión

- No se ejecutó ninguna prueba en un dispositivo físico: no hay JDK, Android SDK
  ni `adb` en este entorno. La auditoría móvil es de *layout* en Chromium, no
  sustituye a la prueba en teléfono.
- No se contactó a ningún proveedor ni se enviaron mensajes.
- No se desplegó, no se hizo *push* y no se modificó ningún sistema externo.
- Los UID usados en todas las pruebas son sintéticos.
