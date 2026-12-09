# Garena — forma de cada request (captura del dueño)

Documento de entrada. Aquí se describe **la forma** de cada petición que el
adaptador `ff-guests` necesita. El dueño del pool rellena los valores reales
capturándolos desde su teléfono; mientras un endpoint no esté capturado se marca
**PENDIENTE** y el adaptador **falla cerrado** con un motivo legible: no adivina
hosts, rutas, cabeceras ni cuerpos.

La fuente operativa es `config/garena.yaml`. Este documento explica qué
significa cada campo; el cliente lee **siempre** el YAML, nunca rutas
hardcodeadas en el código.

## Reglas

1. Un endpoint con `estado: pendiente` no se llama. `EndpointPending` detiene el
   despacho y el pedido queda `aceptado` (nunca `confirmado`).
2. Un endpoint `capturado` debe declarar `host` (https), `method`, `path`,
   `headers`, `body` y `response_fields`. Si falta cualquiera, sigue pendiente.
3. Los tokens **nunca** se escriben en este documento ni en el YAML: el YAML
   solo contiene plantillas con marcadores (`{access_token}`, `{refresh_token}`,
   `{uid}`, `{region}`, `{target_uid}`).
4. Nada de credenciales de cuenta de Free Fire (usuario/contraseña). El pool
   usa únicamente tokens de invitado que el dueño aporta a mano.
5. No se documenta ni se implementa ningún mecanismo para resolver captchas ni
   para eludir controles del juego.

## Endpoints

### 1. `refresh` — renovar el token de invitado

| Campo | Valor |
|---|---|
| host | **PENDIENTE** |
| método | **PENDIENTE** |
| ruta | **PENDIENTE** |
| headers | **PENDIENTE** (nombres de cabecera; sin valores secretos) |
| body | **PENDIENTE** (campos y tipos; `refresh_token` como marcador) |
| campos de respuesta | **PENDIENTE** (dónde vienen `access_token`, `expires_in`, código de error) |

Notas: el refresco ocurre **antes de cada uso**. Un fallo de refresco marca al
guest como `quemada` (máximo 2 reintentos) y no se despacha con un token viejo.

### 2. `like` — enviar un like al UID objetivo

| Campo | Valor |
|---|---|
| host | **PENDIENTE** |
| método | **PENDIENTE** |
| ruta | **PENDIENTE** |
| headers | **PENDIENTE** (incluye `Authorization` como plantilla `{access_token}`) |
| body | **PENDIENTE** (`{target_uid}`, `{region}` como marcadores) |
| campos de respuesta | **PENDIENTE** (identificador de transacción, código de aceptación, código de error) |

Notas: un `2xx` es **aceptación**, no entrega. Solo un aumento medido del
contador por una vía distinta confirma. Un `401/403` quema al guest.

### 3. `profile` — lectura del contador (vía independiente)

| Campo | Valor |
|---|---|
| host | **PENDIENTE** |
| método | **PENDIENTE** (se espera lectura, sin efectos) |
| ruta | **PENDIENTE** |
| headers | **PENDIENTE** |
| body | **PENDIENTE** (o vacío si es GET) |
| campos de respuesta | **PENDIENTE** (dónde viene el número de likes y el UID) |

Notas: esta lectura es la que puede confirmar una entrega, y debe ser una vía
**distinta** del despacho. Nunca se confirma con la respuesta del `like` ni con
una caché.

## Cómo se captura (sin publicar secretos)

1. Abrir la app en el teléfono con el guest del pool.
2. Usar un proxy de depuración local (por ejemplo, un proxy HTTPS propio) para
   ver método, ruta, cabeceras y cuerpo.
3. Copiar **solo la forma**: nombres de cabecera, nombres de campo y tipos.
4. Sustituir cualquier token por su marcador antes de escribir el YAML.
5. Cambiar `estado: pendiente` a `estado: capturado` y rellenar los campos.
6. Ejecutar `pytest -q backend/tests/test_garena_capture.py` y el canario de
   T-09 antes de dar el endpoint por bueno.

Un endpoint capturado con datos dudosos se vuelve a marcar como pendiente: es
más barato detener el despacho que inventar una petición.

## De la captura al YAML (T-19)

No se edita `config/garena.yaml` a mano. Se captura y se convierte:

```bash
# con HAR + archivo de etiquetas
python3 tools/capture_to_yaml.py --har captura.har --labels etiquetas.txt

# o con un archivo de comandos curl (la etiqueta va encima de cada uno)
python3 tools/capture_to_yaml.py --curl captura.sh
```

