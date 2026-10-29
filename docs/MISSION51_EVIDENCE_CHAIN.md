# Misión 51 — Contrato de evidencia de dispatch & verificación de operaciones

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-27 · **Estado:** completada · **Entregable único de la misión**

---

## 0. Veredicto en una frase

La misión M50 dejó un hueco real de causalidad: la «evidencia de envío» era un
**string suelto** (`dispatch_ref`) que aportaba el propio llamador, así que
cualquiera podía escribir `dispatch_ref="op-42"` y obtener un resultado
`confirmado` de una entrega que **nunca ocurrió**. M51 cierra ese hueco con un
**contrato de evidencia tipado** (`app/evidence.py`): solo la evidencia
**producida por el proveedor** (su propio identificador de respuesta, o una firma
verificada) puede confirmar; una referencia del llamador es una *afirmación*, no
una prueba. Además se localizaron y corrigieron **dos defectos nuevos** en el
trazador (D51-2: separadores de línea Unicode forjaban líneas de log; D51-3: una
corrida simulada registraba el estado `enviado`) y se **cableó** la traza y la
procedencia hasta la API y la app Android.

---

## 1. Preservación (hecho antes de tocar código)

| Comprobación | Resultado |
|---|---|
| Copia recuperable | `/tmp/likes999_recovery/m51_worktree_20261029T032436Z.tgz` |
| Rama | `feature/galaxy-profile-intelligence` |
| HEAD base | `07105b0` |
| Informes leídos | M45–M50 |
| Sin commits / push / deploy | sí (restricción de la misión) |

---

## 2. Parte A — El hueco de M50, reproducido

M50 introdujo `dispatch_ref` como prueba de que hubo un envío. La auditoría de
M51 comprueba que **un string no es una prueba**:

```
lecturas independientes: (uid=1, BR, 1000) → (uid=1, BR, 1100)
dispatch_ref = "op-42"      (lo escribe el llamador)
→ clasificación: confirmado | causal=True          ← FALSO: nadie despachó nada
```

El llamador controlaba la variable que decidía la causalidad. Ese es el defecto
que M51 corrige.

---

## 3. Parte B — Contrato de evidencia tipado (`app/evidence.py`)

La fuerza de la evidencia pasa a ser un **tipo**, ordenado de más débil a más
fuerte:

| `EvidenceKind` | Origen | ¿Puede confirmar? |
|---|---|---|
| `none` | no se reclama ningún envío | **no** |
| `caller_claim` | referencia aportada por **nuestro** llamador | **no** |
| `provider_ack` | identificador que **el proveedor** devolvió en su respuesta | sí, si liga y es fresca |
| `signed` | atestación firmada por el proveedor | solo si `signature_verified=True` |

Reglas del contrato (todas fail-closed):

1. **La evidencia del llamador nunca confirma.** `caller_claim` es una
   afirmación: se registra para auditoría, pero jamás eleva a `confirmado`.
2. **La evidencia es sobre una operación concreta.** Lleva el `uid` y la
   `region` a los que se refiere. Evidencia de **otro uid** o de **otra región**
   no confirma esta operación.
3. **Sin frescura no hay vínculo.** Un acuse sin marca temporal, o más antiguo
   que `MAX_EVIDENCE_AGE_SECONDS` (600 s), o fechado en el futuro, no se acepta.
4. **Una aceptación sin identificador es `NO_EVIDENCE`.** Si el proveedor
   acepta pero no devuelve un id, no hay evidencia de ejecución verificable:
   `evidence_from_dispatch` devuelve `NO_EVIDENCE`, **nunca** fabrica una
   referencia.
5. **`signed` existe para ser honestos con el hueco.** Ningún proveedor auditado
   ofrece firma; el tipo existe para que la ausencia se declare, no se finja.

`classify_operation_result` ahora resuelve la evidencia antes de decidir: un
`dispatch_ref` suelto se convierte en `caller_claim` y la rama `confirmado`
degrada a `cambio_observado` con `causal=False`.

---

## 4. Parte C — Cableado de la traza hasta el cliente

La traza de M50 era una utilidad de biblioteca. M51 la integra de extremo a
extremo:

- `submit_request` crea un `EventTracer` con un `correlation_id` estable (la
  clave de idempotencia cuando existe, si no un id corto) y registra las etapas:
  lectura de contador, despacho, verificación, errores.
- `SubmitResult` incorpora `trace: tuple[dict, ...]` y `provenance: str`.
- La tabla `like_requests` guarda `provider_request_id`, `evidence_kind` y
  `provenance` (con migración ligera idempotente para bases existentes).
- `POST /api/requests` devuelve `trace` y `provenance` en la respuesta.
- La app Android (`VerificationLabels`, `LikeRequestDto`, `SubmitResponseDto`,
  `LikesViewModel`, `LikesScreen`) muestra procedencia y evidencia **sin**
  colapsarlas ni presentar una simulación como real.

