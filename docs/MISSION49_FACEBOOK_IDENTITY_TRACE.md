# Misión 49 — Own account Facebook linkage & identity trace

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-27 · **Estado:** completada · **Entregable único de la misión**

---

## 0. Veredicto en una frase

La evidencia pública **refuta la premisa de trabajo**: el flujo de vinculación de
Facebook **no** aporta ninguna interfaz hacia el backend de Free Fire. La
respuesta del propio perfil del juego (`GetPlayerPersonalShow`) expone
**únicamente** `BasicInfo{UID, PlayerNickname, Likes}` — **sin ningún
identificador social** (verificado decodificando el descriptor protobuf real de
un cliente público). Por tanto un inicio de sesión o una vinculación **no es
prueba de nada** sobre los likes. Lo que sí produjo la misión es una **propiedad
nueva y verificable de identidad**: los identificadores tienen **emisor**, y un
id de Facebook **no puede** hacerse pasar por un UID de Free Fire. Se corrigió esa
confusión (antes posible) y se añadieron **11 pruebas** y un demo reproducible.

---

## 1. Preservación (hecho antes de tocar código)

| Comprobación | Resultado |
|---|---|
| Copia recuperable | `/tmp/likes999_recovery/m49_worktree_20261029T024151Z.tgz` (1,3 MB) |
| Rama | `feature/galaxy-profile-intelligence` |
| HEAD | `07105b031f39864ac35f7e5e2ae19b0bdbfd545d` |
| Informes leídos | M45, M46, M47, M48 |
| Cambios de M49 | `counter_source.py`, `player_profile.py`, `profile_source.py`, `AGENTS.md` + 1 test + 1 script + este informe |
| Commit / push / deploy | **ninguno** (restricción) |

---

## 2. Fase 2 — El flujo oficial de vinculación (evidencia pública)

**No hay entorno de dispositivo ni cuenta propia** en este entorno (sin frida,
jadx, apktool, adb, emulador; sin sesión autorizada). Por tanto **no se observó
ningún flujo en vivo** y así se declara. La investigación se hizo con
**documentación pública y código auditable**, vía API de GitHub (Tavily sin
cuota).

### Qué se verificó

| Pregunta | Hallazgo | Fuente / método | Nivel |
|---|---|---|---|
| ¿Qué app inicia la vinculación? | El cliente del juego; el consentimiento lo da Facebook en el navegador. | documentación pública de vinculación Garena/FF | PARCIAL |
| ¿Qué dominio recibe la navegación? | `ff.garena.com` responde `302 → /en` (activo); `auth.garena.com` responde `404`. Facebook OAuth `facebook.com/v2.8/dialog/oauth` responde `200`. | sondeo HTTP directo | CONFIRMADO (estado) |
| ¿Parámetros no sensibles del flujo? | El flujo OAuth usa `client_id`, `redirect_uri`, `state`, `scope`; **no se reproducen valores** (son de sesión). | conocimiento del protocolo OAuth | HIPÓTESIS para FF |
| ¿Redirección de retorno al juego? | Documentada como retorno a la app; **no observada**. | — | NO OBSERVABLE aquí |
| ¿Identidad que expone la vinculación? | **Ninguna en el perfil del juego.** | descriptor protobuf | CONFIRMADO |
| ¿Qué es de Facebook y qué de FF? | Facebook aporta la identidad *social*; Free Fire aporta el UID del juego. Son espacios distintos. | evidencia de esquema | CONFIRMADO |
| ¿Errores al cancelar/fallar? | Documentados por Garena (cancelación, cuenta ya vinculada); **no reproducidos**. | documentación pública | PARCIAL |

### Evidencia decisiva: el perfil no lleva identidad social

Se descargó el descriptor real del cliente público (`like_count_pb2.py`,
`itz-paglu/Free-Fire-Like-API`) y se extrajo el esquema:

```
message BasicInfo { string UID = 1; string PlayerNickname = 2; int32 Likes = 3; }
message Info      { BasicInfo AccountInfo = 1; }
```

**No hay campo `facebookId`, `openId` ni equivalente.** Y el protobuf de consulta
de perfil (`uid_generator_pb2`) solo lleva `saturn_` (el UID) y `garena` (bandera
de plataforma). **Conclusión: la vinculación de Facebook no es un canal hacia el
backend del juego ni expone un identificador que el perfil público devuelva.**

---

## 3. Fase 3 — Experimento con cuenta propia

**No ejecutado por falta de entorno y de cuenta autorizada.** Se declara como tal;
no se inventan resultados. La secuencia A–E (estado inicial → el usuario autoriza
→ registro de eventos permitidos → vuelta al juego → comparación) queda
**preparada** pero **no realizada**.

- Requisito que falta: dispositivo con el juego + cuenta propia + consentimiento.
- Aun con eso, la lectura independiente seguiría sin existir (M45–M48).

---

## 4. Fase 4 — Discrepancias analizadas

| Pregunta de la misión | Resultado en el código |
|---|---|
| ¿Se confunde el id de Facebook con el UID? | **Sí, era posible** → **corregido** (D49-1) |
| ¿Se usa el nombre visible como identificador estable? | **No**: el nombre nunca se usa como identidad; la identidad es `reported_uid` |
| ¿Una redirección confirma autenticación o vinculación? | No se asume ninguna: no hay código que lea redirecciones |
| ¿De dónde vienen los datos: navegador, cliente o remoto? | El perfil viene de la **fuente remota** declarada; el navegador no alimenta ninguna lectura |
| ¿El estado de vinculación se verifica de forma independiente? | **No es observable** en el perfil público |
| ¿Un resultado antiguo/cacheado se lee como actual? | **Corregido en M47** (frescura por `fetched_at`) |
| ¿Cancelar el consentimiento deja estado inconsistente? | No aplica: no hay estado de vinculación en nuestro sistema |

