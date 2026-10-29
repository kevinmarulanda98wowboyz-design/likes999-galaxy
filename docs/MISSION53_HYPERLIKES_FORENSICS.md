# Misión 53 — LIKES999 HYPERLIKES FORENSICS

**Investigación de extremo a extremo del flujo observable de Hyperlikes en Discord Web**

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Estado:** completada (reconocimiento + adaptador autorizado + pruebas)
**Entregable único de la misión.**

---

## 0. Veredicto en una frase

No existe **ninguna vía autorizada** para leer el canal de Hyperlikes en vivo desde
este entorno: el navegador que la herramienta controla está **cerrado de sesión**
(`/login`) y la API de Discord responde **HTTP 401** sin token. Lo que sí se ha
construido y probado es la vía autorizada que **sí** existe: un **adaptador de
eventos** que toma una tarjeta que el usuario copia de su propia pantalla, la
registra con su procedencia y su SHA-256 en el almacén forense de M52, comprueba
su aritmética y la compara con las lecturas propias del observador. El adaptador
**nunca** declara una entrega: una tarjeta de bot es una afirmación, no evidencia
del servidor del juego. El dispatch real sigue **deshabilitado**
(`LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`).

---

## 1. Fase 1 — Inspección del entorno (verificada)

| Comprobación | Resultado | Evidencia |
|---|---|---|
| Navegador que controla la herramienta | Chromium gestionado por browseruse, `--headless=new`, `--remote-debugging-port=56691`, perfil `…/browseruse/profiles/eb3817f4e2974f22b393eeb7c1879537` | `ps aux` |
| ¿Existe sesión de Discord en ese navegador? | **No.** `discord.com/channels/@me` redirige a `/login?redirect_to=…` | `browser_navigate` + `browser_get_state` |
| Cookies de sesión de Discord | Solo `__dcfduid`, `__sdcfduid`, `_cfuvid`, `cf_clearance` (anti‑bot/Cloudflare). **No hay cookie `token`** | `browser_get_storage` |
| Playwright / Selenium en el venv del proyecto | **No instalados** | `import playwright` / `import selenium` → `ModuleNotFoundError` |
| Credencial de Discord autorizada en el entorno | **Ninguna** (`env \| grep -i discord` vacío) | `env` |
| Herramientas de automatización propias del repo | `backend/scripts/mobile_audit.py` (auditoría por CDP, solo local) | `AGENTS.md` |

**Conclusión de la Fase 1:** la herramienta puede conducir un navegador gestionado
propio, pero **no** puede tomar el control de la sesión que el usuario abrió en *su*
navegador, y no hay forma autorizada de que la sesión llegue a este entorno sin
manejar cookies o credenciales — lo que la misión prohíbe. No se solicitó, copió
ni usó ninguna cookie, contraseña, token de sesión ni credencial.

### Sobre «ya abrí la sesión de Discord aquí en el navegador»

Se comprobó en el momento. El navegador que **yo** controlo seguía en
`discord.com/login`, sin usuario autenticado y sin cookie `token`; solo había una
pestaña abierta, la de login. Es decir: la sesión que abriste está en **tu**
navegador, no en el Chromium gestionado por la herramienta. Para que yo viera el
canal haría falta una de estas dos cosas, y ninguna está disponible sin salir del
marco autorizado:

1. que el navegador gestionado tuviera una sesión iniciada (no la tiene), o
2. que me pasaras cookies/token de sesión (prohibido por la misión, y no lo hago).

Por eso el reconocimiento en vivo se declara **bloqueado**, no eludido.

---

## 2. Fase 2 — Observación de Discord (evidencia pública y reproducible)

Lo único observable **sin** sesión son los datos públicos de la invitación. Se
consultó en vivo el 2026-10-29T05:22:52Z:

| # | Hecho | Fuente | HTTP | Confianza |
|---|---|---|---|---|
| P1 | El servidor es «𝗛𝘆𝗽𝗲𝗿そ𝗨𝗹𝘁𝗿𝗮», id `1429128806559649794` | `GET /api/v10/invites/hyperultra?with_counts=true` | 200 | Alta |
| P2 | ~2170 miembros, 47 en línea | mismos campos `approximate_*` | 200 | Alta (aproximado por diseño) |
| P3 | Canal de bienvenida público `📜┃𝗥𝗘𝗚𝗟𝗔𝗦`, id `1502450868757332019` | campo `channel` de la invitación | 200 | Alta |
| P4 | Los mensajes del canal **no** son legibles sin sesión | `GET /api/v10/channels/1532523791681589271/messages` | **401 Unauthorized** | Alta |
| P5 | El widget público del servidor está deshabilitado | `GET /api/v10/guilds/1429128806559649794/widget.json` | **403 Widget Disabled** | Alta |

### Campos visibles de una tarjeta de Hyperlikes

El canal no se puede leer, pero la **forma** de la tarjeta sí está documentada en
este proyecto a partir de evidencia observacional previa
(`docs/evidence/hyperlike-observational.md`, aportada por el usuario):

```
Apodo: <apodo>
Likes antes: <n>
Likes enviados: +<k>
Likes despues: <m>
Cuota diaria: <usadas>/<limite>
```

Y la comprobación aritmética ya documentada en la evidencia previa:

```
23511 + 194 = 23705   → el "despues" es exactamente antes + enviados
```

**Consecuencia forense central:** el «después» de la tarjeta no es una segunda
lectura del contador; es un valor **derivado** por suma. Una tarjeta
aritméticamente coherente **no** demuestra que el contador del juego haya
cambiado. Esto queda codificado como anomalía `A43_AFTER_IS_DERIVED` y se
recalcula, no se cree.

**No se envió ningún comando ni se consumió ningún crédito** durante el
reconocimiento. No se intentó eludir el 401 ni el widget deshabilitado.

---

## 3. Fase 3 — Análisis forense

### 3.1 Separación de evidencia, declaración, inferencia e hipótesis

| Tipo | Ejemplo | Estatus |
|---|---|---|
| **Evidencia directa** | P1–P5 (HTTP 200/401/403 con cuerpos guardados y hasheados) | Comprobado hoy |
| **Dato declarado por Hyperlikes** | «+194 enviados», «cuota 1/3» | Afirmación del bot, no verificada |
| **Inferencia** | «el después se calcula por suma» | Sostenida por la aritmética, no por acceso al contador |
| **Hipótesis** | «0 enviados significa cuota agotada» | Marcada `hypothesis=True` en el código |

### 3.2 Anomalías nuevas (serie A40+, en `app/discord_events.py`)

| Código | Severidad | Regla | Qué detecta |
|---|---|---|---|
| `A40_EVENT_WITHOUT_PROVENANCE` | media | `provenance == UNKNOWN` | Un dato sin procedencia no es clasificable |
| `A41_LIVE_SESSION_NOT_AUTHORIZED` | **crítica** | procedencia `live_session` sin sesión | Declarar una lectura en vivo que no existe |
| `A42_CARD_ARITHMETIC_INCONSISTENT` | alta | `before + added != after` | Tarjeta incoherente |
| `A43_AFTER_IS_DERIVED` | media | `after == before + added` | El «después» es un valor derivado |
| `A44_ZERO_SENT_MAY_MEAN_QUOTA` | baja | `added == 0` | Posible cuota agotada (hipótesis) |
| `A45_UID_NOT_NUMERIC` | media | UID no numérico | Campo de UID inválido |

Además, la comparación reutiliza `A31_CLAIM_VS_MEASUREMENT` de M52: la cifra
declarada frente a la medida.

### 3.3 Diferencias entre contador declarado y contador observado

En la prueba de laboratorio (dos casos):

* **Coincidente:** declarado 1000 → 1200 (enviados 200); medido 1000 → 1200
  (delta 200) → etiquetas `coincide_con_lo_declarado`. Aun así el veredicto es
  `correlacion_temporal`, **no** confirmación.
