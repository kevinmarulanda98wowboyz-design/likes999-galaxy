# Misión 54 — LIKES999 CONTROLLED EXPERIMENT ENGINE

**Motor de experimentos controlados para comparar lo que un bot de Hyperlikes
*declara* con lo que una lectura independiente *mide*, sobre una cuenta propia.**

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Estado:** completada (motor + CLI + pruebas + reconocimiento)
**Entregable único de la misión.**

---

## 0. Veredicto en una frase

Existe ya un **método reproducible de un solo evento** que toma el mensaje del
proveedor (la tarjeta que copias de tu pantalla), lo registra con su SHA‑256,
comprueba si su «después» es un valor **derivado** por aritmética, y lo compara
con **dos lecturas independientes** del contador —antes y después— de una fuente
de perfil autorizada. Cuando no hay fuente real, el resultado honesto es
**`INCONCLUSO`**, nunca una entrega. El envío real sigue **desactivado**
(`LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`).

---

## 1. Diagnóstico: qué funciona realmente (auditado hoy)

Se inspeccionó el repositorio antes de tocar nada. No se asumió ningún despliegue.

| Componente | Estado real | Evidencia |
|---|---|---|
| Rama | `feature/galaxy-profile-intelligence`, sin commits/push | `git branch --show-current` |
| Daemon del observador | **No hay ninguno corriendo** | `ps aux \| grep profile_observer DAEMON` → 0 |
| M52/M53 (observer, adaptador Discord, hash‑chain) | Presentes, **no** desplegados | ficheros en `backend/app/`, `backend/tests/` |
| `dry_run` | **`True`** | `settings.dry_run` |
| `active_provider` | **`simulated`** | `settings.active_provider` |
| `provider_base_url` | **`''`** (vacío) | `settings.provider_base_url` |
| `profile_api_base_url` | **`''`** (sin fuente real) | `settings.profile_api_base_url` |
| Regiones aceptadas | `BR, SAC, US, NA` | `settings.allowed_regions` |
| Fuente de lectura real | Existe (`HttpProfileSource`, solo‑lectura) pero **no configurada** | `profile_source.py` |

**Conclusión del diagnóstico:** la mitad de *lectura* está lista y es honesta; la
mitad de *escritura* (hacer que el contador se mueva) **no tiene interfaz
autorizada**. Por eso el motor solo puede comparar, no enviar.

---

## 2. El motor de experimentos

### 2.1 Estados explícitos (`backend/app/experiment.py`)

```
PREPARADO ──begin──▶ OBSERVANDO ──event──▶ EVENTO_RECIBIDO
                                                │
                        ┌───────────────────────┼───────────────────────┐
                        ▼                       ▼                       ▼
                 CAMBIO_OBSERVADO         DISCREPANCIA             INCONCLUSO
```

| Estado | Significa |
|---|---|
| `PREPARADO` | Construido; sin lectura base |
| `OBSERVANDO` | Hay lectura base; la ventana está abierta |
| `EVENTO_RECIBIDO` | Se registró el mensaje del proveedor; falta la lectura de cierre |
| `CAMBIO_OBSERVADO` | El contador medido se movió entre la lectura base y la de cierre |
| `DISCREPANCIA` | Lo declarado y lo medido no cuadran (o lo declarado no se sostiene) |
| `INCONCLUSO` | No hay datos reales, usables y suficientes para afirmar nada |

**Nunca existe un estado «confirmado».** El resultado más fuerte posible es un
cambio observado con correlación temporal, no una prueba de causalidad.

### 2.2 Separación estricta de las tres cosas

El motor mantiene **separados** y etiquetados:

1. **El mensaje original del proveedor** — el texto tal cual (redactado) + su
   SHA‑256. Es lo que el bot dijo.
2. **Los valores declarados** — `antes`, `enviados`, `después` extraídos de la
   tarjeta. Son la *afirmación* del bot, nunca una medición.
3. **Las lecturas independientes** — valores del contador leídos de una fuente de
   perfil real autorizada, antes y después.

### 2.3 Detección de `DESPUÉS = ANTES + ENVIADOS`

Regla central, codificada y recalculada en cada informe:

> Si `después == antes + enviados`, el «después» es un valor **derivado por
> aritmética**. No es una segunda lectura del contador. El motor lo marca
> (`after_is_derived = True`, etiqueta `despues_derivado`) y **no** lo cuenta como
> cambio.

