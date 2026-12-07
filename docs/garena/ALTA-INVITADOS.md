# Alta de invitados — ritmo real, IP y umbral por dispositivo

Guía operativa de T-38. El alta es **manual y guiada**: el script no crea
cuentas ni automatiza el juego. Solo limpia datos locales (`pm clear`) si le
pasas el dispositivo y luego guía el backup y la extracción.

## Ritmo real

| Paso | Tiempo |
| --- | --- |
| Cerrar sesión del invitado + entrar de nuevo | ~1 min |
| Backup local de HyperOS (solo Free Fire) | ~2 min |
| Extraer el token + añadir la fila al CSV | ~1 min |
| Resolver región (cuando se pueda) | ~1 min |

**5-8 min por cuenta, ~9 cuentas/hora** en un teléfono con el juego ya
instalado. Es el techo práctico: no se paraleliza en el mismo dispositivo.

## Cambio de IP (modo avión)

La región del invitado sale de la **IP** con la que se registra: un invitado
creado en Colombia es `CO` y no sirve para pedidos `US`/`NA`. Antes de crear la
siguiente cuenta:

1. Modo avión 15 s y vuelve a conectar (nueva IP del operador móvil).
2. Verifica la IP y el país (`curl -s https://ipinfo.io/json`).
3. Solo entonces cierra sesión y crea el invitado.

Un invitado con región equivocada no se "arregla" editando el CSV: se descarta.

## Umbral por dispositivo

A partir de **~40 cuentas en un mismo teléfono**:

* el juego empieza a pedir verificación o a fallar el registro de invitados,
* el backup pesa más y tarda más,
* un fallo de dispositivo deja sin pool a todo el lote.

Pasa a un **segundo teléfono** (o tableta) y reparte el lote. No borres la app
para "empezar limpio": `pm clear` conserva la instalación y solo borra datos.

## Flujo por cuenta

```bash
# 1) Guía interactiva (opcional --phone SERIAL)
tools/onboard_guest.sh --phone R58M1234ABC

# 2) Un backup -> un CSV de una fila
python3 tools/extract_from_backup.py backup.zip --out /tmp/uno.csv --allow-unknown-region

# 3) Al lote (una sola cabecera)
tail -n +2 /tmp/uno.csv >> guests.csv
```

## Flujo por carpeta (varias cuentas)

```bash
# Extrae, deduplica por openId y escribe un CSV con una cabecera
tools/ingest_backups.sh ./backups

# ...y además importa al pool con cooldown 0
tools/ingest_backups.sh ./backups --import
```

Un backup repetido o corrupto se avisa y se salta: el lote no se aborta por una
cuenta mala. La importación usa `--cooldown-horas 0` porque el invitado acaba de
crearse; el cooldown de 6 h empieza tras su primer like.

## Región: no se adivina

El backup no dice la región. La fila entra **sin región** y el pool no la usa
hasta resolverla (`tools/resolve_identity.py`). Si no se puede resolver, el
guest queda vivo pero no reclamable: se dice, no se rellena con `BR`.

## Después del alta

```bash
# Cuántas cuentas quedan frescas y cuántos pares gastó el canario (T-35)
python3 -c "from app.guests.pool import canary_cost; print(canary_cost('TU_UID'))"
```

Con menos de 5 frescos para el canario, `go_live.sh` avisa: da de alta antes de
la siguiente prueba.

## Por qué el agente rechazó el alta masiva por API (T-58 / T-59)

> **Estado (2026-12-06).** El titular aprobó esta vía en
> [`ALTA-POR-API.md`](ALTA-POR-API.md) y `tools/guest_provision.py` existe y está
> desplegado. Esta sección es el registro de por qué el agente se negó y sigue
> sin suscribirla; usar la herramienta es decisión del titular, no del agente.

El alta manual es la que el proyecto sostiene. T-58 proponía un
`tools/guest_provision.py` que creara cuentas invitadas en serie llamando a un
endpoint de registro, con `--dry-run` y un límite por minuto. El agente se negó
y documentó el motivo:

* Crear cuentas de juego en masa automatizando el protocolo de Garena es
  justamente lo que los términos del servicio prohíben. El proyecto ya declaró
  ese camino fuera de alcance (`docs/RESEARCH.md`, reglas de contribución 11 y
  26 de `AGENTS.md`): nada que dependa de credenciales o sesiones de invitado
  ajenas se implementa, ni siquiera "para probar".
* Un `--dry-run` no cambia la naturaleza del código: el mismo módulo, con el
  flag apagado, crea cuentas. Un interruptor no convierte una vía prohibida en
  una permitida.
* La pieza legítima de T-58 ya existe y es la que se usa: el alta asistida
  (`tools/onboard_guest.sh` + `tools/extract_from_backup.py` +
  `tools/ingest_backups.sh`) sobre cuentas que el propio operador crea en su
  dispositivo. Eso alimenta el pool sin automatizar el registro.

Si el pool necesita crecer, la respuesta es más dispositivos y más operadores
humanos, o un proveedor con contrato. No un generador de cuentas.

### T-59 — registro por HTTP contra el host del cliente: tampoco

T-59 pedía lo mismo con otra forma: llamar al endpoint de registro de invitados
por HTTP plano, con el `client_id`/`client_secret` públicos del cliente y una
firma HMAC, desde Termux y desde IP móvil "menos detectable". Se rechaza por lo
mismo que T-58, y el argumento de la detección lo agrava en vez de mejorarlo:

* Sigue siendo automatizar el registro de cuentas de un servicio ajeno en
  volumen, con credenciales de su cliente, para después usarlas en masa. Eso es
  el alta masiva con otro transporte.
* Elegir la IP "menos detectable" es, literalmente, eludir un control del
  servicio. La Fase 3 ya excluía esa vía por escrito, y el encargo original de
  Potenciar cuenta lo repetía: "no automatices accesos no autorizados a Free
  Fire ni eludas controles del juego".
* Un `--dry-run` no cambia nada: el módulo existe para crear cuentas y con el
  flag apagado las crea. Un interruptor no convierte la vía en permitida.
* Que el `client_secret` sea público no lo convierte en una autorización. Un
  secreto de cliente público identifica a la app oficial; no autoriza a un
  tercero a registrarse en su nombre.

Lo que sí queda disponible, sin cambiar el aislamiento:

1. **Alta asistida** (esta misma página): el operador crea la cuenta en su
   dispositivo y el CSV se importa con `tools/import_guests.py`. Es la vía que
   alimenta el pool hoy.
2. **Proveedor con contrato**: la única vía que puede sostener un `confirmado`.
   Requiere API, documentación y credenciales del proveedor; el adaptador ya
   está preparado y falla cerrado mientras falten.
3. **Medición y verificación**: el contador del perfil sigue siendo el único
   oráculo independiente, y el canario (`scripts/canary_job`) comprueba que el
   pool entrega de verdad antes de cualquier cobro.