---

## 5. Discrepancias nuevas (M51)

### D51-2 — Separadores de línea Unicode forjaban trazas

**Antes.** `_sanitise` colapsaba solo los caracteres de control ASCII
(`\x00-\x1f\x7f`). Pero `str.splitlines()` —y Java `readLine`, y buena parte de
los visores de log— **también** rompen en U+0085 (NEL), U+2028 (LINE SEPARATOR)
y U+2029 (PARAGRAPH SEPARATOR). Un UID o un cuerpo de error con un U+2028 seguía
fabricando una línea de traza falsa **después** de la corrección ASCII.

```
detalle = "ok\u2028[ERROR] operacion confirmada uid=999"
len(detalle.splitlines()) == 2      ← dos líneas a partir de un solo campo
```

**Después.** `_CONTROL_RE` incluye `\x85`, `\u2028`, `\u2029` y `\ufeff`. El
valor colapsa a una sola línea (`len(splitlines()) == 1`). Cubierto con pruebas
parametrizadas (9 separadores × detalle, más estados y etiquetas).

### D51-3 — Una corrida simulada registraba el estado `enviado`

**Antes.** El evento `dispatch` se registraba siempre con
`to_state=enviado` («enviado»), **incluso en dry-run**, donde no sale nada del
proceso. La traza afirmaba un envío que no ocurrió, justo lo contrario del
invariante que existe para proteger.

**Después.** `_dispatch_trace_for(outcome)` deriva estado y nota del resultado
**real**: `simulado` (no se envió nada), `enviado` (aceptado), `fallido`
(rechazado) o `incierto`. Una corrida simulada **nunca** escribe `enviado`.

---

## 6. Cambios (archivos)

| Archivo | Cambio |
|---|---|
| `backend/app/evidence.py` | **nuevo**: contrato tipado (`NONE`/`CALLER_CLAIM`/`PROVIDER_ACK`/`SIGNED`), `validate`, `evidence_from_dispatch`, `provider_ack`, `caller_claim` |
| `backend/app/operation_verification.py` | `confirmado` exige evidencia del proveedor; un `dispatch_ref` suelto es `caller_claim` y degrada a `cambio_observado` |
| `backend/app/event_trace.py` | `_sanitise` colapsa separadores Unicode (D51-2) |
| `backend/app/service.py` | trazador cableado; `trace`/`provenance`/`evidence` en `SubmitResult`; `_dispatch_trace_for` (D51-3); persiste evidencia y procedencia |
| `backend/app/db.py` | columnas `evidence_kind`, `provenance`; migración ligera idempotente |
| `backend/app/schemas.py` | `LikeRequestOut.evidence_kind/provenance`; `SubmitResponse.trace/provenance` |
| `backend/app/main.py` | `POST /api/requests` devuelve `trace` y `provenance` |
| `android/.../data/Dtos.kt` | `provider_request_id`, `reported_likes`, `evidence_kind`, `provenance`, `reported_matches_measurement`, `trace` |
| `android/.../ui/VerificationLabels.kt` | **nuevo**: etiquetas de procedencia y evidencia |
| `android/.../ui/LikesViewModel.kt` | el banner incluye procedencia y evidencia |
| `android/.../ui/LikesScreen.kt` | el historial muestra procedencia, evidencia y contraste reportado/medido |
| `backend/tests/test_m51_evidence_chain.py` | **nuevo**: 45 pruebas |
| `backend/tests/test_m40_real_profile_lookup.py` | usa `db_module.SessionLocal()` (late binding) |
| `backend/tests/test_m7_integrity.py` | inserciones crudas alineadas con las columnas nuevas |
| `android/.../test/VerificationLabelsTest.kt` | **nuevo**: 8 pruebas |
| `AGENTS.md` | reglas 18 y 19 |
| `docs/MISSION51_EVIDENCE_CHAIN.md` | este informe |

---

## 7. Verificación (evidencia)

| Gate | Resultado |
|---|---|
| Suite completa | **1232 passed, 0 failed** (antes de la misión: 1187) |
| `tests/test_m51_evidence_chain.py` | 45 passed |
| `scripts/m50_behavior_lab.py` | 8 estados OK (contraste 8 vs 8b) |
| `scripts/bandit_gate.py` | 0 medio-alto; bajos conocidos y justificados |
| `scripts/smoke.sh` | SMOKE OK |
| `tests/test_m18_termux_kit.py` | 19 passed (paquete extraído arranca) |
| Invariantes | `dry_run=True` · `active_provider=simulated` · `performs_real_side_effects=False` |

Respuesta real de `POST /api/requests` en dry-run (evidencia de extremo a extremo):