### Defecto D49-1 (real, corregido)

El parser guardaba `reported_uid` **sin registrar su procedencia**. Si un payload
traía un `facebookId` (o cualquier id social) y ningún `accountId`, ese valor
podía tratarse como identidad del perfil. Como `reported_uid` se compara contra el
UID solicitado, un id social que **casualmente coincidiera** con el UID habría
pasado la comprobación: **un id de otra cuenta/espacio como identidad de un
jugador de Free Fire.**

**Corrección (`player_profile.py`, `profile_source.py`, `counter_source.py`):**
- Nuevo campo `reported_uid_issuer` (`free_fire` | `facebook` | vacío).
- El parser prioriza el `accountId` del juego; solo si falta, usa el id social y
  lo **etiqueta con su emisor**.
- El puente **rechaza** cualquier identidad cuyo emisor no sea `free_fire`.
- **Fail-closed de identidad ausente:** una fuente que declara datos reales debe
  reportar identidad Free Fire verificable; sin ella la lectura **no es
  confirmable** (se cierra la hipótesis abierta en M47/M48).

### Defecto D49-2 (propiedad nueva verificada)

Un inicio de sesión o una vinculación **no produce delta de contador**. Se
verifica con el clasificador: identidad vinculada + contador sin cambio →
`sin_cambio`, `causal=False`. Ninguna ruta del sistema convierte autenticación en
confirmación de likes.

---

## 5. Fase 5 — Relación con el sistema de likes

- **Facebook no aporta ninguna interfaz de escritura de likes.** No existe API
  pública autorizada; la vinculación no cambia eso.
- **¿Aporta evidencia para verificar identidad de perfil?** Solo de forma
  indirecta y no fiable: el perfil público del juego **no devuelve** el id social,
  así que no hay nada que correlacionar desde una lectura independiente.
- Se reafirma la limitación de M45–M48: **sin interfaz autorizada de escritura y
  sin fuente de lectura de contador estructuralmente independiente, no hay
  confirmación real posible.**

---

## 6. Fase 6 — Mejoras implementadas en LIKES999

| Requisito | Implementación |
|---|---|
| Separar `facebook_account_id` de `free_fire_uid` | `reported_uid` + `reported_uid_issuer` |
| Exigir identificador verificable si la fuente lo da | El puente exige identidad Free Fire para datos reales |
| Rechazar identidades ambiguas o discrepantes | Rechazo por emisor ≠ `free_fire`, por UID distinto y por identidad ausente |
| Registrar procedencia y frescura | `source`/`source_detail` + `fetched_at` (M47) |
| Evitar que login/vinculación se lea como operación | Clasificador: sin delta → `sin_cambio`, `causal=False` |
| No guardar datos de autenticación | No se almacena ningún token, cookie ni credencial |

---

## 7. Pruebas y evidencia

| Suite | Resultado |
|---|---|
| `tests/test_m49_facebook_identity.py` | **11 passed** |
| Demo reproducible | `scripts/m49_identity_discrepancy_demo.py` (offline) |
| Suite completa | **1170 passed** (M48 dejó 1159; **+11**) |
| `scripts/bandit_gate.py` | **0 medio/alto** (29 bajos) |
| `scripts/smoke.sh` | **SMOKE OK** |
| Invariantes | `dry_run=True`, `provider=simulated`, `performs_real_side_effects=False` |

Salida real del demo (extracto):

```
identidad Facebook usada como UID          -> RECHAZADA
     motivo: La identidad reportada pertenece a otro emisor (facebook)...
Facebook id numericamente igual al UID     -> RECHAZADA
perfil de OTRO UID de Free Fire            -> RECHAZADA
fuente 'real' sin identidad reportada      -> RECHAZADA
identidad Free Fire coincidente (correcto) -> ELEGIBLE
```

### Hashes SHA-256 (archivos de M49)

```
d61907248f0875b58796bc1654e9a9aba30c968edbb46d660fc7dd1a9646ba29  backend/app/counter_source.py
2f247e41a67052ca024fe9f2ab21b46a72a278dc210d1217ec15f524f6441dff  backend/app/player_profile.py
bef38e7dfccdfe8b15d4832f054aa3ac053d2563c328e3c91548fabc5655c89b  backend/app/profile_source.py
9d9408fd18e84d99b607e7dd578f811f48b6b5a9d5baa89e63496f581068b098  backend/tests/test_m49_facebook_identity.py
dd9abddd66d45fc29e5ee86141dbc76b21b25d312ac84e651ddffe7f7d18c1b9  backend/scripts/m49_identity_discrepancy_demo.py
4a2c13d616e2c38e43b99be79ef624a2ecfc593425bbf4b5ec8ccdcf0b590044  backend/tests/test_m46_counter_bridge.py
682d833d3aa4be7b78902354682f35139a0b0acb6ee25e2e28442ca79d358d4c  backend/tests/test_m47_discrepancy_regressions.py
```

---

## 8. Limitaciones y siguiente experimento

**Limitaciones:** sin dispositivo ni cuenta propia no hay observación en vivo; la
vinculación no expone ninguna interfaz útil (evidencia: esquema del perfil); no
existe fuente de lectura independiente.

**Siguiente experimento (M50), mayor valor:** formalizar la **independencia
estructural** como contrato ejecutable: el host de lectura de contador debe ser
**distinto** del host de envío, probado con el sandbox de conformance en dos
servicios separados y una prueba negativa (mismo host → `no_independiente`).
Cierra la hipótesis dejada en M48 y es verificable sin cuenta real.
