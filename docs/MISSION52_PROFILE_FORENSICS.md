# Misión 52 — LIKES999 PROFILE FORENSICS

**Observador persistente, correlación temporal y laboratorio de anomalías**

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-27 · **Estado:** completada · **Entregable único de la misión**

---

## 0. Veredicto en una frase

M52 entrega una **herramienta de observación real y ejecutable**: un observador
persistente de solo lectura que se lanza como proceso en segundo plano, registra
lecturas de perfil antes y después de una ventana marcada, detecta discrepancias
y produce un informe reproducible. El observador **nunca envía likes** y **nunca
declara una entrega**: como máximo eleva una observación a `correlacion_temporal`,
y solo la evidencia de proveedor válida (regla 18 de `AGENTS.md`) más una fuente
independiente autorizada podrían elevarla. Se localizaron y corrigieron **tres
defectos nuevos** (D52-1…D52-3) en el propio código de la misión y **cuatro
hallazgos LOW de bandit** durante la verificación. El dispatch real sigue
**deshabilitado** (`LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`).

---

## 1. Preservación (hecho antes de tocar código)

| Comprobación | Resultado |
|---|---|
| Copia recuperable | `/tmp/likes999_recovery/m52_worktree_20261029T041419Z.tgz` (1.9 MB) |
| Rama | `feature/galaxy-profile-intelligence` |
| Base | resultado completo de M51 + `app/evidence.py` |
| Sin commits / push / deploy / remotos | sí (restricción de la misión) |
| Dry-run intacto | `dry_run=True`, `active_provider=simulated`, `provider_base_url=''` |

---

## 2. Qué construye M52 (y qué no)

### Lo que sí hace

1. **Observa de verdad.** Lanza un proceso monitor que, en cada intervalo, lee el
   perfil por la fuente configurada (`remote-http`) y anota la lectura.
2. **Registra antes y después.** Una ventana se delimita con `MARK_START` y
   `MARK_END`; todo lo anterior y posterior queda registrado con hora.
3. **Detecta discrepancias.** 26 reglas de anomalía (A01–A31) sobre lecturas y
   sobre evidencia de proveedor.
4. **Correlaciona en el tiempo** sin confundir correlación con causa.
5. **Produce un informe** JSON y Markdown, con manifiesto de integridad.

### Lo que no hace, por diseño

- No envía likes. No importa ningún módulo de dispatch ni de proveedor.
- No toca `LIKES999_DRY_RUN` ni `LIKES999_PROVIDER`.
- No afirma causalidad. Un contador que sube es `cambio_observado` o
  `correlacion_temporal`; nunca `confirmado`.
- No usa datos reales sin una fuente autorizada. Por defecto corre en
  laboratorio contra un sandbox de bucle local.

---

## 3. Arquitectura de la misión

```
scripts/profile_observer.py        CLI + lanzador de proceso + canal de control
        │
        ▼
app/profile_observer.py            Observador: estados, ventana, bucle, informes
   ├── app/forensic_store.py       Registro JSONL append-only con cadena de hash
   ├── app/profile_readings.py     Lectura normalizada + procedencia + identidad
   ├── app/profile_anomalies.py    26 reglas (lecturas y evidencia)
   └── app/temporal_correlation.py Correlación temporal y veredicto no elevado
        │
        ▼
app/profile_source.py / app/profile_sandbox.py   (M51: fuente y doble de prueba)
app/evidence.py                                  (M51: contrato de evidencia)
```

### Por qué esta forma

- **Un proceso persistente, no un script de un tiro.** Una prueba de likes se
  extiende en el tiempo: hay que leer antes, esperar y leer después. Un proceso
  que duerme entre lecturas y responde a comandos es lo mínimo para no perder la
  ventana.
- **JSONL append-only como única fuente de verdad.** Un informe se recalcula a
  partir del registro; el registro nunca se reescribe. Así, «lo que pasó» no
  depende de la memoria de un proceso.
- **Python para el observador.** Reutiliza los contratos de M51 ya probados; no
  introduce un segundo lenguaje solo para leer un contador.
- **La app Android no participa en M52.** El observador es una herramienta de
  operador en terminal. Meterlo en el APK añadiría secretos y superficie sin
  aportar nada a la observación.

---

## 4. El registro forense (`app/forensic_store.py`)

Cada registro es una línea JSON con `seq`, `event_type`, `at`, `payload`,
`prev_hash` y `hash`. El hash encadena el contenido del registro con el hash
anterior; el primero enlaza con `GENESIS_HASH` (64 ceros).