```
HTTP 200
accepted: True
status: simulado
provenance(top): sandbox
request.provenance: sandbox
evidence_kind: none
is_confirmed: False
trace events: 2
  - counter_read | sandbox | solicitado
  - dispatch     | sandbox | simulado      ← ya no dice "enviado" (D51-3)
```

---

## 8. Limitaciones, riesgos y pendientes

- **Sin envío real**: no hay proveedor autorizado/operativo; el envío sigue
  simulado por diseño. El sistema gestiona, valida y **distingue** lo confirmado
  de lo observado; no entrega likes.
- **`provider_ack` es un identificador, no una firma.** Es lo más fuerte que
  ofrece el material público auditado; la evidencia `signed` queda declarada pero
  sin proveedor que la emita. Para un proveedor real habría que verificar su
  firma.
- **APK no compilado en esta misión**: el entorno no dispone de JDK ni de SDK de
  Android (`java`, `javac`, `$ANDROID_HOME` ausentes; `android/local.properties`
  apunta a `/home/openhands/Android`, que no existe). El código Android y sus
  pruebas están escritos y revisados, pero **no** se generó un APK nuevo. El APK
  previo (`dist/app-debug.apk`) corresponde a un estado anterior.
- **Redacción heurística**: mejora la cobertura, pero sigue basada en patrones;
  no sustituye la disciplina de no registrar secretos.
- Pendiente: propagar `evidence_kind`/`provenance` a cualquier otro consumidor
  del panel de administración y a los reportes exportados.

---

## 9. Recomendación técnica

1. Mantener `LIKES999_DRY_RUN=true` y proveedor `simulated` hasta que exista un
   proveedor con autorización y contrato documentados (ver
   `docs/PROVIDER-AUTHORIZATION.md`).
2. Antes de cualquier envío real, ligar la evidencia a la **respuesta firmada**
   del proveedor (`EvidenceKind.SIGNED`) para que no dependa de un identificador
   que podría reutilizarse.
3. Compilar el APK en un entorno con JDK 17 + SDK de Android para publicar la
   versión que ya muestra procedencia y evidencia; este entorno no lo permite.
4. No promover a `confirmado` sin (a) dos lecturas independientes, frescas, en
   orden y de la misma región, y (b) evidencia **del proveedor** ligada a esta
   operación.

---

## 10. Hashes SHA-256 de los archivos finales

```
7c88c2c926af8e791d9bf86e998b8584d966eaa53eed62c4ae8948b3d6a6f69f  backend/app/evidence.py
392fe6f29db51bdb2f8bd681aefba837ebaab1e9767e4bf233d14bedb1297b93  backend/app/event_trace.py
f6989347104006d379a26204de22978b83b4f5555302e75a67f560d6bdcc6c7b  backend/app/service.py
eaf5ef48162c8c56a058dd2f08a4288f1b26148955e7e500ea743db37f2de2d8  backend/app/db.py
7c78df6e61df882953bf09ac592e559a226063f1288e6b5a22efd35c1377109d  backend/app/schemas.py
48c289fa937b4b40dcae450f1664321766c69b91f4ba57bd91af6b6b82e73f15  backend/app/main.py
2cfd497b3a56b3c2e180c3d65f21eaad61cd841a50f09a307f82c57e53603bf0  backend/app/operation_verification.py
58c705a4413b123f562d9a6cfeba145fee64d9fe3cdcd8a1c09eadd039a05bcd  backend/tests/test_m51_evidence_chain.py
f136e42d87215e7fe969cf87aeb8b82f3c17be4ad7357aa733b1e4338fa3861c  android/app/src/main/java/com/kevin999/likes/data/Dtos.kt
837c8eb3c8ff420f7574a02f57613a748b88228f0da653e799cb183296950489  android/app/src/main/java/com/kevin999/likes/ui/VerificationLabels.kt
a456317098ec3791e33ca41dd4877a64097abfc30eb3620e51f029d533b028f6  android/app/src/main/java/com/kevin999/likes/ui/LikesViewModel.kt
8e72c969914c55d4ed5cc1d2f3c0ebf95519d6cc9167ad9170ea43e428cf8185  android/app/src/main/java/com/kevin999/likes/ui/LikesScreen.kt
c316c30cc970551740e84e8c0a033c3c7487a012961c093c1b556a292ba25a8e  android/app/src/test/java/com/kevin999/likes/VerificationLabelsTest.kt
5369e2978e84efd9c78d7cd32357e1e6ffd09896bcc86e01de7aed95d11fdc3c  docs/MISSION51_EVIDENCE_CHAIN.md
1dc629b5fa50972e4abaffcc0d89d8e73321ba359e96ed637dd3936165a6e632  AGENTS.md
```

> El hash de este mismo informe corresponde a la versión **anterior** a este
> bloque de hashes (un documento no puede contener su propio hash final). El
> resto de hashes son de los archivos tal como quedaron al cerrar la misión.


