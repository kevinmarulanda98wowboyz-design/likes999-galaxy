# MISIÓN 56 — LIKES999 GUEST PROTOCOL RESEARCH

**Proyecto:** LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M52–M55 · **Entregable único de la misión**

Auditoría **estática** de los repositorios públicos citados en M55 y validación
**local** de sus componentes. No se ejecutó nada contra Free Fire, Garena ni
Discord. No se usaron credenciales de terceros. `dry_run=True`,
`provider=simulated`, dispatch desactivado.

---

## 1. URLs exactas y procedencia de cada repositorio

Los dos repositorios citados en M55 son **forks del mismo upstream**:

| Rol | Repositorio | URL | HEAD auditado | Licencia | Creado | Últ. push |
|---|---|---|---|---|---|---|
| **Upstream** | `greatthug/free-api-like` | https://github.com/greatthug/free-api-like | `9a07780` | **ninguna** | — | — |
| Fork A | `Boubarad/free-api-like-freefire` | https://github.com/Boubarad/free-api-like-freefire | `19fa60b` | **ninguna** | 2025-06-15 | 2025-11-02 |
| Fork B | `mrjackff/FreeFire-Like-API` | https://github.com/mrjackff/FreeFire-Like-API | `28e5065` | **ninguna** | 2025-05-29 | 2025-10-14 |

* `parent`/`source` de ambos forks, según la API de GitHub: **`greatthug/free-api-like`**.
* El README de ambos forks manda clonar `paulafredo/free-api-like-freefire`
  (un tercer fork), lo que confirma que el linaje es una red de forks del mismo
  código. El `credits` del upstream apunta a `https://t.me/nopethug`.
* Procedencia de los datos: API de GitHub (metadatos) + `git clone --depth 50`
  (solo lectura) de los tres repos, el 2026-10-29.

**Conclusión de procedencia:** ninguno de los dos es código original; los dos son
forks de `greatthug/free-api-like`. Las diferencias entre ellos son **cosméticas**
(créditos, `AUTH_URL`), no funcionales.

---

## 2. Componentes relevantes y sus rutas

| Componente | Ruta | Función |
|---|---|---|
| Punto de entrada Flask | `app/__init__.py` | Crea la app, define `SERVERS` (3 hosts) y arranca rutas |
| Servidor WSGI | `wsgi.py`, `vercel.json` | Arranque local / despliegue Vercel |
| Rutas de envío | `app/like_routes.py` | `GET /like?uid=`, `/health-check`, `/` |
| Gestión de tokens | `app/token_manager.py` | `TokenCache`, `get_headers` |
| Crypto | `app/utils/crypto_utils.py` | `encrypt_aes` (AES-CBC) |
| Protobuf helpers | `app/utils/protobuf_utils.py` | `create_protobuf`, `encode_uid`, `decode_info` |
| Esquemas protobuf | `app/protobuf/*_pb2.py` | `like`, `uid_generator`, `like_count` |
| Credenciales de invitado | `config/{br,europe,ind,pak}_config.json` | UID+contraseña por región |
| Config de servidores | `app/__init__.py`, `config.py` | Mapa región → host |

---

## 3. Flujo técnico demostrable leyendo el código

```
GET /like?uid=<UID>
  └─ detect_player_region(uid):
       para cada región en SERVERS:
         POST {server}/GetPlayerPersonalShow
           body  = bytes.fromhex(encrypt_aes(uid_generator(saturn_=uid, garena=1)))
           auth  = Bearer <token de jwt-maker/… obtenido con uid+password de invitado>
         → decodifica like_count.Info → si hay PlayerNickname, esa es la región
  └─ before_likes = Info.AccountInfo.Likes
  └─ send_likes(uid, region):
       body  = bytes.fromhex(encrypt_aes(like(uid=<UID>, region="<REG>")))
       POST {server}/LikeProfile   (una vez por token en caché, en paralelo)
  └─ re-lectura: POST {server}/GetPlayerPersonalShow  → after_likes
  └─ respuesta JSON: likes_added = after_likes - before_likes
```