| Propiedad | Cómo se garantiza | Prueba |
|---|---|---|
| No se puede editar una línea | El hash no cuadra → `verify()` señala el primer `seq` roto | `test_store_detects_tampering` |
| No se puede reordenar | `prev_hash` deja de enlazar | `test_store_detects_reordered_records` |
| Un corte a mitad de escritura se recupera | La línea final truncada se pone en **cuarentena**; la cadena sigue desde el último enlace intacto | `test_store_recovers_from_torn_final_line` |
| No se puede inyectar un registro falso | Los caracteres de control y los separadores Unicode (U+0085/U+2028/U+2029/U+FEFF) se colapsan; una línea sigue siendo una línea | `test_control_characters_cannot_forge_records` |
| Los secretos no se guardan | Redacción por **forma** y por **nombre de clave** antes de calcular el hash | `test_store_redacts_secrets_before_persisting` |
| El payload no pisa campos del sobre | `RESERVED_KEYS` se renombran a `campo_*` | `test_store_reserved_keys_cannot_be_overwritten` |

---

## 5. Estados del observador

| Estado | Significado | Cuándo |
|---|---|---|
| `PREPARADO` | Construido, sin arrancar | Antes de `START` |
| `LABORATORIO_LISTO` | Fuente sintética activa | Modo `lab` tras arrancar |
| `ESPERANDO_PRUEBA` | Listo para una prueba real | Proceso vivo **y** almacén operativo **y** lectura real válida |
| `BLOQUEADO_SIN_FUENTE_REAL` | Modo `real` sin fuente configurada | `profile_api_base_url` vacío |
| `DETENIDO` | Sesión cerrada con `STOP` | Tras `session_stop` |
| `SESION_INTERRUMPIDA` | El PID ya no corresponde a un proceso vivo | Corte no limpio |

La distinción clave: **`ESPERANDO_PRUEBA` nunca se alcanza en modo laboratorio**.
Un estado `DETENIDO` y un `SESION_INTERRUMPIDA` son cosas distintas y se
informan distintas (`test_lab_state_is_laboratorio_listo_not_esperando_prueba`,
`test_interrupted_session_is_distinct_from_stopped`).

---

## 6. Correlación temporal (`app/temporal_correlation.py`)

Cinco hechos se informan por separado; el veredicto es el más débil que los
datos sostienen, y **nunca se auto-eleva**:

| Veredicto | Exige |
|---|---|
| `sin_datos` | No hay lecturas utilizables |
| `cambio_observado` | El contador se movió; nada lo vincula a una operación |
| `correlacion_temporal` | El movimiento cae dentro de la ventana marcada (±`correlation_window_seconds` del fin) |
| `evidencia_de_proveedor` | Además, existe evidencia de proveedor **válida** |
| `confirmacion_independiente` | Además, dos fuentes **independientes** distintas coinciden |
| `causalidad_no_demostrada` | Hay evidencia pero el orden temporal no respalda la ventana |

Cada informe arrastra sus limitaciones en texto: «la correlación temporal es
proximidad en el tiempo, no causalidad», «ninguna fuente independiente
autorizada ha confirmado el resultado». Un incremento observado **antes** de
`MARK_END` degrada el veredicto y se explica.

---

## 7. Laboratorio adversarial de evidencia (pruebas)

La misión pedía probar que un resultado no se «promociona» solo. Casos cubiertos,
todos contra código real (`tests/test_m52_adversarial_evidence.py`, 38 pruebas):

| Caso adverso | Resultado esperado | Código |
|---|---|---|
| Una afirmación del llamador presentada como respuesta del proveedor | Anomalía crítica | `A20_CALLER_CLAIM_AS_PROVIDER` |
| Acuse del proveedor con otro UID | Anomalía crítica | `A21_ACK_WRONG_UID` |
| Acuse con otra región | Anomalía | `A22_ACK_WRONG_REGION` |
| Referencia de proveedor vacía | Anomalía | `A23_EMPTY_PROVIDER_REFERENCE` |
| Firma no verificada | Anomalía | `A24_UNVERIFIED_SIGNATURE` |
| Evidencia caducada | Anomalía | `A25_EXPIRED_EVIDENCE` |
| Fecha de evidencia ilegible | Anomalía | `A26_EVIDENCE_TIME_UNPARSEABLE` |
| Referencia reutilizada | Anomalía | `A27_REUSED_REFERENCE` |
| Confirmar sin evidencia suficiente | Anomalía crítica | `A30_CONFIRMATION_WITHOUT_EVIDENCE` |
| Lo declarado contradice lo medido | Anomalía | `A31_CLAIM_VS_MEASUREMENT` |
| HTTP 200 con cuerpo de error | No es lectura | `A05_HTTP200_WITH_ERROR_BODY` |
| Perfil de otro UID | Anomalía crítica | `A01_IDENTITY_MISMATCH` |
| Emisor que no es Free Fire | Anomalía | `A02_FOREIGN_IDENTITY_ISSUER` |
| Campo ausente leído como 0 | Anomalía | `A06_EMPTY_READ_AS_ZERO` |
| Contador que baja | Delta negativo, sin entrega | `test_decrease_is_not_a_delivery` |
| Movimiento con evidencia pero sin cambio | Ni «confirmado» ni «cambio observado» | `test_operation_recorded_without_counter_change` |
| Evidencia de proveedor sin fuente independiente | No es `confirmacion_independiente` | `test_independent_confirmation_requires_two_sources` |

