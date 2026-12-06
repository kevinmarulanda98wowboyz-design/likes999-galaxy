# Pool de guests — guía del operador

El pool es una colección de cuentas de invitado que el dueño aporta **a mano**
desde su teléfono. No se crean cuentas automáticamente, no se resuelven captchas
y no se elude ningún control del juego. Lo que sí hace GRIID es **usar** esas
cuentas para entregar likes reales y **medir** si el contador subió.

## 1. Importar guests

```bash
export GUEST_TOKEN_KEY=<base64 o hex de 32 bytes>
export GUEST_TOKEN_KEY_VERSION=1          # opcional
export LIKES999_GUESTS_DB=/ruta/guests.db # opcional (por defecto $STATE_HOME/guests.db)

python tools/import_guests.py --csv guests.csv --dry-run
python tools/import_guests.py --csv guests.csv --lote lote-01
```

CSV, cabecera exacta:

```csv
uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota
100000001,BR,<token>,<refresh>,<huella>,Pixel 7,2026-01-02T03:04:05+00:00,lote-01,
```

Reglas:

* `uid` único en el archivo y en la base. Un duplicado **aborta el archivo
  entero**: no se inserta nada.
* `region` debe estar en `LIKES999_GUEST_REGIONS` (por defecto `BR,SG,IND,US,NA`).
* `huella` repetida en el mismo lote: aviso, se importa igual.
* Sin `GUEST_TOKEN_KEY` no se importa nada. Los tokens se guardan cifrados con
  AES-256-GCM; el token plano nunca queda en el `.db`.
* `--force` solo reimporta un uid que ya está `quemada` (token nuevo para un
  guest muerto). Cualquier otro choque aborta.
* `--dry-run` valida y cuenta sin escribir.

## 2. Estados

| Estado | Significado | ¿Se usa? |
|---|---|---|
| `libre` | disponible cuando venza su cooldown | sí |
| `ocupada` | reclamada por un pedido en curso | no (hasta que se libere) |
| `durmiendo` | inactiva > 72 h; el job intenta refrescarla | no |
| `quemada` | credenciales muertas o fallo de refresco | no (se purga > 7 días) |

## 3. Reglas de uso (T-05)

* Reclamo con `BEGIN IMMEDIATE`: dos pedidos no reciben el mismo guest.
* Un guest likea a un target **una sola vez en su vida** (`like_sent` con PK
  `(guest_uid, target_uid)`).
* Éxito: se registra `like_sent`, el guest vuelve a `libre` con cooldown de 6 h
  y `techo_real` se reduce en ese like del día.
* Sin candidatos el pedido queda **aceptado, no confirmado**.
* Refresh antes de cada uso. Refresh fallido → `quemada` (máximo 2 reintentos).
* Si el endpoint `refresh` está **PENDIENTE**, el guest se libera sin quemarlo:
  una carencia de configuración no destruye el pool.

## 4. Jobs

```bash
cd backend
python -m scripts.guests_jobs --idle    # cada 12 h
python -m scripts.guests_jobs --purge   # cada 24 h
python -m scripts.guests_jobs --all
```

* `--idle`: `libre` con `last_used_at` > 72 h → `durmiendo`, refresca; si falla,
  `quemada`. Se salta si `refresh` no está capturado.
* `--purge`: borra `quemada` con `last_used_at` > 7 días.

## 5. Capacidad publicada

`pool_health().techo_real` = guests vivos (un like por guest vivo y día). Los
planes de `/planes` reparten ese techo 30/30/40 (T-02b). Sin pool, los planes
prometen 0 likes/día: no se inventa capacidad.

## 5b. Cuánto rinde cada cuenta (T-32)

Un guest entrega **1 like por destino y día**, con un cooldown de **6 h** entre
usos y un techo de **4 likes al día** (`LIKES_PER_GUEST_DAY`). La cuenta es
barata pero no infinita: el techo diario de un pedido de 80 likes son 80
cuentas frescas, no una.

`pool.agotamiento(uid, n=likes_del_pedido)` responde, por región, cuántas
cuentas quedan **vivas**, cuántas están **frescas** (no han likeado a ese UID) y
cuántos **pedidos de N** caben hoy (`reclamables // N`). Se muestra en la caja
«Potenciar cuenta» del perfil y en `GET /api/v2/likes/boost`
(`pool_agotamiento`). Cuando el número es 0 la frase lo dice; no se pinta una
capacidad estimada como si fuera disponible.

## 6. Un guest no repite destino

