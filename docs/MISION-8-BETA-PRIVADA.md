# MISIÓN 8 — Beta privada controlada y validación del producto (LIKES 999 GALAXY)

**Fecha:** 2026-10-28
**Base:** commit `18fb63a` (Misión 7), rama `master`
**Estado:** preparado y verificado. **El envío real de likes sigue bloqueado.**
No se ha publicado, ni desplegado, ni activado ningún envío real.

---

## 0. Resumen para quien decide

El sistema está listo para una **prueba privada de registro y seguimiento** con un
grupo pequeño de voluntarios. **No** está listo para entregar likes, porque no
existe ningún proveedor autorizado, y **no** está listo para abrirse al público
(§6).

Lo que un voluntario puede hacer hoy, de verdad y verificado en vivo:

1. Entrar al portal y entender para qué sirve y qué datos se guardan.
2. Registrar su UID y su región con consentimiento explícito.
3. Recibir un token de seguimiento (mostrado una sola vez).
4. Consultar el estado de su propia solicitud.
5. Retirar el consentimiento y comprobar que sus datos se borran.

Lo que **no** ocurre, y el sistema lo dice en la propia página: **no se envía
ningún like**. No hay proveedor autorizado, así que el estado es `no_disponible`
y la página declara "Sin confirmación".

---

## 1. Estado inicial y final

| Comprobación | Inicial (Fase 1) | Final |
|---|---|---|
| Rama / HEAD | `master` / `18fb63a` | `master` / (nuevo commit de la Misión 8) |
| Árbol de trabajo | limpio | limpio |
| Remoto | **ninguno** (`git remote -v` vacío) | ninguno (no se hizo push) |
| Suite de pruebas | 667 passed | **680 passed** |
| Envío real | bloqueado | **bloqueado** |
| Proveedores registrados | solo `simulated` | solo `simulated` |

### 1.1 Qué está implementado de verdad y qué es simulado

Esto es la distinción más importante de la misión, así que va explícita:

| Función | Estado real | Evidencia |
|---|---|---|
| Portal público de registro | **Real** | `app/public_portal.py`, verificado por HTTP en vivo |
| Validación de UID (solo dígitos, longitud) | **Real** | `app/validation.py::normalize_uid` |
| Validación de región (`BR, SAC, US, NA`) | **Real** (lista permitida, no detección) | `app/validation.py::normalize_region` |
| Consentimiento explícito y revocable | **Real** | solo el literal `"true"` cuenta |
| Token de seguimiento (256 bits, solo hash en BD) | **Real** | `public_portal._new_token` / `_hash_token` |
| Aislamiento entre participantes | **Real** | consulta solo por token, nunca por UID |
| Retirada + borrado (UID, región, IP) | **Real** | `public_portal.withdraw` |
| Límites de solicitudes | **Real, pero en memoria del proceso** | `app/ratelimit.py` |
| Idempotencia y duplicados | **Real, con garantía en BD** | Misión 7: índice único + `BEGIN IMMEDIATE` |
| Panel de administración (sesión + CSRF) | **Real** | `app/sessions.py`, `app/views.py` |
| Copia de seguridad SQLite | **Real (nuevo en Misión 8)** | `scripts/backup_db.py` |
| **Envío real de likes** | **No existe. Bloqueado por código.** | `providers/dispatch_allowed` (fail-closed) |
| Detección automática de región de un UID | **No fiable**; la elige el operador | `docs/REGION-DETECTION.md` |
| Verificación de likes añadidos | **No confirmable** sin proveedor | estado máximo `no_confirmado` |

---

## 2. Pruebas ejecutadas y resultados

Todas contra el código real: servidor `uvicorn` real, base SQLite real, rutas
reales. Nada está simulado salvo el adaptador de proveedor, que es el simulado
declarado.

### 2.1 Suite completa

```
680 passed in 51.48s
```

667 de base + 13 nuevas de la Misión 8 (11 de copia de seguridad en
`tests/test_m8_beta.py`, 2 de contenido del portal en `tests/test_portal_admin.py`).

### 2.2 Ensayo de beta (nuevo, `scripts/beta_rehearsal.py`)

Arranca un servidor real y recorre el camino del participante. Salida:

```
RESULTADO: 39 ok, 0 fallos
```

Cubre los 9 puntos de la Fase 3:

| Punto | Comprobación | Resultado |
|---|---|---|
| 1 | Registro y consentimiento (sin consentir → 400; consentimiento crafteado → 400) | ok |
| 2 | Consulta con token válido (200) e inválido (404); no se puede consultar por UID | ok |
| 3 | Aislamiento: A no ve el UID de B y B no ve el de A | ok |
| 4 | Retirada: UID, IP y estado borrados; el token deja de resolver | ok |
| 5 | Errores (UID no numérico, región no soportada) y duplicado por clave (409) | ok |
| 6 | Sin exposición: ningún token en claro; solo el hash; ninguna columna de contraseña | ok |
| 7 | Límites: se agota con 429 y cada 200 crea exactamente una fila | ok |
| 8 | Móvil (estructura): declara `viewport`, los formularios existen | ok |
| 9 | Envío real bloqueado: sin clave no se listan proveedores; nada declara entrega | ok |

