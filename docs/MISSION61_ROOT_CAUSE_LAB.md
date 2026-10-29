# MISIÓN 61 — GALAXY ROOT-CAUSE LAB

**Proyecto:** LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M58, M59, M60 (sin reconstruir nada)

Objetivo: determinar, con pruebas reproducibles, qué explica las discrepancias
observadas y qué falta para una integración legítima. El resultado honesto es que
**los defectos propios probados están descartados** y lo que queda es un
**bloqueo externo**: falta una fuente autorizada de lectura y escritura. El
sistema sigue en `dry_run=True`, proveedor `simulated`, URLs reales vacías.

---

## 1. Auditoría y reproducción (Fase 1)

| Comprobado | Resultado |
|---|---|
| Rama / HEAD | `feature/galaxy-profile-intelligence` / `07105b0` |
| Estado Git | 35 modificados + 118 untracked preexistentes, **intactos** |
| Módulos M52–M60 revisados | `traffic_lab`, `android_agent`, `galaxy_engine`, `task_queue`, `observation_ledger`, `profile_readings`, `profile_anomalies`, `temporal_correlation`, `experiment`, `integration_readiness` |
| Suite completa | **1544 passed** antes de M61 (reproducido) |
| M60 reproducido | 44 pruebas (28 + 16) en verde con las capturas sintéticas |
| Invariantes | `dry_run=True`, `provider=simulated`, base_url/perfil vacías |

Huecos detectados y **corregidos en M61**: no existía un lugar que clasificara las
discrepancias por *tipo* sin mezclar causas, ni una sesión guiada reanudable, ni
un informe de causa raíz ejecutable.

---

## 2. Clasificador de discrepancias (Fase 2)

`backend/app/discrepancy_classifier.py` — **12 tipos**, cada uno independiente, de
modo que dos causas distintas nunca se funden en un solo hallazgo:

| Código | Tipo | Gravedad |
|---|---|---|
| D01 | contador visual difiere de la lectura | media |
| D02 | lectura posiblemente antigua (edad o caché) | media |
| D03 | región declarada ≠ devuelta | alta |
| D04 | UID devuelto ≠ solicitado | alta |
| D05 | lectura derivada, no independiente | media |
| D06 | HTTP 2xx con error de aplicación | alta |
| D07 | timeout / resultado externo incierto | alta |
| D08 | proceso activo sin evidencia de sesión | baja |
| D09 | evento de UI declarado sin cambio de contador | media |
| D10 | conexión sin atribución demostrada | baja |
| D11 | fuente real no configurada | crítica |
| D12 | inconcluso por falta de evidencia | info |

Cada hallazgo incluye: **código, gravedad, evidencia, explicaciones alternativas,
confianza (alta/media/baja) y la siguiente prueba recomendada**. Si falta un dato
(`None`), el clasificador **calla**: un dato ausente nunca se convierte en
hallazgo. No atribuye nada a caché, región, servidor o cliente sin una prueba que
las distinga.

---

## 3. Sesión guiada (Fase 3)

`backend/app/guided_session.py` + comandos `session` en `galaxy_engine`:

* ID único de ensayo; se guardan UID, región y versión del cliente (**sin secretos**).
* Pasos: `capture`, `perfil_abierto`, `pulsacion_like`, `resultado_visible`,
  `error_visible`, `contador_actualizado`, `finish`/`cancel`.
* **Declarado vs observado**: los pasos manuales se guardan como
  `declarado_por_usuario`; los que llevan un valor leído (sha256, contador) como
  `observado`. Nunca se mezclan. Una pulsación declarada **no** prueba un cambio.
* **Reanudable sin duplicar**: clave de idempotencia por paso; `--resume` continúa
  un ensayo abierto y repetir un paso devuelve `reused: true`.
* Hashes SHA-256 de los archivos adjuntos; informe JSON/Markdown del ensayo.
* Cancelar conserva los pasos ya registrados.

---

## 4. Investigación multicapa (Fase 4)

| Capa | Qué se puede verificar | Qué no |
|---|---|---|
| A. Interfaz/estado | proceso activo (SO), acciones declaradas, errores visibles | sesión autenticada y estado interno (no se leen) |
| B. Red | conexiones nuevas/persistentes, DNS en claro, tiempos | contenido TLS/QUIC (opaco) |
| C. Contador | valores con fuente, identidad y timestamp | cambio confirmado sin fuente real |
| D. Backend | cola, dedupe, HTTP vs aplicación, estados inciertos | efecto externo real |
| E. Compatibilidad | paquete, versión, permisos, dependencias | rechazo real del servicio |
| F. Fuentes | interfaces documentadas | **autorización de uso** |

No se implementó bypass de TLS, extracción de tokens ni replay de solicitudes.

---

## 5. Hipótesis y experimentos (Fase 5)

`backend/app/root_cause_investigation.py` define 8 hipótesis (H1–H8), cada una con
observación, hipótesis, alternativas, **prueba mínima**, resultado esperado
(verdadero/falso), resultado obtenido, limitaciones, conclusión y confianza.

| H | Capa | Hipótesis | Estado |
|---|---|---|---|
| H1 | C | El desfase de contador es retraso de propagación | bloqueado |
| H2 | C | El UID se resuelve en otra región | bloqueado |
| H3 | D | El backend no confunde 2xx con operación lograda | no_reproducido (defecto descartado) |
| H4 | D | La cola reintenta tareas inciertas | no_reproducido (defecto descartado) |
| H5 | B | El contenido TLS es inspeccionable sin clave | reproducido (es opaco) |
| H6 | A | Se infiere la sesión desde el proceso | no_reproducido (defecto descartado) |
| H7 | F | El bloqueo es de autorización, no técnico | reproducido |
| H8 | E | Un fallo de entorno = rechazo del servicio | no_reproducido (defecto descartado) |