* **Discrepante:** declarado 1000 → 1200; medido 1000 → 1000 (delta 0) →
  `discrepancia_contador_declarado`, y el informe añade en texto: «El contador
  medido no se movió aunque la tarjeta declara un envío».

### 3.4 Lo que no se hizo

No se extrajeron secretos, no se hizo ingeniería inversa para evadir controles y
no se atacó ningún endpoint privado. No se confundió un mensaje de confirmación
con una confirmación independiente del servidor del juego.

---

## 4. Fase 4 — Integración con M52

Se añadió un **adaptador de eventos** (`app/discord_events.py`) y un comando
`RECORD_EVENT` al observador. Cada evento se registra con **procedencia, hora,
integridad (SHA-256 del texto) y estado de validación**.

### Cómo iniciar, verificar y detener el observador (probado hoy)

```bash
cd backend
O="--dir /tmp/m53demo --uid 100000001 --region BR --mode lab --interval 15"

python -m scripts.profile_observer START      $O          # daemon real
python -m scripts.profile_observer STATUS     $O          # LABORATORIO_LISTO / alive
python -m scripts.profile_observer MARK_START $O
python -m scripts.profile_observer SNAPSHOT   $O          # lectura ANTES
python -m scripts.profile_observer RECORD_EVENT $O \
    --text-file /tmp/card.txt \
    --source-ref "https://discord.com/channels/1429128806559649794/1532523791681589271" \
    --bot-name "HYPER LIKE APP" --provenance user_transcription
python -m scripts.profile_observer LAB_SET_LIKES $O --likes 1200   # solo lab
python -m scripts.profile_observer SNAPSHOT   $O          # lectura DESPUES
python -m scripts.profile_observer MARK_END   $O
python -m scripts.profile_observer REPORT     $O          # informe JSON + Markdown
python -m scripts.profile_observer STOP       $O
```

### Comparación inicial / respuesta del bot / lectura final

El observador registra la lectura inicial (`SNAPSHOT`), el evento del bot
(`RECORD_EVENT`) y la lectura final (`SNAPSHOT`), y el informe produce
`discord_event_comparisons` con **declarado vs medido**. Con una **fuente real
autorizada**, la lectura final sería la del perfil propio. **Sin fuente real**, el
veredicto es `sin_datos` y la etiqueta `fuente_real_no_configurada`.

### Invariantes respetados

* `LIKES999_DRY_RUN=true`, proveedor `simulated`, `provider_base_url=''`
  (verificado hoy).
* El observador **no** importa el camino de dispatch ni de proveedor.
* La tarjeta nunca se marca como `confirmado`; su techo es
  `evidencia_de_proveedor` (y solo si el llamador aporta evidencia real, que una
  tarjeta no es).
* **No hay lector en vivo de Discord**: no existe y no se intenta.

---

## 5. Fase 5 — Cronología de eventos (demostración real, 2026-10-29)

Sesión `s-…`, directorio `/tmp/m53demo`, UID de prueba `100000001` (autorizado,
de laboratorio).

| Hora (UTC) | Evento | Detalle |
|---|---|---|
| 05:38:37 | `session_start` | modo `lab` |
| 05:38:37 | `mark_start` | ventana abierta |
| 05:38:37 | `reading` | contador = **1000** |
| 05:38:37 | `discord_event` | tarjeta registrada, SHA-256 `eef6db86…`, `after` derivado |
| 05:38:38 | `lab_authority_change` | contador sintético → 1200 (actor externo) |
| 05:38:38 | `reading` | contador = **1200** |
| 05:38:38 | `mark_end` | ventana cerrada |
| 05:38:38 | `session_stop` | cierre |