### 3.1 Esquemas protobuf (decodificados localmente del `FileDescriptorProto`)

| Mensaje | Campo | Nº | Tipo |
|---|---|---|---|
| `uid_generator` | `saturn_` | 1 | int64 (varint) |
| `uid_generator` | `garena` | 2 | int64 (varint) |
| `like` | `uid` | 1 | int64 (varint) |
| `like` | `region` | 2 | string |
| `BasicInfo` | `UID` | 1 | int64 |
| `BasicInfo` | `PlayerNickname` | 3 | string |
| `BasicInfo` | `Likes` | 21 | int64 |
| `Info` | `AccountInfo` | 1 | message `BasicInfo` |

### 3.2 Autenticación documentada (según el código)

* No hay login contra Garena. Se usa un **servicio de terceros**
  (`AUTH_URL`, por defecto `https://jwt-maker.vercel.app/token` en mrjackff,
  `https://jwtxthug.up.railway.app/token` en el upstream) al que se le envían
  **uid + password de una cuenta de invitado** y devuelve un `token` (JWT).
* Ese token se usa como `Authorization: Bearer …` contra el host del juego.
* Cabeceras que suplantan un cliente Android: `User-Agent: Dalvik/2.1.0 …`,
  `X-Unity-Version: 2018.4.11f1`, `X-GA: v1 1`, `ReleaseVersion: OB49`.

### 3.3 Requisitos regionales (según el código y el README)

| Clave | Host por defecto | Cobertura declarada en el README |
|---|---|---|
| `BR` | `https://client.us.freefiremobile.com` | BR, **US, SAC, NA** |
| `IND` | `https://client.ind.freefiremobile.com` | India |
| `EUROPE` | `https://clientbp.ggblueshark.com` | resto de servidores |

`config.py` (mrjackff) añade `PAK` → `pak_config.json`. **El código no incluye
`SAC`, `US` ni `NA` como claves separadas**; los agrupa bajo `BR` (host `us`).
La cobertura LATAM se **declara en el README**, no se demuestra con código ni
pruebas. `mrjackff` es el único con un `pak_config.json` extra.

### 3.4 Dependencias

`Flask[async]`, `requests`, `aiohttp`, `googleapis-common-protos`, `pycryptodome`,
`protobuf`, `Werkzeug`, `cachetools`, `waitress`, `python-dotenv`, `gunicorn`.

### 3.5 Limitaciones conocidas (leídas en el código)

* La verificación posterior reutiliza **el mismo token de invitado**, así que no es
  una lectura independiente del jugador objetivo.
* Si no hay tokens, `after_likes = before_likes` → `likes_added = 0`.
* `status: 1` si `after > before`, `2` si no; **no** distingue «rechazado» de
  «sin cambio».
* Sin límite de tasa, sin idempotencia, sin control de duplicados.
* Credenciales de invitado **en claro** en `config/*.json`.

---

## 4. Operación intentada vs. operación aceptada por el servidor

**Distinción central de esta misión.**

| Nivel | Qué demuestra | ¿Se ha demostrado aquí? |
|---|---|---|
| **A. El código construye una solicitud** | Que serializa y cifra bytes | **Sí** (validado localmente, §6) |
| **B. El código intenta enviarla** | Que hay una `POST` a `…/LikeProfile` | **Sí** (leído en el código) |
| **C. El servidor acepta la operación** | Que el contador subió por eso | **No. No demostrado.** |
| **D. El contador del jugador sube** | Evidencia independiente | **No** |

* **B es una intención de código, no un hecho verificado.** No se ha enviado ningún
  paquete. No se puede afirmar que `…/LikeProfile` exista, acepte estos bytes o
  funcione en 2026.
* El propio `like_routes.py` calcula `likes_added` releyendo con el **mismo token**;
  un valor coherente sería autoconsistente, no confirmación independiente.
