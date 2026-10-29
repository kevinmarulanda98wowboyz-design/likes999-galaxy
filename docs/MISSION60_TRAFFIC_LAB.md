# MISIÓN 60 — LIKES999 TRAFFIC LAB + CLIENT OBSERVER

**Proyecto:** LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M40–M59

Objetivo: añadir al GALAXY ENGINE una herramienta **local** que lea capturas de
tráfico y eventos, compare un control con una acción y clasifique lo que ve sin
inventar nada. Se extiende el motor de M59; **no se reconstruyó nada** y sigue
**sin enviar likes** (`dry_run=True`, proveedor `simulated`, URLs vacías).

---

## 1. Verificación de M59 (Fase 1)

| Comprobado | Resultado |
|---|---|
| Rama | `feature/galaxy-profile-intelligence` (sin commits) |
| Cambios locales | 35 modificados + 98 untracked preexistentes, **intactos** |
| CLI del motor | `galaxy_engine.py` funciona: `status` → `dry_run=true`, `verdict=bloqueado` |
| `doctor` | exit 3 (bloqueo externo `proveedor_autorizado`), como se esperaba |
| Agente Android | `scripts/android_agent.py` existe y responde |
| ZIP portable | `dist/LIKES999-termux-engine.zip`, sha256 `ff7d40fa…` (antes de M60) |
| Pruebas M59 | 55 passed |

No se tocó ningún archivo del usuario.

---

## 2. Traffic Lab (Fase 2) — `backend/app/traffic_lab.py`

Módulo **solo stdlib**. No usa `scapy`, `tshark` ni `tcpdump` (no estaban
instalados; ver §3). Lee los formatos documentados directamente:

* **PCAP** clásico: cabecera global de 24 B + registros por paquete.
* **PCAPNG**: bloque de sección + bloque de interfaz + bloques de paquete.
* **Registros de texto** (`.txt/.log/.csv/.jsonl/.json`): una línea por evento,
  con ISO o epoch.

Capacidades reales:

| Función | Cómo |
|---|---|
| Importar capturas | `load_capture` elige parser por *magic*, no por extensión |
| Importar eventos | `parse_text_log` (ISO/epoch, JSONL, `clave=valor`) |
| Identificador de ensayo | `--trial`; clave de idempotencia en la cola |
| Marcas manuales | `ManualMark` con hora y zona; `--mark ISO:etiqueta` o `--marks-file` |
| Metadatos | IP origen/destino, puertos, protocolo, duración, paquetes, bytes |
| DNS | Solo DNS en texto claro (puerto 53/5353); DoH/DoT se reporta **no disponible** |
| Comparar control/acción | `compare_trials` separa conexiones **nuevas** y **persistentes** |
| Patrones repetidos | `repeated_patterns` cruza varios ensayos |
| Informes | JSON + Markdown (`write_report`) |
| Hashes | SHA-256 de cada archivo de origen (`sha256_file`) |

**Clasificación honesta** (mismo vocabulario que M57):

* `observado` — leído del archivo (puerto, conteo).
* `correlacionado` — conexión **nueva** dentro de ±ventana de una **marca manual**.
* `probable` — patrón que se repite en varios ensayos.
* `no_demostrado` — algo que los datos no sostienen.

Reglas que evitan el autoengaño:

* Una conexión nueva **sin** marca cercana es `no_demostrado`, nunca
  `correlacionado`. La cercanía temporal no prueba causalidad.
* El contenido TLS/QUIC es **opaco**: se cuenta y se declara como limitación.
* Un enlace o protocolo no soportado se cuenta como `otro`; no se adivina.
* Si no hay DNS en claro, se dice; no se inventan nombres.

---

## 3. Termux (Fase 3)

Comprobación de dependencias en el entorno real:

```
$ python -c "import scapy"        → ModuleNotFoundError
$ which tshark tcpdump            → (nada)
$ pip download --no-deps scapy    → scapy-2.8.0 disponible si se quisiera
```

Decisión: **no depender de nada externo**. El parser PCAP/PCAPNG es propio, así
que el laboratorio corre en el teléfono con el Python de Termux y sin root. Si un
día se quiere `tshark`, se instala aparte; aquí no es necesario.

Comandos (idénticos en PC y en Termux):

```
python -m scripts.traffic_lab_cli analyze  --pcap CAPTURA
python -m scripts.traffic_lab_cli compare  --control A --action B --trial T [--mark ISO:etiqueta]
python -m scripts.traffic_lab_cli report   --json reports/trial_T.json
python -m scripts.traffic_lab_cli patterns --json R1.json --json R2.json
```

Manejo de errores y límites:

| Caso | Código | Mensaje |
|---|---|---|
| Archivo vacío | `archivo_vacio` | "El archivo esta vacio" |
| Formato ajeno | `formato_no_soportado` | "no es PCAP, PCAPNG ni registro de texto" |
| PCAP truncado | `pcap_truncado` | "demasiado pequeno para ser un PCAP" |
| Archivo grande | `archivo_demasiado_grande` | límite por defecto 64 MB (`--max-mb`) |
| Marca inválida | `marca_invalida` | "usa ISO:etiqueta" |
| Un solo ensayo | `pocos_ensayos` | "Se necesitan al menos 2 ensayos" |

Capturar desde el teléfono (sin root): (1) `tcpdump` de Termux si el dispositivo
lo permite; (2) capturar en un PC y copiar el `.pcap` a `/sdcard/Download/`;
(3) usar solo un registro de texto, siempre disponible.

---

## 4. Client Observer (Fase 4) — `backend/app/android_agent.py`

