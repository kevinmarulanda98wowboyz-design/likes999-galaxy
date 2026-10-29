# MISIÓN 43 — Preparar y ejecutar la primera prueba real controlada

Fecha: 2026-10-29
Proyecto: **LIKES 999 GALAXY** (backend v0.4.0 · APK 0.5.0 / versionCode 5)
Rama: `feature/galaxy-profile-intelligence` · HEAD `07105b0`
Alcance: **verificación ejecutable + preparación del adaptador real + puerta de
autorización**. Sin envío real, sin pago, sin cuentas, sin clave obtenida, sin
commit/push/merge/deploy.

> Entregable único escrito de la misión. `LIKES999_DRY_RUN=true` y
> `LIKES999_PROVIDER=simulated` intactos de principio a fin.

---

## Fase A — Verificación ejecutable

### A.1 Estado del repositorio

- HEAD `07105b0`, rama `feature/galaxy-profile-intelligence`. 52 entradas en
  `git status` (herencia de misiones previas); **nada se sobrescribió**.
- **Copia de recuperación**: `/tmp/likes999_recovery/m43_worktree_20261029T004023Z.tgz`
  (160 MB; incluye los artefactos de build de Android en `android/app/build`,
  que suman 155 MB). Las copias de m40 y m42 siguen intactas.

### A.2 Tests de los subsistemas críticos

| Subsistema | Archivo | Resultado |
|---|---|---|
| Servicio / ciclo de vida | `test_service.py` | pasa |
| Adaptadores | `test_provider_integration.py` | pasa |
| Clasificación de errores | `test_gateway.py`, `test_m38_transport_failures.py` | pasa |
| Estados "incierto" | `test_m42_uncertain_outcome.py` | pasa |
| Idempotencia / integridad | `test_m7_integrity.py` | pasa |

Ejecución conjunta: **99 passed**. Suite completa: **1050 passed** (ver Fase D).

### A.3 ¿Existe un proveedor REAL configurado?

**No.** Comprobado sin revelar valores:

```
active_provider      : simulated
dry_run              : True
provider_base_url    : (vacío)
provider_api_key     : (vacío)
profile_api_key      : (vacío)
Proveedores registrados: [simulated]
```

No hay `.env` en el repositorio, ni variables `LIKES999_*` en el entorno, ni
claves de proveedor en ningún sitio. **Solo existe el proveedor simulado.**

### A.4 Honestidad

**No hay ninguna prueba real.** El único adaptador registrado es `simulated`,
que no envía nada. Cualquier resultado de esta misión es verificación de
software, no una entrega de likes.

### A.5 HTTP 200 con error en el cuerpo  ← **HUECO REAL ENCONTRADO Y CORREGIDO**

**Antes de esta misión**, el path de **envío** del adaptador trataba cualquier
2xx como `ACEPTADO`. Un proveedor que responde `200` con
`{"success": false, "error": "AUTH_001"}` (patrón real de este ecosistema, ya
visto en la Free Fire Community API) se leía como **envío aceptado**. Es la
misma clase de bug que la Misión 40 corrigió en el path de *perfiles*, pero sin
cubrir en el *dispatch*.

Sonda reproducible (cliente falso, sin red), antes del arreglo:

```
outcome   : aceptado      <- INCORRECTO
error_code: (ninguno)
-> ¿se lee como éxito? True
```

**Corrección** (`app/providers/template.py`):

- Nueva función `classify_error_body(payload)` que detecta una envoltura de
  error servida con 2xx (`success:false`, `ok:false`, o un campo `error`) y la
  mapea a `no_autorizado` / `cuota_excedida` / `uid_invalido` / `proveedor_error`.
- Aplicada en el path de envío **antes** de tratar un 2xx como aceptado: ahora
  devuelve `RECHAZADO` con su código, nunca `ACEPTADO`.

Después del arreglo:

```
outcome   : rechazado | error_code: no_autorizado | ¿éxito? False
```

Reglas de la corrección (evitan falsos positivos):
- Un flag de éxito **verdadero** gana: `{"success": true, "error": ""}` **no** es
  una envoltura de error.
- Un cuerpo sin flag falso y sin campo `error` (p. ej. `{"likes_enviados": 220}`
  o un JSON malformado → `{}`) **no** se trata como error; sigue siendo
  "aceptado en forma" sin afirmación de medición, como antes.

---

## Fase B — Adaptador real (preparado, opt-in, fail-closed)

No hay proveedor auténtico disponible, así que **no se inventó ningún
endpoint**. Lo que se hizo fue dejar la integración lista para ser una *decisión
de configuración*, no un cambio de código, replicando el patrón ya existente
`active_resolver()`.