### 2.3 Smoke test

```
SMOKE OK
```

### 2.4 Validación end-to-end (`scripts/e2e_validate.py`)

```
RESULTADO: 27 ok, 0 fallos
```

### 2.5 Gate de seguridad (Bandit)

```
OK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.
```

### 2.6 Auditoría móvil (`scripts/mobile_audit.py`, Chromium headless)

Portal y panel a 360, 390 y 400 px, **autenticado** para que el panel renderice
HTML real (sin sesión devuelve JSON 401 y la medición no valdría):

```
[360px] /portal OK  [360px] /admin OK  [360px] /admin/participantes OK ...
[390px] ... [400px] ...
RESULTADO: SIN DESBORDAMIENTO
```

Nota de método: la primera pasada sin cookie midió `/admin*` como `viewport=980`
porque la respuesta era JSON de error, no HTML. Se repitió con una sesión real;
el resultado de arriba es el de la sesión autenticada.

### 2.7 Copia de seguridad

```
Respaldo verificado: integridad correcta y tablas presentes.
```

Probado además **en caliente**, con un escritor concurrente insertando filas:
el respaldo mantiene `integrity_check = ok` (128 filas en el respaldo frente a
130 en la fuente, consistente con una instantánea durante la escritura).

---

## 3. Archivos modificados

| Archivo | Tipo | Qué hace |
|---|---|---|
| `backend/scripts/beta_rehearsal.py` | **Nuevo** | Ensayo reproducible de la beta (Fase 3) |
| `backend/scripts/backup_db.py` | **Nuevo** | Respaldo en caliente y verificación de SQLite (Fase 4) |
| `backend/tests/test_m8_beta.py` | **Nuevo** | 11 pruebas del respaldo y la verificación |
| `backend/app/views.py` | Modificado | Propósito del registro y tabla "qué datos y para qué" |
| `backend/tests/test_portal_admin.py` | Modificado | 2 pruebas que fijan el texto informativo |
| `docs/MISION-8-BETA-PRIVADA.md` | **Nuevo** | Este informe |
| `docs/LIMITATIONS.md` | Modificado | Estado tras la Misión 8 |
| `docs/SHA256SUMS.txt` | Regenerado | Hashes de los archivos finales |

No se añadió ninguna dependencia, ningún servicio externo, ni Redis, ni
PostgreSQL, ni VPS. No se modificó el gate de envío real.

---

## 4. Riesgos pendientes

| Riesgo | Nivel | Por qué sigue abierto |
|---|---|---|
| El limitador de tasa por IP es por proceso | Medio | No se comparte entre instancias; con varias réplicas el límite real se multiplica. Mitigación pendiente: almacén común (fuera del alcance de esta misión). |
| SQLite serializa las admisiones | Bajo | Correcto para una instancia y un grupo pequeño; para más carga corresponde PostgreSQL. |
| Un solo usuario administrador, sin 2FA | Medio | Aceptable para una beta privada de operador único; no para público. |
| La clave API vive en el dispositivo del operador | Medio | El APK no lleva secretos y usa el Keystore, pero un dispositivo comprometido sigue siendo un vector. |
| Sin pruebas en dispositivo Android físico | Medio | El APK se compiló y las pruebas unitarias pasan; la instalación real no se verificó en esta sesión. |
| Sesiones sin revocación individual | Bajo | Son tokens firmados sin estado; caducan por TTL, no se pueden anular antes. |
| Sin firma de release | Medio | El procedimiento está en `docs/BUILD.md`; no ejecutado. |

Riesgos **cerrados** que conviene recordar: sin proveedor autorizado (envío
imposible por diseño), sin contraseñas de Free Fire en ningún punto, sin tokens
en claro en la base de datos, sin exposición del mapa de rutas en producción.

---

## 5. Procedimiento para una prueba manual

### 5.1 Prueba con datos sintéticos (sin voluntarios)

```bash
cd backend
python scripts/beta_rehearsal.py        # servidor y BD desechables; 39 comprobaciones
```

Si sale `39 ok, 0 fallos`, la fontanería está bien. Esta prueba **no** usa datos
reales: todos los UID son números inventados.

Para revisar el aspecto móvil:

```bash
# con un servidor de desarrollo en marcha
python scripts/mobile_audit.py http://127.0.0.1:8000
```

### 5.2 Prueba con un voluntario (solo con autorización del operador)

1. **Prepara el entorno** (una sola vez):
   ```bash
   cp .env.example .env
   chmod 600 .env
   python -c "import secrets; print(secrets.token_urlsafe(48))"   # secretos
   # rellena LIKES999_API_KEY_PEPPER, LIKES999_SESSION_SECRET y el admin
   ```
2. **Arranca** el backend y comprueba `/health`.
3. **Antes de invitar a nadie**, toma un respaldo:
   ```bash
   python scripts/backup_db.py --out ./backups
   ```
4. **Da al voluntario** la dirección del portal y pídele que:
   - lea el propósito y la lista de datos;
   - registre su UID y su región;
   - guarde el token (no volverá a mostrarse);
   - consulte el estado con el token;
   - retire el consentimiento cuando termine.