`like_sent` tiene clave primaria `(guest_uid, target_uid)` y no se borra al
liberar la cuenta: es la garantía contra el doble like, no un registro de
actividad. Consecuencias prácticas:

* Un pedido nuevo al mismo UID **necesita cuentas que aún no le hayan likeado**.
* Un guest que ya likeó a ese UID no cuenta como fresco ni como reclamable para
  él (aunque esté `libre` y sin cooldown).
* El canario también consume: cada ejecución gasta una cuenta para su UID
  (`LIKES999_CANARY_UID`). `pool.canary_pair_ok(uid)` dice si queda alguna
  fresca; `tools/go_live.sh` avisa —sin abortar— cuando no queda ninguna, para
  que un rojo no se confunda con una entrega rota.

## 6b. UID del canario (tu cuenta)

El canario likea **a tu propio UID** para comprobar que el contador sube. Ese
UID no va en el repositorio: es un dato de tu cuenta.

```bash
export LIKES999_CANARY_UID=123456789
# o, mejor, un fichero ignorado por git:
printf 'LIKES999_CANARY_UID=%s\n' 123456789 > config/canary.env
chmod 600 config/canary.env
bash tools/go_live.sh --uid <destino> --canary-uid-file config/canary.env
```

* El fichero se lee con `sed` (nunca con `source`) y solo se acepta un valor
  numérico de 6 a 12 dígitos.
* **Coste real:** cada ejecución gasta un par `guest→canario`. Con N cuentas,
  el canario deja de poder probar tras N ejecuciones para ese UID (ver §6). Si
  puedes, usa una cuenta secundaria como canario y reserva la principal para
  las entregas reales.
* El canario mide **un** like: si tu contador cambia por otra causa durante la
  medición, el resultado puede salir rojo o verde por ruido. No lo ejecutes en
  paralelo con un pedido real al mismo UID.

## 7. Crear un invitado nuevo en el dispositivo

El dueño crea la cuenta **a mano**, en su teléfono, con la app oficial:

1. Cierra la sesión del invitado actual (o borra los datos de la app) para que
   la próxima entrada cree una cuenta de invitado nueva.
2. Entra al juego como invitado y juega unos minutos para que el perfil exista.
3. Captura el token con `tools/extract_from_backup.py` (backup de HyperOS) o
   con la captura manual de `docs/garena/CAPTURA.md`.
4. Importa la fila con `tools/import_guests.py` y resuelve región/UID con
   `tools/resolve_identity.py --uid <openId>`.

Nada de esto se automatiza: no se resuelven captchas, no se crean cuentas en
masa y no se elude ningún control del juego.

## 8. Descartar una cuenta quemada

Una cuenta `quemada` tiene credenciales muertas o falló el refresco. No se
reutiliza.

* Se purga sola: `python -m scripts.guests_jobs --purge` borra las quemadas con
  más de **7 días** (`store.purge_burned`).
* Para retirarla antes, borra la fila `guest` de ese `uid` y sus filas de
  `like_sent` (o reimporta el mismo `uid` con `--force`, que solo se acepta si
  está quemada).
* Un guest **no** se quema por una carencia de configuración: si `refresh`
  está pendiente, el worker lo libera sin destruirlo.

## 9. Cortacircuitos

`dispatch_state` guarda fallos consecutivos y una pausa. **5 fallos seguidos**
abren el cortacircuitos y pausan el despacho **15 minutos**; un éxito lo
reinicia a cero. Mientras está abierto, `pool_ready()` devuelve
`cortacircuitos` y el pedido se acepta sin cobrar.

Cómo se sale:

1. **Esperar** la pausa de 15 minutos; se cierra sola.
2. Corregir la causa antes de reintentar (endpoint capturado, token bueno,
   host correcto). Reintentar sin arreglar solo vuelve a abrirlo.
3. Comprobar con el canario (`scripts.canary_job --wait 30`). Sin canario verde
   el cobro sigue apagado aunque el cortacircuitos esté cerrado.
4. Solo si la causa fue un fallo de red puntual y ya está resuelta, se puede
   limpiar el contador a mano en `dispatch_state` (fila `id=1`). No lo hagas
   para «pasar» un rojo: eso no es una prueba de entrega.

## 10. Lo que falta (PENDIENTE)

`docs/garena/CAPTURA.md` y `config/garena.yaml` describen la forma de
`refresh`, `like` y `profile`. Mientras sigan en `pendiente`, el adaptador no
despacha: devuelve `pendiente` y el pedido queda aceptado, nunca confirmado.

## 7. Canario y puerta del cobro (T-09)

