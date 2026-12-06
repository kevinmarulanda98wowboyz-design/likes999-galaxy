# Proveedores externos de likes (T-44)

Una **API externa** es una primera capa opcional: puede aceptar un pedido y
devolver un identificador, pero eso **no** es prueba de entrega. El contador
independiente sigue siendo la única fuente que confirma
(`docs/garena/MEDICION.md`). Ninguna API externa está autorizada por Garena:
como mucho, **tolerada**. Este documento no cambia el invariante central.

## Qué se exige antes de conectar una

1. **URL https** propia del proveedor. Una URL `http`, un host con credenciales
   embebidas (`user:pass@host`) o un loopback dejan el gate cerrado.
2. **Autenticación** por cabecera (Bearer). La clave vive en el entorno, nunca
   en el repositorio ni en un log.
3. **Límite documentado**: peticiones por día y por UID. Sin límite declarado no
   se conecta (no se puede reservar cuota a ciegas).
4. **Respuesta con identificador** (`transaction_id`, `id` u `order_id`). Un 2xx
   sin id se registra como aceptado **sin evidencia**.
5. **Un contacto** que responda si el servicio cambia de formato.

## Cómo se conecta (variables)

| Variable | Ejemplo | Nota |
| --- | --- | --- |
| `GRIID_EXTERNAL_LIKES_URL` | `https://api.proveedor.example` | solo `https` |
| `GRIID_EXTERNAL_LIKES_KEY` | (secreto) | nunca en el repo |
| `GRIID_EXTERNAL_LIKES_DAILY_QUOTA` | `200` | `0` = gate cerrado |
| `GRIID_EXTERNAL_LIKES_UID_QUOTA` | `1` | opcional, por UID y día |

Sin clave, sin URL, con `http` o con cuota `0`, `closed_reason()` devuelve el
motivo y `dispatch()` responde `cerrado`. No se abre ningún socket.

## Estados

| Estado | Significado |
| --- | --- |
| `cerrado` | Gate cerrado: `sin_clave`, `sin_url`, `url_no_https`, `sin_cuota_diaria`, `cuota_dia`, `cuota_uid`. |
| `aceptado` | 2xx. Lleva `provider_id` si lo devolvió. **Nunca** `confirmado`. |
| `rechazado` | 4xx: `credenciales_api` (401/403), `limite_proveedor` (429) u otro rechazo. |
| `incierto` | 5xx o fallo de red: pudo o no haberse entregado. |

`confirmed` es **siempre** `False` y el estado `confirmado` no existe en esta
capa. Un 401 de la API externa **no** toca el pool de invitados: son sistemas
separados, y un fallo del proveedor externo no debe costar cuentas.

## Cuota local

La cuota se reserva en el contador atómico de `app/shared_state` (misma base
que el rate limit, sin tablas nuevas): ventana de 24 h por día y por UID. Es un
límite **local**; el proveedor puede tener el suyo más bajo, y entonces
responderá 429 (`limite_proveedor`).

## Lo que hay que decirle al cliente

* Que el proveedor externo es una **capa**, no la fuente de verdad.
* Que un "aceptado" no significa "entregado": se confirma con el contador.
* Que si el proveedor desaparece, el pedido queda `incierto` y se decide con la
  medición, no con la promesa.

## No está en el registro de despacho

`ExternalLikesProvider` **no** se registra en `app.providers` como
`LikeProvider`: ese registro es la puerta del despacho real (exige
`authorized` + `authorization_reference` y un contrato). La API externa es una
capa previa que puede ahorrar pool, no un canal de entrega verificado. Si algún
día se registra, deberá declarar `performs_real_side_effects=True` y una
referencia de autorización real; mientras no exista, se queda fuera.