---

## 8. Prueba controlada end-to-end (modo laboratorio)

La restricción de la misión prohíbe un envío real. La prueba se ejecuta contra
la **autoridad sintética de laboratorio**, que modela a un actor **externo**
(el experimento de M46): no envía ningún like, solo mueve el contador del doble
de prueba. Reproducción exacta:

```bash
cd backend
O="--dir /tmp/m52_demo --uid 100000001 --region BR --mode lab --interval 15"
../.venv/bin/python -m scripts.profile_observer SELFTEST $O
../.venv/bin/python -m scripts.profile_observer START   $O        # daemon real
../.venv/bin/python -m scripts.profile_observer STATUS  $O
../.venv/bin/python -m scripts.profile_observer MARK_START $O
../.venv/bin/python -m scripts.profile_observer SNAPSHOT $O       # ANTES
../.venv/bin/python -m scripts.profile_observer LAB_SET_LIKES $O --likes 1337
../.venv/bin/python -m scripts.profile_observer SNAPSHOT $O       # DESPUES
../.venv/bin/python -m scripts.profile_observer MARK_END  $O
../.venv/bin/python -m scripts.profile_observer REPORT    $O
../.venv/bin/python -m scripts.profile_observer STOP      $O
```

### Resultado observado (sesión real del 2026-10-29)

| Elemento | Valor |
|---|---|
| `STATUS` tras `START` | `LABORATORIO_LISTO`, `alive=true`, `readings=1` |
| `SNAPSHOT` antes | `likes=1000` |
| `SNAPSHOT` después | `likes=1337` |
| Delta neto | **337** |
| Veredicto | **`correlacion_temporal`** |
| Etiquetas | `cambio_observado`, `correlacion_temporal` |
| Segundos de `MARK_END` al primer incremento | −0.205 (dentro de la ventana) |
| Registros en el almacén | 8, `chain_ok=true` |
| Tipos de evento | `session_start, reading, mark_start, reading, lab_authority_change, reading, mark_end, session_stop` |
| Anomalías | `A16_PARTIAL_PROFILE_COUNTER_OK` (info, perfil parcial) |
| `honesty.dispatch_performed` | `false` |

Puntos que la evidencia sostiene y puntos que **no**:

- **Sostenido:** el contador pasó de 1000 a 1337 entre dos lecturas de la misma
  sesión, con la ventana marcada en medio; el registro es íntegro.
- **No sostenido:** que ese cambio sea una entrega de likes. No hubo envío, no
  hay `dispatch_ref` de proveedor y la fuente es sintética. El veredicto lo dice.

### Contraprueba de honestidad

Cuando la ventana es amplia y el incremento ocurre **antes** de `MARK_END`, el
veredicto baja a `cambio_observado` y el informe añade: «El primer incremento se
observó antes del fin marcado; el orden temporal no respalda la ventana»
(`test_increase_before_mark_end_weakens_the_window`).

---

## 9. Defectos encontrados y corregidos

| ID | Defecto | Evidencia | Corrección |
|---|---|---|---|
| **D52-1** | El saneado redactaba por *forma* del valor pero no por *nombre de clave*: un `api_key` con forma no reconocible sobrevivía al registro | `test_store_redacts_secrets_before_persisting` falló | Redacción estructural en diccionarios usando `_SENSITIVE_KEY_RE` de `app/validation.py` |
| **D52-2** | Un `STOP` por canal de control **y** el `finally` del bucle escribían **dos** `session_stop` (evento duplicado, justamente lo que la regla A12 marca) | La sesión de demostración mostró 2 `session_stop` | `stop()` es idempotente: si ya hay cierre, no escribe otro registro |
| **D52-3** | Dos `try/except: continue` en la reconstrucción de lecturas (B112): un error real se tragaba en silencio dentro de un bucle | Gate de bandit (`tests/test_m19_bandit_gate.py`) | Se extrajo `_safe_reading_from_record()`, que devuelve `None` y deja el fallo en un solo sitio visible |

---