Ejemplo real de la evidencia previa: `23511 + 194 = 23705` → el después es
derivado. Una tarjeta coherente consigo misma no prueba nada sobre el juego.

### 2.4 Anomalías de calidad de datos (serie A50+, nuevas)

| Código | Severidad | Caso |
|---|---|---|
| `A50_SOURCE_NOT_REAL` | alta | La fuente de lectura no es real (simulada/laboratorio) |
| `A51_STALE_READINGS` | media | Lecturas atrasadas (más viejas que el máximo) |
| `A52_PROVIDER_ERRORS` | media | La fuente reportó errores o no se consultó |
| `A53_AMBIGUOUS_IDENTITY` | alta | Alguna lectura no confirma que el perfil sea del UID objetivo |
| `A54_DUPLICATE_READINGS` | media | Dos lecturas comparten instante de observación |
| `A55_COUNTER_DECREASE` | media | El contador disminuyó entre lecturas ordenadas |

La identidad ambigua es **degradante**: si una lectura usada no confirma la
identidad, el resultado pasa a `INCONCLUSO` aunque el contador se haya movido
(no se puede atribuir el cambio al UID).

---

## 3. El primer experimento autorizado viable

### 3.1 CLI de un solo evento (`backend/scripts/experiment.py`)

```bash
cd backend

# 1) Base: abre la ventana y toma la lectura inicial.
python -m scripts.experiment start  --dir /tmp/e1 --uid <TU_UID> --region BR --mode real

# 2) Mensaje: registra la tarjeta que copiaste del bot.
python -m scripts.experiment event  --dir /tmp/e1 --uid <TU_UID> \
    --text-file tarjeta.txt \
    --source-ref "https://discord.com/channels/<guild>/<channel>"

# 3) Cierre: lectura final + informe exportable (JSON y Markdown).
python -m scripts.experiment close  --dir /tmp/e1 --uid <TU_UID>

# 4) Releer el informe sin volver a leer.
python -m scripts.experiment report --dir /tmp/e1 --uid <TU_UID>
```

### 3.2 Demostración real (laboratorio, sin consumir créditos)

Sesión `/tmp/m54demo`, UID de prueba `100000001`, tarjeta con
`antes=1000, enviados=200, despues=1200`:

| Hora (UTC) | Paso | Detalle |
|---|---|---|
| 06:29:47.579 | `begin` | ventana abierta |
| 06:29:47.580 | `reading` | contador base = **1000** |
| 06:29:47.580 | `event` | tarjeta registrada, SHA `eef6db86…`, después derivado |
| 06:29:47.580 | `close` | ventana cerrada |

**Resultado:** `INCONCLUSO`, etiquetas `fuente_real_no_configurada` +
`causalidad_no_demostrada`, anomalía `A50_SOURCE_NOT_REAL`. Es decir: el motor
**se niega** a afirmar una entrega a partir de un sandbox. Eso es exactamente lo
que se buscaba.

### 3.3 Modo `real` bloqueado sin fuente

```bash
python -m scripts.experiment start --dir /tmp/e2 --uid <UID> --region BR --mode real
# → { "blocked": true, "reason": "fuente_real_no_configurada" }  (exit 3)
```

No se simula una lectura real: si no hay fuente autorizada, se informa el bloqueo.

---

## 4. Fuentes reales disponibles y limitaciones

### 4.1 Reconocimiento público (sin auth, sin créditos, 2026‑10‑29)

| Sitio | HTTP | Servidor | Qué es | Endpoint de envío |
|---|---|---|---|---|
| `likesff.com.br` | 200 | Next.js | Landing pública (pt‑BR) | **No documentado** |
| `api.freefirelike.com` | 200 | Cloudflare | Landing pública | **No documentado** |
| `api.freefirelike.com/docs` | 200 | Cloudflare | Página de docs pública | **No expone contrato de envío** |
| `freefirelike.com` | 200 | Cloudflare | Landing pública | **No documentado** |

Evidencia guardada y hasheada (ver §6). **No** se extrajeron sesiones, tokens ni
secretos; **no** se eludió Cloudflare ni ningún control de acceso. No se consumió
ningún crédito.

### 4.2 La fuente de lectura real que sí existe en el repo

`HttpProfileSource` (`app/profile_source.py`): emite **una sola `GET`** a
`{base_url}/info?uid=&region=`, nunca otro verbo, así que no puede cambiar estado
ni apuntando a un host equivocado. Está **deshabilitada hasta configurarse**
(`base_url` + `api_key`, solo en backend). Es la mitad legítima: una lectura.

