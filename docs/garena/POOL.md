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

## 6. Lo que falta (PENDIENTE)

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