## 10. Verificación

| Comprobación | Resultado |
|---|---|
| Suite backend completa | **1314 passed**, 0 failed (antes de M52: 1232) |
| Pruebas nuevas de M52 | **82** (44 observador/almacén + 38 adversariales) |
| Gate de bandit | OK: 0 medio/alto; los LOW son los conocidos y justificados |
| `smoke.sh` | `SMOKE OK` |
| `SELFTEST` del observador | `ok=true`, sin tráfico real |
| Integridad del registro | `chain_ok=true` en todas las sesiones de prueba |
| Dry-run | intacto (`true` / `simulated` / base URL vacía) |

### Hallazgos de bandit y su justificación

Se añadieron dos entradas LOW a `KNOWN_LOW` (`B404`/`B603` en
`scripts/profile_observer.py`): el lanzador construye una **lista de argumentos
fija** desde `sys.executable` más banderas literales y el UID/región del
operador; nunca ejecuta un shell ni algo que el llamador no controlara ya.

---

## 11. Limitaciones y riesgos

1. **No hay proveedor real verificado.** Toda la operación de M52 es de
   observación. Sin una fuente autorizada, el observador no tiene nada real que
   leer (`BLOQUEADO_SIN_FUENTE_REAL` en modo `real`).
2. **La correlación no es causalidad.** Está dicho en el veredicto y en las
   limitaciones de cada informe.
3. **El canal de control es local.** Funciona entre terminales del mismo host;
   no es un bus entre máquinas.
4. **La app Android no entra en M52.** No se generó APK en esta misión; el
   observador es una herramienta de operador.
5. **El estado vive en disco.** Borrar el directorio de sesión borra la
   evidencia; no hay réplica.

---

## 12. Archivos producidos

| Archivo | Líneas | SHA-256 |
|---|---|---|
| `backend/app/forensic_store.py` | 382 | `109c83c485ec5f7714ad69c4d5268227243f417c13edea3d6953cd4444380d5e` |
| `backend/app/profile_readings.py` | 341 | `56cef5e7e2369081e7d780774de7d6025e5438689a9b576a02bd85d0a7afc46a` |
| `backend/app/profile_anomalies.py` | 627 | `649efe049f4e8089a90c54342f59f9a204e476c0ee9e8d08f299fe37d74bbab3` |
| `backend/app/temporal_correlation.py` | 432 | `bdc1ea6e23cbc8f7cdc5700e436778baee730ade7e536cae28741f9a33bcfc99` |
| `backend/app/profile_observer.py` | 1265 | `16d633bb034ab5970efd823f50230dd51f64b14a8928cc18d004ec56668e8f78` |
| `backend/scripts/profile_observer.py` | 249 | `287e6a9a4ee6fe0df9306b76d8e73042980329d5e7eb63cc8fb992b06a9b0444` |
| `backend/tests/test_m52_profile_observer.py` | 523 | `076d2c667de3ae8e5a841cb4dea807813baa11a64e05bd55d726cea2c936d088` |
| `backend/tests/test_m52_adversarial_evidence.py` | 418 | `36bdf27c2f3451bd29cfc5783f607aaacd173d0c973a3c652d27fd363b96de3f` |
| `backend/scripts/bandit_gate.py` | — | `a08fb0f9950eccea03c64f58cd3ba793f8c492409f63bf42f3a96f9925a2e898` |
| `AGENTS.md` (reglas 20–22 + comandos) | — | `0e5b688f019277220614390d8792983fb44a71bf36ce13b93d33d3c3042925e5` |
| `.env.example` (sección M52) | — | ver `SHA256SUMS.txt` |
| `docs/MISSION52_PROFILE_FORENSICS.md` | este informe | ver `SHA256SUMS.txt` |

---

## 13. Recomendación técnica (siguiente paso)

1. **Conseguir una fuente de perfil autorizada** (URL + clave en el backend,
   nunca en el APK) y comprobar primero con `--mode real` que el observador
   alcanza `ESPERANDO_PRUEBA` leyendo el perfil **propio** del usuario. Sin eso,
   no hay nada real que correlacionar.
2. **Hacer una única prueba consentida** sobre el UID del propio usuario: marcar
   la ventana, registrar antes y después, y dejar que el veredicto hable. Si el
   contador no se mueve, el resultado honesto es `sin cambio`, no un éxito.
3. **No conectar el observador al camino de dispatch** hasta que exista evidencia
   de proveedor verificable. El valor de M52 es precisamente que separa «lo que
   veo» de «lo que puedo probar».
4. **Llevar el observador a la app Android** solo como *visor* del informe
   (consumir el JSON del backend), nunca con la clave del proveedor dentro.