Formato de `etiquetas.txt` (modo HAR):

```text
# etiqueta: refresh
POST https://<host-auth>/<ruta-refresh>
# etiqueta: like
POST https://<host-send>/<ruta-like>
# etiqueta: profile
GET https://<host-perfil>/<ruta-perfil>
```

* Los valores reales de cabeceras y cuerpos **no** quedan en el YAML: se mueven
  a `config/garena.secrets.yaml` (0600, ignorado por git). El YAML versionado
  solo lleva plantillas `{access_token}`, `{refresh_token}`, `{uid}`,
  `{region}` y `{target_uid}`.
* El programa comprueba lo que exige el adaptador: `like` y `profile` con
  host+ruta distintos, `access_token` en la respuesta de `refresh`, `likes` en
  la de `profile` y `transaction_id` (o un código de aceptación) en la de
  `like`. Si falta algo, escribe el YAML igual y sale con código 1 diciendo
  qué falta.
* Nunca imprime un token.

## Puesta en marcha con guardas (T-20)

```bash
export GUEST_TOKEN_KEY=...        # 32 bytes, el mismo con el que importaste
export LIKES999_CANARY_UID=...    # UID propio dedicado al canario
bash tools/go_live.sh --uid <uid-destino> --yes
```

Pasos, en orden, y el script se detiene en el primero que falle: captura
completa, clave presente, ≥3 guests reclamables, canario verde (`--wait 30`),
pedido en seco de 3, pedido real de 3 (**solo con `--yes`**) e informe con
entregados/solicitados y delta del contador. Sin `--yes` no se envía nada.
No reintenta solo. Cada canario consume un guest de su UID: usa uno dedicado.

## El like no es JSON: `cuerpo: cifrado` (T-39 / T-40)

El like de Free Fire no viaja en JSON. El ecosistema publico arma un mensaje
protobuf (`LikeProfile`), le aplica PKCS7 y lo cifra en AES-CBC con
`MAIN_KEY`/`MAIN_IV`. Enviar la plantilla JSON solo consigue un 4xx.

1. **Antes de implementar**, pasa la captura por el analizador:

   ```bash
   python3 tools/capture_analyze.py --har captura.har --labels etiquetas.txt
   # etiquetas.txt:  like = /LikeProfile   (una por linea)
   ```

   Sale `1` si `like` o `refresh` son `opaco` o `json_dinamico`: la captura sola
   no basta y hay que usar el cifrado.

2. **Declara el endpoint cifrado** en `config/garena.yaml`:

   ```yaml
   like:
     estado: capturado
     host: https://...
     method: POST
     path: /LikeProfile
     cuerpo: cifrado          # en vez de la plantilla JSON
     response_fields: [transaction_id]
   ```

3. **Claves en el entorno** (hex, nunca en el repo):

   ```bash
   export GARENA_MAIN_KEY=...   # 16, 24 o 32 bytes en hex
   export GARENA_MAIN_IV=...    # 16 bytes en hex
   ```

   Sin claves, `cipher.like_payload` falla cerrado con `cipher_sin_clave` y **no
   se abre ningún socket**.

4. **El esquema es provisional.** `app/guests/proto/like_profile.proto` es una
   hipótesis de trabajo hasta que una captura propia confirme los campos. El
   test de vector (`tests/test_t40_cipher.py`) fija el contrato del **cifrado**,
   no el del servicio: si el mensaje real difiere, cambia el `.proto`, regenera
   la clase y actualiza el vector.

5. **4xx de negocio ≠ credenciales.** Un 4xx que no sea 401/403 devuelve
   `guest:rechazo` y el invitado vuelve al pool. Solo 401/403 lo quema.

## Sin root y sin PC: el alcance real de la captura

No hay PC en el flujo y **no se planifica captura con root**. Ese camino queda
fuera del mapa hasta que el pool entregue por la vía asistida:

* La captura posible sin root es la del propio teléfono (proxy Wi-Fi o
  `tcpdump` de Termux, limitado al espacio de red de Termux; ver M60/M61).
* Si el handshake TLS no se abre o solo falla para los hosts de Garena, el
  diagnóstico lo dice antes de perder tiempo: `tools/tls_diagnose.py --har
  captura.har`. Un `pinning_probable` significa que por esta vía no hay captura
  y no se insiste.
* Mientras no haya captura, la alimentación del pool es el **alta asistida**
  (`docs/garena/ALTA-INVITADOS.md`), no la automatización del registro.