**Resultado:** delta neto **200**; veredicto **`correlacion_temporal`**;
comparación del evento: **`correlacion_temporal`**, declarado 1000→1200 (enviados
200) = medido 1000→1200 (delta 200); anomalías `A16_PARTIAL_PROFILE_COUNTER_OK`
(info, ×3) y `A43_AFTER_IS_DERIVED` (media); `chain_ok=True`, 8 registros,
`honesty.dispatch_performed=false`.

---

## 6. Evidencias y hashes

### Código y pruebas

| Archivo | SHA-256 |
|---|---|
| `backend/app/discord_events.py` | `45f4dd8b8d421680153cad70fc2687a20c07cfd327ccf85d2720949b7aff472b` |
| `backend/app/forensic_store.py` | `595b612b4206738f3800456b8dd8c1c41574939612e74c18c88a36d8b1085ecc` |
| `backend/app/profile_observer.py` | `390869026335758f60ec8b22772a1276fa134e9a9331dabcbaa01cf2d6fb6439` |
| `backend/scripts/profile_observer.py` | `782c4f233ee2d8e4a3565d657b9aab1b017e559bc40ab7eb7aab677f4d01d3f3` |
| `backend/tests/test_m53_discord_events.py` | `8336c2d9ec77b9e3b5821181626f49eecf4532cef0166b5b26a25ff215123392` |

### Artefactos de la observación

| Artefacto | SHA-256 |
|---|---|
| Tarjeta de prueba (`/tmp/card.txt`) | `eef6db862f3f812533c523d3b5cabbfaed1d4383c46dd65e7f2877433c7d088d` |
| Informe JSON de la sesión | `1a7173f0a6fde3b6f10725adb23123d16bd482e38d7ab4ab2663f918d5df9148` |
| Respuesta de invitación (`/tmp/inv.json`) | `60b3be70d624bd61d8ca8188624c4ef10de617fef6f173157b91bbc651d5efe6` |
| Respuesta 401 del canal (`/tmp/ch.json`) | `774085c73d7aeecdd59894443d83d16b7e4e731c89420ca9f7356a5c9c928056` |
| Respuesta 403 del widget (`/tmp/w.json`) | `c8a9a0a60a649b67bf0b5af5e3eb195a1787a929a90c9866b19d7c44e265b78d` |

El SHA-256 de la tarjeta dentro del informe **coincide** con el hash del fichero
de la tarjeta: el digest de integridad sobrevive a la redacción (defecto D53-1,
ver §8).

---

## 7. Hipótesis sobre el flujo, con confianza y pruebas pendientes

| ID | Hipótesis | Confianza | Prueba que falta |
|---|---|---|---|
| H1 | El bot envuelve una API de terceros (`uid + region + amount + key`) | media | Contrato/URL autorizados |
| H2 | El «después» de la tarjeta se calcula por suma, no se relee | **alta** (aritmética) | — |
| H3 | La «cuota diaria» es decisión del bot, no del juego | media | Documentación del operador |
| H4 | El «+N» mostrado no implica que el contador del juego haya subido | media | Lectura propia antes/después con fuente real |
| H5 | «0 enviados» significa cuota agotada del UID | baja (hipótesis) | Respuesta del bot con cuota visible |

Ninguna se declara confirmada. No se escribió código que dependa de H1, H3, H5.

---

## 8. Defecto encontrado y corregido

| ID | Defecto | Evidencia | Corrección |
|---|---|---|---|
| **D53-1** | El saneador redactaba **cualquier** cadena de 32+ caracteres, de modo que el SHA-256 de la evidencia (64 hex) se guardaba como `<redactado>`. Se ocultaba justo el dato que permite reverificar el expediente. | El primer informe mostró `SHA-256 del texto aportado: <redactado>` | `_is_integrity_digest()`: un hex digest bajo una clave de integridad (`sha256`, `hash`, `digest`…) se preserva; la redacción por **nombre sensible** sigue teniendo prioridad (`api_key_hash` → `<redactado>`) |

---

## 9. Cómo repetir la observación sin consumir créditos