5. **Comprueba tú**, como operador, que:
   - el estado mostrado es `no_disponible` y **no** "Entrega confirmada";
   - no hay ningún campo que pida contraseña;
   - tras retirar el consentimiento, el UID y la IP quedan vacíos en la BD.
6. **Al terminar**, respalda otra vez y revisa que no queden datos que no
   deberían:
   ```bash
   python scripts/backup_db.py --out ./backups
   python scripts/backup_db.py --verify ./backups/likes999-<fecha>.db
   ```

### 5.3 Qué NO hacer en esta prueba

- No prometer likes ni cantidades. El sistema no envía.
- No pedir la contraseña de Free Fire ni códigos de acceso a nadie.
- No introducir UID de terceros sin su permiso.
- No usar datos personales reales en las pruebas automáticas.
- No desplegar en Internet con el puerto expuesto sin autenticación.

---

## 6. Requisitos para incorporar participantes

Un voluntario puede entrar en la beta privada solo si se cumplen **todos**:

1. La persona operadora ha autorizado expresamente la prueba.
2. El ensayo sintético pasa (`scripts/beta_rehearsal.py`, 0 fallos).
3. El backend corre con `LIKES999_ENV=production` y los secretos configurados
   (el arranque falla si faltan; no es opcional).
4. El portal es accesible por HTTPS o por red local de confianza.
5. El participante es mayor de edad y consiente explícitamente en el formulario.
6. Se le explica que **no se enviarán likes** y para qué se guardan sus datos.
7. Existe un respaldo reciente y verificado antes de empezar.
8. El grupo es pequeño y conocido: pocas decenas de personas como máximo.

---

## 7. Lista de verificación de la beta privada

### 7.1 Lo que debe cumplirse para autorizar la prueba limitada

- [x] El ensayo sintético pasa sin fallos.
- [x] La suite completa pasa (680).
- [x] El envío real está bloqueado y se declara en la interfaz.
- [x] El consentimiento es explícito y revocable; la retirada borra los datos.
- [x] El token se guarda solo como hash y se muestra una sola vez.
- [x] No hay consulta por UID ni exposición de datos de terceros.
- [x] El panel exige sesión y CSRF; las acciones de estado cambian con CSRF.
- [x] Existe un respaldo verificado y un procedimiento de restauración.
- [x] Ningún endpoint de datos responde sin credenciales.
- [ ] **Decisión del operador**: autorizar la prueba y elegir el grupo. *(humano)*

### 7.2 Lo que impide lanzar al público

Estos puntos **no** son un "quizá": mientras cualquiera siga abierto, el sistema
no debe abrirse al público.

1. **No hay proveedor autorizado.** Sin permiso escrito de Garena, el envío real
   no se activa y el sistema no entrega nada. Ver `docs/PROVIDER-AUTHORIZATION.md`.
2. **La verificación de likes no es confirmable.** Sin una lectura de contador
   independiente, el estado máximo es `no_confirmado`. Nunca se presenta una
   cantidad estimada como entrega confirmada.
3. **El limitador de tasa no es distribuido.** Con más de una instancia, el
   límite real se multiplica por el número de instancias.
4. **SQLite no está pensado para alta concurrencia.** Serializa las admisiones;
   es correcto, pero es un techo.
5. **Sin 2FA y con un único administrador.**
6. **Sin firma de release del APK** y sin prueba en dispositivo físico.
7. **Sin transporte de WhatsApp** para el bot del grupo (la lógica está, falta
   el transporte).
8. **Sin revisión legal de condiciones de uso** de los proveedores y de la
   recogida de datos a escala pública.

---

## 8. Recomendación técnica sobre el siguiente paso

1. **Haz la prueba privada** tal como describe §5.2, con pocos voluntarios y con
   la persona operadora presente. El valor ahora es detectar fricción real en el
   registro y la consulta, no la entrega.
2. **Recoge dos datos**: cuántos completan el registro y cuántos guardan el
   token. Si muchos pierden el token, hay que mejorar ese paso antes de crecer.
3. **No amplíes el grupo** hasta cerrar los puntos 1–2 de §7.2, que son los
   únicos que bloquean de verdad una beta más grande.
4. **Prepara el siguiente paso técnico** que más valor desbloquea: mover los
   límites a un almacén compartido y pasar a PostgreSQL, que es lo que permitirá
   más de una instancia el día que exista un proveedor autorizado.

---

## 9. Limitaciones de esta misión (honestidad)

- **No se hizo push ni despliegue**, como pedía la misión. El clon no tiene
  remoto, así que no hay PR ni CI en GitHub que mostrar.
- **No se ejecutó una prueba real de envío**, porque no hay proveedor autorizado
  y activarlo iría contra el objetivo de la misión.
- **No se probó en un dispositivo Android físico.** El procedimiento está en
  `docs/ANDROID-DEVICE-TESTING.md`.
- **No se usaron datos personales reales** en ninguna prueba.
- La auditoría móvil mide estructura y desbordamiento, no ergonomía percibida;
  eso solo se evalúa con personas reales usando el portal.