### B.1 Nuevos ajustes (`app/config.py`)

`provider_base_url`, `provider_api_key`, `provider_read_path`,
`provider_dispatch_path`, `provider_regions`, `provider_authorization_reference`,
`provider_timeout_seconds`. **Todos vacíos por defecto.** La clave se lee
únicamente del entorno.

### B.2 Construcción desde entorno (`app/providers/__init__.py`)

`build_configured_provider()` devuelve `None` salvo que estén **los cuatro**
campos (URL, clave, ruta de lectura, ruta de envío). Si están:

- `authorized` se deriva de la **presencia de la referencia de autorización**:
  sin referencia → adaptador **inerte** (el gate `dispatch_allowed` lo rechaza);
  con referencia → habilitado.
- Se registra en el arranque si está configurado, para poder listarlo y
  seleccionarlo. La clave nunca se serializa (`describe()` no la incluye).

Comportamiento verificado (sin red):

```
Sin configurar      -> build=None, registrados=[simulated]
Configurado sin ref -> authorized=False, dispatch_allowed=(False, "no esta autorizado…")
Configurado con ref -> authorized=True,  dispatch_allowed=(True, "")
¿clave en describe()? -> False (siempre)
```

### B.3 Validación de arranque (`validate_for_environment`)

Aplica en cualquier entorno:
- `LIKES999_PROVIDER=template` exige los cuatro campos; si falta alguno, el
  arranque lo reporta como problema fatal.
- `LIKES999_DRY_RUN=false` con `template` exige
  `LIKES999_PROVIDER_AUTHORIZATION_REFERENCE`.

### B.4 Pruebas automatizadas del adaptador (respuestas simuladas)

`tests/test_m43_error_body_dispatch.py` (**19 pruebas**): éxito, rechazo
explícito, cuota excedida (429), no autorizado (401), timeout, 5xx, cuerpo de
error con 200, JSON malformado, y que la clave no aparezca en la respuesta
cruda. Un timeout/5xx queda `ERROR` (clasificado `INCIERTO` aguas arriba) y
**nunca** provoca reenvío automático.

`tests/test_m43_configured_provider.py` (**11 pruebas**): construcción
fail-closed, mitad-configurada, inerte sin autorización, habilitada con
autorización, no-fuga de la clave, y las validaciones de configuración.

### B.5 Región, parámetros y límites

- **Región**: se declara vía `LIKES999_PROVIDER_REGIONS`; vacío = "desconocida",
  que el gateway lee como "no puede". No se asume compatibilidad.
- **Auth**: cabecera `x-api-key`, inyectada desde el entorno.
- **Límites**: los del pipeline (dedup, por-UID/día, por-IP/hora, global/hora),
  sin duplicar lógica en el adaptador.
- Una API de consulta de perfiles **no** se asume capaz de enviar likes: el
  adaptador de envío es independiente del resolver de perfiles.

---

## Fase C — Puerta de autorización (ficha, NO ejecutada)

**Estado: BLOQUEADA.** Falta el requisito exacto:

> **Un proveedor real que (a) declare soporte para la región del UID propio,
> (b) tenga condiciones de uso que permitan la integración, y (c) entregue una
> clave API al operador. Hoy no existe ninguno** (ver `docs/PROVIDERS.md` y
> `docs/MISSION39_...md`: todo el ecosistema LATAM real usa cuentas invitadas,
> que el proyecto prohíbe).

Ficha lista para rellenar cuando exista ese proveedor (se presenta vacía a
propósito; nada se ejecuta):

| Campo | Valor |
|---|---|
| Proveedor y endpoint | _(pendiente: URL + rutas de lectura y envío)_ |
| Región aceptada | _(pendiente: debe declararla el proveedor)_ |
| UID propia a usar | _(la aporta el usuario; nunca ajena)_ |
| Cantidad mínima permitida | _(según el proveedor)_ |
| Coste y límites | _(según el proveedor)_ |
| Efecto esperado y riesgos | +N likes; riesgo de ToS si el revendedor no está afiliado a Garena |
| Comprobación del resultado | lectura antes/después del contador; `CONFIRMADO` solo con verificación independiente |
| Referencia de autorización | _(cláusula/ticket/URL de la autorización escrita)_ |

Procedimiento (una sola operación, ya definido en `MISSION39 §5`): fijar la
configuración → lectura **antes** → **un** dispatch con `dry_run=false` y
`authorized=true` → lectura **después** → clasificar (`CONFIRMADO` solo con
verificación independiente; `INCIERTO` sin reintento) → **volver a
`dry_run=true`**.

---

## Fase D — Entrega