1. **No hay que enviar nada.** Toda la reproducción usa el sandbox de laboratorio
   (`--mode lab`), que es un doble local: no contacta con Discord ni con ningún
   proveedor.
2. Pega la tarjeta en un fichero (o pásala con `--text`) y regístrala con
   `RECORD_EVENT`. No se envía ningún comando al bot.
3. `LAB_SET_LIKES` solo cambia un contador local; modela a un actor **externo**
   moviendo el valor. No es un like.
4. Para repetir con datos reales hace falta una **fuente de perfil autorizada**
   (`LIKES999_PROFILE_API_BASE_URL` + clave, solo en backend) y el **consentimiento**
   del titular del UID. Hasta entonces el veredicto honesto es
   `fuente_real_no_configurada`.

---

## 10. Pruebas automatizadas y archivos modificados

### Pruebas

* `backend/tests/test_m53_discord_events.py` — **30 pruebas**, todas verdes:
  parseo ES/PT, separador de miles, número sin etiqueta ignorado, aritmética
  consistente/incoherente/ausente, SHA-256 sobre el texto exacto, extracción de
  ids del enlace, anomalías A40–A45, comparación declarado vs medido, techo de
  veredicto (`nunca confirmado`), persistencia y relectura desde el almacén,
  sección en el informe Markdown, redacción de secretos y preservación del digest.
* Suite completa del backend: **1344 passed**, 0 failed (antes de M53: 1314;
  +30).
* `scripts/bandit_gate.py`: **OK** (0 medio/alto; los LOW son los conocidos).
* `scripts/smoke.sh`: **SMOKE OK**.

### Archivos

| Archivo | Cambio |
|---|---|
| `backend/app/discord_events.py` | **nuevo** — adaptador de eventos autorizado |
| `backend/app/profile_observer.py` | comando `RECORD_EVENT`, `record_event()`, `_events_from_store()`, `_safe_event_from_record()`, sección de eventos en el informe |
| `backend/scripts/profile_observer.py` | enrutado de `RECORD_EVENT`, banderas `--text/--text-file/--provenance/--source-ref/--bot-name/--captured-at` |
| `backend/app/forensic_store.py` | preservación de digests de integridad (D53-1) |
| `backend/tests/test_m53_discord_events.py` | **nuevo** — 30 pruebas |
| `docs/MISSION53_HYPERLIKES_FORENSICS.md` | **este expediente** |

---

## 11. Limitaciones y tareas pendientes

1. **Sin lector en vivo.** El canal de Hyperlikes no es legible sin sesión (401);
   el navegador gestionado está cerrado de sesión. No se eludió.
2. **La sesión del usuario no llega a este entorno** por una vía autorizada.
   Queda como tarea: una cuenta de servicio/bot **propia y autorizada** con acceso
   al canal, si el operador lo aprueba.
3. **La tarjeta es una afirmación.** Nunca se eleva a confirmación. Su techo es
   `evidencia_de_proveedor` y solo con evidencia real del proveedor.
4. **Sin fuente real de perfil**, el veredicto es `fuente_real_no_configurada`.
5. No se hicieron commits, pushes, merges ni despliegues.

---

## 12. Recomendación técnica (siguiente paso)

1. **Si quieres observación en vivo autorizada:** crear un **bot propio** con el
   token del operador (nunca cookies de usuario) e invitarlo al servidor; el
   adaptador ya está preparado para recibir la tarjeta con procedencia
   `live_session` desde ese bot — pero **no** se activará hasta que exista esa
   autorización explícita.
2. **Mientras no exista:** seguir usando `RECORD_EVENT` con transcripciones del
   usuario. Es la vía que no requiere credenciales y ya está probada.
3. **No conectar el adaptador al camino de dispatch.** El valor de M53 es separar
   «lo que el bot dice» de «lo que puedo medir».
4. Para cualquier prueba real: fuente de perfil autorizada + UID consentido +
   ventana marcada; y si el contador no se mueve, el resultado honesto es
   «sin cambio».