* **No se ha encontrado evidencia pública de ejecución real verificada** (ni logs,
  ni respuestas de ejemplo, ni capturas de red). Los README describen el uso, no
  aportan evidencia de aceptación.
* Por tanto, la capacidad de escritura de estos proyectos se marca **DESCONOCIDA**,
  no «funciona».

---

## 5. Original vs. fork vs. incompleto

* **No es original:** los dos son forks de `greatthug/free-api-like` (confirmado por
  `parent`/`source` en GitHub).
* **No está incompleto:** el flujo de envío está implementado de extremo a extremo
  en el código (detección de región, cifrado, envío, relectura, respuesta).
* **Diferencias entre forks:** cosméticas. `Boubarad` solo cambia README y dos
  ficheros de config; `mrjackff` añade `pak_config.json`, reescribe `AUTH_URL` y
  reformatea `like_routes.py`/`token_manager.py` sin cambiar la lógica.
* **Historial:** 4 commits en el upstream, 7 en Boubarad, 11 en mrjackff. Ningún
  fork revierte ni arregla el mecanismo: todos comparten el mismo enfoque de
  cuentas de invitado.

---

## 6. Pruebas locales ejecutadas y resultados reales

Entorno: venv aislado en `/tmp` con `protobuf 4.25.9` + `pycryptodome`. **Sin red,
sin credenciales.** Nunca se ejecutó el servidor de los repos.

### 6.1 Validación de componentes con la librería protobuf real

| Prueba | Resultado |
|---|---|
| Serializar `uid_generator(saturn_=1234567890, garena=1)` | `08d285d8cc041001` (8 bytes) |
| Round-trip del mismo | `saturn_=1234567890, garena=1` ✔ |
| Serializar `like(uid=1234567890, region="BR")` | `08d285d8cc0412024252` |
| Round-trip del mismo | `uid=1234567890, region="BR"` ✔ |
| Cifrado AES-CBC determinista (clave/IV fijos) | `True` (32 hex) |
| `Info`/`BasicInfo` round-trip | UID/nick/Likes correctos ✔ |
| Bytes basura en `ParseFromString` | `DecodeError` capturado ✔ |

### 6.2 Parser propio (solo stdlib) contra los bytes reales

Se creó `backend/app/guest_protocol.py` — un lector/escritor del wire format
**sin dependencia de `protobuf`** — y se cruzó con la librería real:

| Prueba | Resultado |
|---|---|
| Mi encoder reproduce los bytes de `uid_generator` | **idénticos** ✔ |
| Mi encoder reproduce los bytes de `like` | **idénticos** ✔ |
| Mi decoder lee los bytes reales | correcto ✔ |
| Semántica proto3 (cero → sin bytes) | correcto ✔ |
| Varint truncado / wire type inválido / campo desconocido | `ProtocolError` ✔ |
| Campos desconocidos en el wire | preservados, no descartados ✔ |
| Sin imports de red (`socket`, `requests`, …) | verificado por AST ✔ |
| Sin endpoints ni credenciales en el módulo | verificado ✔ |

### 6.3 Suite de pruebas

* `tests/test_m56_guest_protocol.py`: **23 pruebas**, todas verdes.
* Suite completa del backend: ver §8.

---

## 7. Compatibilidad demostrada y no demostrada

| Afirmación | Estado |
|---|---|
| El wire format protobuf de los esquemas es correcto | **DEMOSTRADO** (local) |
| El cifrado AES-CBC con clave/IV fijos es reproducible | **DEMOSTRADO** (local) |
| El parser propio coincide con la librería protobuf | **DEMOSTRADO** (local) |
| El código intenta un envío a `…/LikeProfile` | **LEÍDO EN CÓDIGO** (no ejecutado) |
| El servidor acepta la operación | **DESCONOCIDO** |
| El contador del jugador sube | **DESCONOCIDO** |
| Cobertura BR | **no demostrada** (solo declarada en README) |
| Cobertura US / SAC / NA | **no demostrada**; el código las agrupa bajo `BR` |
| Cobertura EUROPE / IND / PAK | config presente; **no demostrada** |

