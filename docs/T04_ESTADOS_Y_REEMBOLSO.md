# T-04 — Estados honestos y reembolso automático (preparación)

**Implementado** en `backend/app/refunds.py` + `backend/scripts/refund_job.py`
(commit de T-04, rama `feat/t0106-release`). El diseño de abajo es el contrato
que la implementación respeta. No se toca Wallet, Historial, `CreditLedger`,
misiones, Stories, música, galería, feed ni ningún servicio del VPS.

### Lo que quedó implementado

* `refund_request(session, request_id)` — idempotente por `op-<id>`; la
  comprobación del asiento y el abono ocurren dentro de `BEGIN IMMEDIATE`.
* `refund_sweep(session, limit=200)` — job horario: recorre `no_confirmado`,
  `fallido`, `rechazado` y `cancelado`, y solo abona filas con un cargo
  `free_send`. `incierto` y `confirmado` no se tocan.
* `scripts/refund_job.py` — entrada para cron/systemd; repetirlo no duplica.
* Transiciones ampliadas en `operation_state.py`: `no_confirmado→reembolsado` y
  `rechazado→reembolsado` (terminales).
* El cupo diario (`sends_today`) se devuelve **solo** si el envío fue del mismo
  día UTC; `last_send_at` no se reescribe desde el job (un cooldown viejo no se
  regala).
* `simulado` queda fuera del reembolso automático: en modo medición no debería
  producirse; si se produce, es un aviso de configuración, no un cargo a
  compensar en silencio.

## Decisión de taxonomía (aprobada)

Se **reutiliza** la taxonomía existente de `app/domain.RequestStatus`. No se
añade un estado `INCONCLUSO`: el catálogo ya tiene `incierto` para ese caso y
`no_confirmado` para "el proveedor aceptó pero no hay evidencia medida".

| Estado | Qué significa | ¿Reembolso automático? |
|---|---|---|
| `solicitado` | validada y aceptada, sin despacho todavía | no |
| `procesando` | el worker la tomó | no |
| `enviado` | el proveedor acusó recibo de la operación | no |
| `confirmado` | dos lecturas **independientes** con aumento medido | no (se cobra) |
| `no_confirmado` | aceptación del proveedor sin medición, o medición sin aumento | **sí** |
| `fallido` | error permanente del proveedor o de la validación | **sí** |
| `incierto` | timeout/5xx tras el despacho: resultado desconocido | no (revisión manual) |
| `rechazado` / `cancelado` | nunca hubo despacho | sí, si llegó a cobrarse |
| `reembolsado` | el cargo se revirtió con asiento explícito | terminal |

## Reglas de reembolso

1. Solo se reembolsa el cargo **de esa solicitud** (`request_id`/`operation_id`),
   nunca "el último cargo".
2. El reembolso es **idempotente**: una segunda llamada no crea un segundo
   asiento ni suma dos veces al saldo.
3. `incierto` **no** se reembolsa solo. No se sabe si el proveedor entregó; un
   reembolso automático podría regalar likes ya entregados. Requiere revisión.
4. `no_confirmado` **sí**: no hay evidencia de entrega, así que el usuario no
   debe pagar por algo no verificado.
5. El reembolso usa el **ledger canónico** (`CreditLedger` vía `credits._ledger`),
   con `reason` y `reference` del `operation_id`. No se crea un balance paralelo.

## Ganchos existentes (no reconstruir)

- `app/credits.py::_refund_definite_failure` ya compensa un fallo definitivo:
  devuelve saldo, restaura `last_send_at`/`sends_today`, escribe el asiento
  `free_send_reversal` y transiciona a `reembolsado` bajo `begin_immediate`.
- `app/credits.py::send_likes` cobra una sola vez con `_CreditCharge` (snapshot
  de saldo y contadores) antes de despachar.
- `app/credits.py::_result_for_request` ya distingue `confirmed`, `simulated`,
  `uncertain` y `delivered_likes` (0 salvo confirmación).
- `app/delivery_counter.py` (T-06) devuelve el delta medido o `None`; es la
  fuente que decidirá entre `confirmado` y `no_confirmado`.
- `tests/test_boost_page.py::test_a_rejected_request_is_refunded` cubre hoy el
  reembolso del rechazo.

## Trabajo pendiente para ejecutar T-04

1. Generalizar `_refund_definite_failure` a `_refund_request(request, reason)`
   idempotente (guardar `reference=operation_id` y comprobar el asiento antes de
   escribir).
2. En el cierre de la operación, mapear el veredicto de `delivery_counter`:
   `confirmado` → `confirmado`; `sin_cambio`/`descenso`/`no_verificable` con
   acuse de proveedor → `no_confirmado` + reembolso; `incierto` → sin reembolso.
3. Pruebas: confirmado no reembolsa; `no_confirmado` reembolsa una sola vez;
   doble llamada produce un solo asiento; `incierto` no reembolsa; el saldo
   final cuadra con el ledger.