---

## 6. Matriz de causa raíz (Fase 6)

`investigate` emite la matriz con 8 categorías y estados. Resumen real:

```
no_reproducido: 3 | evidencia_parcial: 2 | reproducido: 1 | bloqueado: 5
```

* **Errores propios (1):** ninguno reproducible. Cola incierta y HTTP-vs-aplicación
  probados y descartados. Ninguna fila marca como error de Free Fire algo que solo
  vimos en nuestros módulos.
* **Límites Android/Termux (2):** captura sin root limitada; `ps` puede ocultar
  procesos. Evidencia parcial.
* **Cifrado (3):** TLS/QUIC opaco. Reproducido.
* **Identidad/región/contador (4):** bloqueado sin fuente real.
* **Fallos de red (5):** transporte separado del servicio. No reproducido.
* **Falta fuente de lectura (6) y de escritura (7):** bloqueado.
* **Hipótesis no demostradas (8):** H1, H2 (bloqueadas) y las de evidencia parcial.

---

## 7. Integración y seguridad (Fase 7)

Reutiliza M52–M60; la sesión guiada enlaza con `task_queue` (idempotente) y
`ForensicStore` (cadena de integridad). Se mantiene `LIKES999_DRY_RUN=true`,
`LIKES999_PROVIDER=simulated`, URLs reales vacías, sin escritura externa
automática y sin secretos en registros, informes o Git. El módulo de investigación
**no envía likes ni activa un proveedor real**.

---

## 8. Pruebas y entregables (Fase 8)

| Prueba | Nº | Cubre |
|---|---|---|
| `test_m61_discrepancy_classifier.py` | 27 | los 12 tipos, silencio sin datos, independencia de causas, resumen |
| `test_m61_guided_session.py` | 20 | módulo y CLI: begin/resume, declarado vs observado, dedupe, cancelar, diagnose |
| `test_m61_root_cause.py` | 11 | integridad de hipótesis, matriz, invariantes, comando `investigate` |

**Suite completa: 1602 passed** (+58) · **Bandit OK** (0 medio/alto) · **SMOKE OK** ·
**Daemons: 0** · invariantes verificadas.

### Comandos exactos (Termux)

```bash
# Sesión guiada
python -m scripts.galaxy_engine session begin --trial ensayo1 --uid 100000001 --region BR
python -m scripts.galaxy_engine session capture --trial ensayo1 --path /sdcard/Download/accion.pcap
python -m scripts.galaxy_engine session perfil_abierto --trial ensayo1
python -m scripts.galaxy_engine session pulsacion_like --trial ensayo1
python -m scripts.galaxy_engine session contador_actualizado --trial ensayo1 --likes 150 --source visual
python -m scripts.galaxy_engine session finish --trial ensayo1

# Clasificador y causa raíz
python -m scripts.galaxy_engine diagnose --session ensayo1
python -m scripts.galaxy_engine investigate --out ~/likes999/investigation
```

### Archivos

**Nuevos:** `backend/app/discrepancy_classifier.py`, `backend/app/guided_session.py`,
`backend/app/root_cause_investigation.py`, `backend/tests/test_m61_*.py` (3),
`docs/MISSION61_ROOT_CAUSE_LAB.md`.

**Modificados:** `backend/scripts/galaxy_engine.py`, `scripts/build-termux-engine.py`,
`packaging/termux/engine/README.txt`, `AGENTS.md`, `docs/SHA256SUMS.txt`,
`dist/LIKES999-termux-engine.zip`.

### Hashes SHA-256

```
99c6706d… discrepancy_classifier.py   d6a56c57… guided_session.py
2d8a292e… root_cause_investigation.py aac2817d… galaxy_engine.py
4eb66428… test_m61_discrepancy_classifier.py
50d37739… test_m61_guided_session.py  f0740c43… test_m61_root_cause.py
c39abaff… LIKES999-termux-engine.zip
```

---

## 9. Limitaciones demostradas

* Sin fuente real autorizada no hay valor de contador que comparar: H1, H2 y la
  categoría 4 quedan bloqueadas, no resueltas.
* El contenido TLS/QUIC permanece opaco; no se descifra.
* La captura sin root está limitada al espacio de red de Termux.
* La matriz es una lectura de **nuestro** estado; no demuestra ningún
  comportamiento de Free Fire.
* Zona horaria y transcripción del operador son fuentes de error humano que la
  sesión guiada reduce pero no elimina.

---

## 10. Raíz identificada y siguiente experimento mínimo

**Raíz, con la evidencia disponible:** el bloqueo es **externo y de autorización**.
`assess_readiness()` lo confirma: faltan `LIKES999_PROVIDER_API_KEY` y
`LIKES999_PROVIDER_AUTHORIZATION_REFERENCE` (categoría *autorización*), además de
la configuración técnica de lectura/escritura. Ningún cambio de código lo
resuelve. Los defectos propios probados (H3, H4, H6, H8) quedaron **descartados**.

**Siguiente experimento mínimo recomendado:** obtener una **fuente autorizada de
lectura** del contador (aunque no de escritura) y ejecutar la sesión guiada dos
veces sobre el mismo UID con la misma fuente, separadas 60 s, para distinguir
retraso de propagación (H1) de error de lectura. Es no destructivo y no requiere
ninguna escritura. Sin esa fuente, seguir insistiendo no aporta evidencia.

---

Sin commit/push/merge/deploy. Cambios previos preservados. Ningún resultado
sintético se presenta como observación real.