---

## 8. Riesgos y requisitos pendientes

**Riesgos (por qué LIKES999 no integra esto):**
1. Usa **cuentas de invitado con contraseñas incrustadas** y automatiza el
   protocolo interno del juego: es elusión de autenticación (ToS Garena (j)/(s)).
2. Envía credenciales a un **tercero** (`AUTH_URL`) para obtener tokens.
3. Sin límite de tasa, idempotencia ni control de duplicados.
4. Sin licencia: uso y redistribución sin permiso.
5. La relectura no es independiente (mismo token).

**Requisitos pendientes para cualquier operación de escritura legítima:**
* Autorización **por escrito** de Garena (o de un revendedor que la posea y la ceda).
* Interfaz de escritura **documentada** con contrato de solicitud/respuesta.
* Método de autenticación legítimo (no cuentas de invitado incrustadas).
* Confirmación **independiente** del resultado (fuente de lectura autorizada).

**Fuente autorizada que permitiría leer el contador real:** un endpoint de perfil
que devuelva `basicInfo.liked` para el UID consultado, con credencial
(`x-api-key`) y autorización documentada — ver `docs/M55_READ_BLOCKER.md`. Hoy:
no disponible → `FUENTE_NO_CONFIGURADA`.

---

## 9. Siguiente experimento reproducible (sin credenciales de terceros)

**Objetivo:** demostrar, en local y sin red, que la instrumentación de LIKES999
distingue «el código construye una solicitud» de «el servidor la acepta».

1. Usar el parser propio (`guest_protocol.py`) para **codificar y decodificar** el
   `uid_generator` y el `like` de un UID **propio** — hecho ya en §6.
2. Alimentar el motor de experimentos (M54/M55) con:
   * el mensaje del proveedor (declarado),
   * una lectura inicial y otra final de una **fuente autorizada** (cuando exista).
3. Repetir el procedimiento de `docs/M55_CONTROLLED_TEST_AND_EMITTER.md` §A.
4. Comparar: el código puede *construir* la solicitud (A), pero el veredicto del
   motor **no** sube de `CAMBIO_OBSERVADO` sin una lectura independiente real.

**Criterio de éxito:** que el sistema marque como `DESCONOCIDO`/`FUENTE_NO_CONFIGURADA`
todo lo que no se pueda demostrar, y como `CAMBIO_OBSERVADO` solo lo medido.
**No** se requiere —ni se realiza— tráfico contra servidores de Free Fire.

---

## 10. Archivos creados y modificados

| Archivo | Cambio |
|---|---|
| `backend/app/guest_protocol.py` | **nuevo** — parser/encoder wire-format (solo stdlib) |
| `backend/tests/test_m56_guest_protocol.py` | **nuevo** — 23 pruebas |
| `docs/MISSION56_GUEST_PROTOCOL_RESEARCH.md` | **este entregable** |
| `AGENTS.md`, `docs/SHA256SUMS.txt` | actualizados |

Se **reutilizó** M52–M55; no se creó ningún simulador redundante.

---

## 11. Conclusión

Los dos repositorios citados en M55 son **forks del mismo proyecto**, con un flujo
de envío implementado que usa **cuentas de invitado con credenciales incrustadas**
y el **protocolo interno** de Free Fire. Se ha validado **localmente** que sus
componentes (protobuf, AES) son correctos y se ha construido un parser independiente
que los reproduce byte a byte. Lo que **no** se ha demostrado —y no puede afirmarse—
es que el servidor acepte la operación: esa capacidad queda marcada **DESCONOCIDA**.

El bloqueo sigue siendo el mismo que en M55 y es de **autorización**: sin interfaz
de escritura autorizada y sin fuente de lectura autorizada, LIKES999 no envía ni
confirma nada. El envío permanece desactivado.