### 4.3 Limitaciones

1. **Sin fuente real configurada**, todo experimento real queda `INCONCLUSO`.
2. **Sin interfaz de escritura autorizada**, no se puede hacer que el contador se
   mueva desde aquí; el motor solo compara.
3. La tarjeta del bot es una **afirmación**; nunca se eleva a evidencia.
4. La correlación temporal **no** es causalidad.
5. La región de la petición y la del perfil son hechos distintos; solo la del
   perfil es autoritativa.

---

## 5. Hipótesis ordenadas por evidencia

| ID | Hipótesis | Confianza | Base | Prueba que falta |
|---|---|---|---|---|
| H1 | El «después» de la tarjeta se calcula por suma, no se relee | **alta** | Aritmética reproducible (`23511+194=23705`) | — |
| H2 | El bot envuelve una API de terceros (`uid + region + amount + key`) | media | Patrón de landings + campos de la tarjeta | Contrato/URL autorizados |
| H3 | El «+N» mostrado no implica que el contador del juego subió | media | Derivación de H1 | Lectura propia antes/después con fuente real |
| H4 | La «cuota diaria» la decide el bot, no el juego | media | Formato de la tarjeta | Documentación del operador |
| H5 | «0 enviados» significa cuota agotada del UID | baja (hipótesis) | Inferencia | Respuesta del bot con cuota visible |

Ninguna se declara confirmada. El código no depende de H2, H4 ni H5.

---

## 6. Pruebas ejecutadas, resultados y evidencias

### 6.1 Pruebas

* `backend/tests/test_m54_experiment.py` — **26 pruebas**, todas verdes:
  transiciones de estado; `begin` dos veces rechazado; lectura antes de `begin`
  rechazada; coincidencia real → `CAMBIO_OBSERVADO`; después derivado marcado;
  contador plano → `DISCREPANCIA`; delta distinto → `DISCREPANCIA`; fuente lab →
  `INCONCLUSO`; sin evento → `INCONCLUSO`; lectura única → `INCONCLUSO`;
  identidad ambigua → `INCONCLUSO`; nunca «confirmado»; anomalías A50–A55;
  informe serializable; CLI lab completo; CLI `real` bloqueado (exit 3); `event`
  sin texto (exit 2).
* Suite completa del backend: **1370 passed**, 0 failed (antes de M54: 1344; +26).
* `scripts/bandit_gate.py`: **OK** (0 medio/alto).

### 6.2 Hashes (SHA‑256)

| Archivo | SHA‑256 |
|---|---|
| `backend/app/experiment.py` | `c37cac41cabcefe97031b12b6b02b66d251ac15e6008e0620738e1a4ac3b98fe` |
| `backend/scripts/experiment.py` | `4aa12a4a1fb8599cc1efa5b37cde046203a9fdde40d85488d55c60d757247fea` |
| `backend/tests/test_m54_experiment.py` | `176d846cc48a98530c6ef6c6c7e421c128fb43d40cd33dd58ab710ba0823a8d2` |
| Tarjeta de prueba (`/tmp/card54.txt`) | `eef6db862f3f812533c523d3b5cabbfaed1d4383c46dd65e7f2877433c7d088d` |
| Informe del experimento (`/tmp/m54demo.json`) | `623be37ca8334f5ade5cfa3f721652d3a6a4ddff4d87e7edf2c5a107190e22b9` |
| Landing `likesff.com.br` | `8038626703509ac8dd96da70f3995a0a662d6df29883ae2aaa595d256cd7a7bf` (contenido dinámico) |
| Landing `api.freefirelike.com` | `5815911cc67e308d79b05bf73aeeb1130e028f95d0640123475d1888bd6643a7` |
| Docs `api.freefirelike.com/docs` | `de09ce754fe305552c20b9d7b9b04669c634cc2f08123ebdd7808a74c4590e47` |
| Landing `freefirelike.com` | `799e05ab1e4b26a21436017b9deedb579b421e27cdc5eb306042c22926e48c4c` |

---

## 7. Pasos exactos para que hagas y verifiques la prueba real (sin exponer credenciales)

Estos pasos no piden tu contraseña de Free Fire ni tu token de Discord. La
credencial de la fuente de perfil, si existe, **se queda en el backend**.

