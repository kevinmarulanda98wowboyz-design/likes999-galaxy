# PROVIDER GATEWAY — Capacidades, coste y reintentos seguros

Código: `backend/app/providers/capabilities.py`, `backend/app/providers/gateway.py`
Pruebas: `backend/tests/test_gateway.py` (24) + escenarios 6, 7, 15, 16 en
`test_acceptance_scenarios.py`

---

## El principio

> **Nada es compatible por defecto.**

Un proveedor que no *declara* una capacidad, una región o un precio **no la
tiene**. El silencio no es consentimiento. Una lista de regiones vacía significa
"ninguna", nunca "todas".

Esto invierte el sesgo habitual de las integraciones, donde todo funciona hasta
que falla. Aquí nada funciona hasta que se declara explícitamente.

---

## Capacidades

```python
class Capability(str, Enum):
    READ_COUNTER               # leer el contador (necesario para verificar)
    DISPATCH                   # enviar likes (efecto real)
    REGION_DETECTION           # deducir la region de un UID
    PACKAGE_CATALOG            # publicar paquetes
    COST_ESTIMATE              # publicar precios
    UID_VALIDATION             # validar que un UID existe
    STATUS_QUERY               # consultar el estado de una operacion (solo lectura)
    IDEMPOTENCY                # honrar una clave de idempotencia
    INDEPENDENT_VERIFICATION   # lectura no proveniente del canal de envio
```

`INDEPENDENT_VERIFICATION` es la que decide si un proveedor puede **alguna vez**
producir un `confirmado`. Sin ella, el mejor resultado posible es
`no_confirmado`.

---

## Paquetes y coste

```python
Package(code, likes, price_minor, currency)
```

`price_minor=None` significa **precio no publicado**, y el gateway lo trata como
"no se puede estimar", nunca como "gratis".

```python
estimate_cost(caps, amount) -> CostEstimate
```

| Situación | `known` |
|---|---|
| Sin capacidad `COST_ESTIMATE` | False |
| Sin paquete que cubra la cantidad | False |
| Paquete sin precio publicado | False |
| Paquete con precio | True |

Se elige el paquete más pequeño que cubra la cantidad; si ninguno lo cubre, el
mayor declarado.

---

## Clasificación de errores

```python
class ErrorClass(str, Enum):
    TRANSITORIO_SEGURO   # no pasó nada; reintentar es seguro
    INCIERTO             # puede haberse aplicado; NO reintentar
    PERMANENTE           # reintentar no ayuda
    VALIDACION           # falló antes de cualquier llamada de red
```

| Código | Clase |
|---|---|
| `cuota_excedida`, `limite_uso` | `TRANSITORIO_SEGURO` |
| `timeout`, `respuesta_no_interpretable`, `proveedor_error`, `servicio_no_disponible`, `conexion_interrumpida` | `INCIERTO` |
| `no_autorizado`, `clave_invalida`, `uid_invalido`, `region_no_soportada`, `pack_not_exist`, `proveedor_no_configurado`, `proveedor_no_autorizado` | `PERMANENTE` |
| **Cualquier código desconocido** | **`PERMANENTE`** (el sesgo seguro) |
| HTTP 429 | `TRANSITORIO_SEGURO` |
| HTTP 5xx | `INCIERTO` |

Un código desconocido se clasifica como `PERMANENTE`, no como seguro: no se
asume que un fallo que no reconocemos sea inofensivo.

---

## Política de reintentos

```python
check_retry(caps, error_class, attempts, max_attempts) -> GatewayDecision
```

| Clase | Resultado |
|---|---|
| `INCIERTO` | **Denegado siempre.** `requires_status_check=True` |
| `PERMANENTE` | Denegado: `reintento_inutil` |
| `VALIDACION` | Denegado: `reintento_invalido` |
| `TRANSITORIO_SEGURO` sin `IDEMPOTENCY` | Denegado: `sin_idempotencia` |
| `TRANSITORIO_SEGURO` con `IDEMPOTENCY`, intentos restantes | Permitido |
| Intentos agotados | Denegado: `reintentos_agotados` |

La regla que importa: **un resultado incierto nunca se reintenta
automáticamente**. Un `timeout` tras un envío puede haber aplicado el efecto;
reintentar podría duplicar el cobro. Antes de repetir, hay que consultar el
estado por un mecanismo de solo lectura — y si el proveedor no declara
`STATUS_QUERY`, tampoco hay camino para eso.

---

## Endpoint de estimación

`POST /api/gateway/estimate` (rol `viewer`) — **solo lectura**

```json
{"amount": 500, "region": "BR"}
```

Devuelve:

```json
{
  "provider": "simulated",
  "cost": {"known": true, "price_minor": 0, "currency": "SIM", "package_code": "sim-1000"},
  "region_check": {"allowed": true},
  "dispatch_check": {"allowed": true},
  "can_confirm": {"allowed": true},
  "note": "Solo lectura: no se envia nada ni se consume cuota..."
}
```

No despacha nada y no consume cuota. El smoke test comprueba que
`total_requests` no cambia tras llamarlo.

---

## Cómo se conecta con la puerta existente

`dispatch_allowed(provider)` sigue siendo **la** puerta para efectos reales y no
se ha tocado su comportamiento. El gateway **añade** comprobaciones antes:

```
dispatch_allowed(provider)          <- puerta original: autorizacion + referencia
   │  permitido
   ▼
check_capability(caps, DISPATCH)    <- nuevo: ¿declara que puede enviar?
check_region(caps, region)          <- nuevo: ¿declara esa region?
estimate_cost(caps, amount)         <- nuevo: ¿se conoce el precio?
```

Ambas capas son fail-closed, así que añadir la segunda no puede abrir la
primera.

---

## Estado del proveedor simulado

`SimulatedProvider` declara **todas** las capacidades y las regiones
`BR, SAC, US, NA`, con paquetes `sim-100`, `sim-500`, `sim-1000` a precio 0 en
moneda `SIM`.

Esto es correcto porque es un **doble de prueba**: modela la *forma* de un
proveedor completo para poder ejercitar el pipeline. Sus contadores son en
memoria y no cuestan nada. No es una promesa de ningún servicio real.

---

## Cómo probarlo

```bash
cd backend
../.venv/bin/python -m pytest tests/test_gateway.py -v -p no:warnings
```