Ampliación del agente de M59, sin leer nunca datos internos de la app:

| Nuevo | Qué registra |
|---|---|
| `observe()` | observación con marca de tiempo: paquete, versión, proceso, acciones, errores, capturas |
| `record_error()` | error **visible** (código/mensaje), con su fuente |
| `link_capture()` | relación **temporal** con una captura (ruta + sha256), sin leerla |

El agente mantiene separados tres hechos que **no** son lo mismo: proceso en
ejecución (lo ve el SO), sesión autenticada (NO lo observa) y operación
completada (NO lo observa). No extrae tokens, cookies, contraseñas ni memoria.
No hay autoclicker ni automatización de envío: el laboratorio observa acciones
**permitidas** y analiza sus evidencias.

---

## 5. Integración M52–M59 (Fase 5)

* Cada `compare` encola una tarea (`task_queue`) con clave de idempotencia
  `traffic:{trial}:{sha_control}:{sha_accion}` → un ensayo ya analizado se
  **reutiliza** en lugar de repetirse.
* Cada ensayo escribe un registro en el `ForensicStore` (JSONL con cadena de
  integridad) con id, fuente, timestamp, hashes, observaciones, errores, datos
  vs. inferencias, limitaciones y conclusión.
* Reutiliza el vocabulario de estados de M57 y el formato de informes existente.
* **No** se cambió el proveedor simulado ni se habilitaron operaciones externas.

---

## 6. Pruebas (Fase 6)

Capturas **sintéticas** construidas en el test (`tests/synthetic_captures.py`),
marcadas como tales. Sin red; nunca se contacta la infraestructura de Free Fire.

| Fichero | Pruebas | Cubre |
|---|---|---|
| `test_m60_traffic_lab.py` | 28 | válidos/ inválidos, sin paquetes, DNS sí/no, cifrado, marcas y ventana, patrones, hashes, zona horaria, archivo grande |
| `test_m60_traffic_cli_and_agent.py` | 16 | CLI real (analyze/compare/report/patterns), idempotencia, errores, extensiones del agente |

**Suite completa: 1544 passed** (+44 vs M59) · **Bandit: OK** (0 medio/alto) ·
**SMOKE: OK** · **Daemons: 0** · Invariantes: `dry_run=True`,
`provider=simulated`, URLs vacías.

Casos exigidos y su resultado: archivos válidos ✅ e inválidos ✅; ausencia de
paquetes ✅; DNS presente ✅ y ausente ✅; conexiones persistentes ✅; eventos
repetidos ✅; timestamps con zona ✅; datos cifrados ✅; archivos grandes (2000
conexiones) ✅; exportación y hashes ✅; errores sin falsos positivos ✅.

---

## 7. Entregables (Fase 7)

1. **Código:** `backend/app/traffic_lab.py`, `backend/scripts/traffic_lab_cli.py`,
   extensiones en `backend/app/android_agent.py` y `backend/scripts/android_agent.py`.
2. **Comandos:** §3 y el README del paquete.
3. **Pruebas:** §6 (1544 passed).
4. **Dependencias:** solo Python ≥ 3.10 (stdlib). Sin scapy/tshark/tcpdump.
5. **ZIP actualizado:** `dist/LIKES999-termux-engine.zip` — 38 archivos,
   sha256 `5f889452…`; probado **sin fastapi** en `/tmp`.
6. **Importar una captura real:** copiar el `.pcap` a `/sdcard/Download/` y
   ejecutar `analyze`/`compare` (README §"COMO CAPTURAR EN EL TELEFONO").
7. **Limitaciones:** §8.
8. **Próximo paso:** §9.

---

## 8. Limitaciones demostradas

* Solo se interpreta Ethernet, RAW y Linux-cooked; IPv4/IPv6; TCP/UDP. Otros
  enlaces/protocolos se cuentan como `otro`.
* El contenido TLS/QUIC es **opaco**; no se descifra ni se intenta.
* DNS cifrado (DoH/DoT) es invisible: se reporta como no disponible.
* IPv6 con cabeceras de extensión no se recorre (caso raro; se cuenta como no
  interpretado).
* Correlación ≠ causalidad: una conexión junto a una marca es `correlacionado`,
  nunca prueba de que esa acción la originó.
* En Android moderno la captura sin root está limitada al espacio de red de
  Termux; para tráfico de otras apps suele hacer falta capturar en un PC.

---

## 9. Próximo paso concreto

Añadir al laboratorio un **modo de sesión guiada** que, en el teléfono, registre
automáticamente la marca al pulsar y adjunte el `sha256` de la captura, para que
un operador produzca ensayos control/acción repetibles sin escribir rutas a mano.
Sigue **sin** envío real: el bloqueo de proveedor autorizado (M58) permanece.

---

## 10. Archivos

**Nuevos:** `backend/app/traffic_lab.py`, `backend/scripts/traffic_lab_cli.py`,
`backend/tests/synthetic_captures.py`, `backend/tests/test_m60_traffic_lab.py`,
`backend/tests/test_m60_traffic_cli_and_agent.py`,
`docs/MISSION60_TRAFFIC_LAB.md`.

**Modificados:** `backend/app/android_agent.py`, `backend/scripts/android_agent.py`,
`scripts/build-termux-engine.py`, `packaging/termux/engine/README.txt`,
`AGENTS.md`, `docs/SHA256SUMS.txt`, `dist/LIKES999-termux-engine.zip`.

Sin commits/push/merge/deploy. Sin secretos en el ZIP, en los ejemplos ni en Git.