### Paso 0 — Requisitos
- Un UID propio (tu cuenta) y la región correcta (`BR`, `SAC`, `US` o `NA`).
- Una **fuente de perfil autorizada** de solo lectura configurada en el backend
  (`LIKES999_PROFILE_API_BASE_URL` y `LIKES999_PROFILE_API_KEY`, nunca en el APK).

### Paso 1 — Confirmar que la fuente real está configurada
```bash
cd backend
python -m scripts.experiment start --dir /tmp/prueba --uid <TU_UID> --region BR --mode real
```
- Si responde `blocked: true`, **aún no hay fuente real**: no sigas, no habría
  medición. Configura el endpoint o hazlo en `--mode lab` para ensayar el flujo.
- Si responde con `baseline_likes`, anota ese número y la hora.

### Paso 2 — Solicita el like en el bot **tú mismo**
Usa tu cuenta en Discord y pide el like a Hyperlikes como lo harías normalmente.
**No compartas credenciales con nadie.** Copia el mensaje que te devuelva el bot.

### Paso 3 — Registrar el mensaje
```bash
python -m scripts.experiment event --dir /tmp/prueba --uid <TU_UID> \
    --text-file tarjeta.txt \
    --source-ref "https://discord.com/channels/<guild>/<channel>"
```

### Paso 4 — Lectura de cierre e informe
```bash
python -m scripts.experiment close --dir /tmp/prueba --uid <TU_UID>
```
Salida esperada, según la realidad (no según lo deseado):

| Si el contador… | Estado | Qué significa |
|---|---|---|
| subió exactamente lo declarado | `CAMBIO_OBSERVADO` | Cambio observado; correlación, no prueba |
| subió distinto | `DISCREPANCIA` | Lo declarado no cuadra con lo medido |
| no subió | `DISCREPANCIA` | El bot declaró un envío que no se ve |
| no hay fuente real | `INCONCLUSO` | No se puede afirmar nada |

### Paso 5 — Verificar el informe
Abre `experiments/<id>_<estado>.md` y comprueba:
- El **SHA‑256** del mensaje coincide con el de tu `tarjeta.txt`.
- La sección **«Declarado»** y la sección **«Medido»** están separadas.
- `Despues derivado` está en `True` si el bot calculó el después por suma.
- La sección **«Limitaciones»** dice que la causalidad no está demostrada.

### Cómo no exponer credenciales
- Nunca pegues tu contraseña de Free Fire en ningún fichero ni en el chat.
- Nunca pegues el token de tu sesión de Discord.
- La clave de la fuente de perfil va **solo** en el backend, vía variables de
  entorno; el APK no contiene secretos de servidor.

---

## 8. Archivos modificados / creados

| Archivo | Cambio |
|---|---|
| `backend/app/experiment.py` | **nuevo** — motor de experimentos (estados, comparación, anomalías, informe) |
| `backend/scripts/experiment.py` | **nuevo** — CLI de un solo evento (`start`/`event`/`close`/`report`) |
| `backend/tests/test_m54_experiment.py` | **nuevo** — 26 pruebas |
| `docs/MISSION54_CONTROLLED_EXPERIMENT.md` | **este entregable** |

---

## 9. Limitaciones, riesgos y tareas pendientes

1. **Sin fuente real autorizada**, ningún experimento real concluye. Es el bloqueo
   principal y no se finge.
2. **Sin interfaz de escritura autorizada**, el motor no puede provocar el cambio;
   solo lo observa. No se implementó ningún inyector ni automatización de envíos.
3. Los sitios de proveedores están tras Cloudflare y solo muestran landings; su
   contrato de envío no es público.
4. La verificación de una entrega real exige el consentimiento del titular del UID
   y una fuente de lectura legítima.
5. No se hicieron commits, pushes, merges ni despliegues.

---

## 10. Recomendación técnica (siguiente paso)

1. **Conseguir una fuente de perfil de solo lectura y autorizada** (la mitad que
   falta para que `--mode real` funcione). Con eso, el flujo de §7 ya produce
   evidencia antes/después.
2. **Mantener el envío desactivado.** El valor del proyecto está en medir, no en
   enviar. Cualquier envío real requiere autorización explícita y una prueba
   consentida.
3. **Usar el laboratorio** (`--mode lab`) para ensayar el flujo completo sin
   créditos y sin tocar cuentas reales.
4. **No conectar el motor al camino de dispatch.** El motor compara; no dispara.