### D.1 Archivos modificados y copia de recuperación

- Copia: `/tmp/likes999_recovery/m43_worktree_20261029T004023Z.tgz`.
- Modificados: `backend/app/providers/template.py` (fix A.5),
  `backend/app/providers/__init__.py` (construcción desde entorno),
  `backend/app/config.py` (ajustes + validación), `.env.example` (documentación).
- Nuevos: `backend/tests/test_m43_error_body_dispatch.py`,
  `backend/tests/test_m43_configured_provider.py`,
  `docs/MISSION43_FIRST_REAL_TEST.md`.

### D.2 Tests ejecutados y resultados exactos

| Comando | Resultado |
|---|---|
| `pytest` (suite completa) | **1050 passed**, 1 warning |
| `pytest tests/test_m43_error_body_dispatch.py` | **19 passed** |
| `pytest tests/test_m43_configured_provider.py` | **11 passed** |
| `pytest` de subsistemas A.2 | **99 passed** |
| `bandit -r app -q` | 1 LOW conocido (sin cambios) |
| `scripts/smoke.sh` | **SMOKE OK** |

Durante el desarrollo, un primer borrador del test de configuración usaba
`importlib.reload` y **filtraba estado** hacia `test_public_profile.py` (5
fallos). Se reescribió para mutar el singleton en sitio (como `conftest`), y la
suite volvió a verde. Se documenta porque es un riesgo real de los tests.

### D.3 Estado real de la configuración (sin secretos)

```
active_provider = simulated
dry_run         = True
proveedores registrados = [simulated]
provider_* (URL/clave/rutas/referencia) = vacíos
```

Ninguna clave existe. Ninguna clave se imprime. Verificado que la clave no
aparece en `describe()` ni en la respuesta cruda del adaptador.

### D.4 ¿Proveedor utilizable? / requisito que bloquea

**No hay proveedor de envíos utilizable.** Lo que bloquea la prueba real es la
ausencia de un proveedor con (a) región declarada compatible, (b) condiciones de
uso que permitan integración, y (c) clave API. El adaptador queda **preparado y
probado**; en cuanto exista, activarlo es configuración de entorno.

### D.5 Ficha de autorización

Incluida en Fase C. **No se ejecutó el envío.** No hay nada que autorizar aún.

---

## Limitaciones, riesgos y tareas pendientes

1. **Sin proveedor real** → la prueba real sigue bloqueada; el sistema sigue en
   `simulated`. Esto es un hecho verificado, no una omisión.
2. **Adaptador `template` genérico**: cubre el contrato observado
   (`x-api-key`, rutas de lectura/envío, envoltura de error). Un proveedor con
   otro contrato exigirá su propio adaptador (el pipeline no cambia).
3. **APK no recompilado** (no hay Android SDK aquí); el cambio de UI de m42 ya
   está en el árbol.
4. **Riesgo de ToS** de integrar un revendedor no afiliado a Garena.
5. **Fuga de estado entre tests**: mitigada (documentada en D.2); conviene no
   usar `importlib.reload` sobre `config`/`providers` en tests nuevos.

## Recomendación técnica

1. **Mantener `simulated`.** No hay proveedor viable; inventar uno sería
   deshonesto.
2. El paso mínimo que debe completar el usuario: aportar **un proveedor real con
   clave, regiones declaradas y autorización escrita**. Con eso, activar la
   prueba es rellenar `.env` (Fase B/C) y ejecutar **una** operación consentida.
3. Siguiente mejora de software (opcional): un adaptador específico por
   proveedor cuando exista documentación real, sin tocar el pipeline.

## SHA-256 de los archivos de la misión

```
d7f7c95cddacd84282b442eccef4db265039f60ffa531113fa7399ea31fc23cd  backend/app/config.py
76ccae69144e7633d03da2b4dcc79bb06358c8d2cdaac3095528afed7858f028  backend/app/providers/__init__.py
1430f867a223012005c42620d1bc6f7810e999e7f70ebb2fa20190711fd0e3f6  backend/app/providers/template.py
e202e474a94290b1418f7084bdbcd9170b5cf713c6ab62c676684727775b6689  backend/tests/test_m43_error_body_dispatch.py
6e8a574c3f90809636d22897ca76001d131df86cb0a2e1bb57be134d97a452bc  backend/tests/test_m43_configured_provider.py
320e4a63dd0cb61fd26e92f019b48c76661cff42d48df7b2e7d05a45acbd465c  .env.example
```

## Control de versiones

Rama `feature/galaxy-profile-intelligence`, HEAD `07105b0`. **Sin commit,
push, merge ni deploy.** `main` intacto. **Cero envíos reales.**