```bash
cd backend
LIKES999_CANARY_UID=<uid propio> LIKES999_CANARY_REGION=BR \
  python -m scripts.canary_job --wait 30
```

* Hace **un** like a tu UID y relee el contador por el endpoint `profile`
  (vía distinta al despacho; si comparte host y ruta, se rechaza).
* Verde: el contador subió (`delta >= 1`). Se registra
  `provider_registration(ff-guests, authorization='tolerated', contract_ref='')`
  con `evidence_ref` al canario y `canary_green_at` real.
* Rojo: sin delta, sin lectura o sin despacho. El cobro se apaga aunque exista
  un contrato vigente, y el adaptador no despacha pedidos nuevos.
* `tolerated` **nunca** enciende el cobro: para cobrar dinero hace falta un
  contrato (`contracted`) **y** canario verde de menos de 24 h.

Cada ejecución consume un guest para ese target (`like_sent` es permanente).

## 11. Capacidad real: medir antes de comprar más teléfonos (T-33 a T-38)

Todo lo de esta sección viene **apagado o igual que antes** salvo que se
cambie la variable. Los valores por defecto reproducen el comportamiento
histórico.

| Variable | Default | Qué hace |
| --- | --- | --- |
| `LIKES999_LIKE_PAIR_TTL_HOURS` | `0` | `0` = el par guest→target no caduca (histórico). `>0` = un par `enviado` más viejo que N h se puede reutilizar. Una **reserva** nunca caduca. |
| `LIKES999_CANARY_MIN_INTERVAL_MINUTES` | `360` | Cadencia del job del canario. Si el último verde es más reciente, sale `omitido:intervalo` con código 0 y **no quema** un guest. |
| `GUESTS_PAUSE_BETWEEN_SENDS` | `0.8` | Pausa entre likes del mismo pedido (antes constante). |
| `GUESTS_ORDER_BUDGET_SECONDS` | `45` | Presupuesto de tiempo por pedido. Al agotarse: `parcial` + `presupuesto_agotado`, sin reserva colgada. `0` lo desactiva. |

### El probe decisivo: ¿se puede re-likear? (T-33)

`like_sent` gasta un par para siempre. Si el servicio resetea el botón, la
capacidad pasa de "guests totales" a "guests × 1/día". Eso **no se supone**:

```bash
python3 tools/re_like_probe.py --arm a --uid <target> --db ~/.likes999/guests.db \
    --state probe.json --config config/garena.yaml
# 24 h después, con el mismo pool y el mismo fichero:
python3 tools/re_like_probe.py --arm b --state probe.json --db ~/.likes999/guests.db
```

* Brazo A: un guest likea al target y otro a un control.
* Brazo B: los mismos guests repiten; el primero al **mismo** target (re-like)
  y el segundo a uno **nuevo** (prueba de que la cuenta sigue viva).
* `re_like=si` solo con 2xx + contador +1 + 2xx del control. Motivos de un
  `no`: `credenciales` (401/403), `limite` (4xx), `incierto` (5xx/timeout),
  `sin_cambio`, `sin_contador`.
* No escribe en `like_sent` y no imprime tokens: el guest sale enmascarado.

Con `re_like=si`, activa el TTL (24 h) y el pool pasa a sostenerse; con
`re_like=no`, el techo sigue siendo "una vez por guest" y hay que dimensionar
con `pool.autonomia()`.

### Autonomía y avisos

* `pool.autonomia(volumen_diario)` → días que aguanta el pool por región, en
  «Potenciar cuenta» y en `GET /api/v2/likes/boost` (`autonomia`).
* `pool.canary_cost(uid)` → pares gastados contra el canario y guests frescos
  que le quedan. `go_live.sh` avisa con menos de 5.
* `tools/onboard_guest.sh` (una cuenta) y `tools/ingest_backups.sh <carpeta>`
  (lote, dedup por openId). Ver `docs/garena/ALTA-INVITADOS.md`.

### Voluntarios y revocación (T-43)

* `origen` (`propio`, `voluntario`, `api`) viaja en el CSV (opcional) o con
  `--origen`; el default `propio` mantiene el comportamiento anterior.
* `login_ref` es opcional, se guarda **cifrado** y solo se informa su presencia
  (`login_ref: si/no`). Nunca se imprime su valor.
* Un voluntario que cierra sesión se marca `revocada`: no es reclamable, no
  cuenta como viva, `purge_burned` no la borra y `pool_health` la informa en
  `revocadas` (con `voluntarios` como total por procedencia).
* El mensaje y el consentimiento están en `docs/garena/VOLUNTARIOS.md`.
