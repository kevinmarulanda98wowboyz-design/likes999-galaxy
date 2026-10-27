# Integración Discord — diseño, pruebas y plan de validación

Complementa `docs/HYPERLIKE-RESEARCH.md`. Este documento describe lo que se
construyó, cómo se probó y qué falta para que el envío real pueda activarse.

## 1. Qué se implementó

| Pieza | Archivo | Efectos |
|---|---|---|
| Comandos y plan | `backend/app/discord_bot.py` | Ninguno (lógica pura) |
| Tarjeta de resultado | `backend/app/discord_bot.py` | Ninguno (función pura) |
| Endpoint de simulación | `POST /api/discord/simulate` | Ninguno (solo lectura) |
| Endpoint de tarjeta | `POST /api/discord/result-card` | Ninguno (función pura) |
| Pruebas unitarias | `backend/tests/test_discord_bot.py` | — |
| Pruebas de integración | `backend/tests/test_discord_integration.py` | — |
| Comprobaciones de humo | `backend/scripts/smoke.sh` §11 | — |

No se añadió ningún adaptador de proveedor, ninguna URL de terceros y ninguna
credencial. El módulo no puede alcanzar la puerta de envío: no la importa.

## 2. Decisiones de diseño y su porqué

### 2.1 Se reutiliza la lógica de WhatsApp en vez de duplicarla

`discord_bot.py` no reimplementa la gramática ni la política de regiones: llama
a `whatsapp.parse_command` y `whatsapp.plan_command`. Lo que sí añade es lo
propio de Discord: quitar la mención inicial (`<@123>`, `<@!123>`) y normalizar
los prefijos heredados (`!like`, `.likes`, `!likeff`). Duplicar el parser
habría creado dos sitios que mantener honestos; con uno solo, una corrección en
la validación vale para las dos interfaces.

El fallo de ordenación de prefijos (`!like` coincidiendo antes que `!likes`)
lo detectó una prueba, no una lectura: los prefijos se ordenan ahora de más
largo a más corto.

### 2.2 La tarjeta no puede afirmar una entrega

Es la regla central. `is_confirmed()` exige **dos** condiciones a la vez:

1. estado `confirmado`, y
2. un contador medido que haya subido (`after > before`).

Con una sola no basta. Un estado lo puede fijar un llamante de forma optimista;
un aumento se puede observar sin que la solicitud sea nuestra. Si falta
cualquiera de las dos, la tarjeta dice `NO CONFIRMADO` y explica por qué en
palabras, sin depender de que el lector note un campo ausente.

### 2.3 Un contador no medido nunca es un cero

`None` se imprime como `no medido`. Mostrar `0` sería afirmar una medición que
no se hizo. Por la misma razón, el delta que muestra la tarjeta confirmada se
**deriva** de los dos contadores medidos y no del campo `likes_added` que envíe
el llamante: una prueba de integración envía `likes_added: 9999` con estado
`enviado` y comprueba que ese número no aparece en la tarjeta.

### 2.4 Cuota explícita, nunca inventada

`quota_view()` distingue tres casos: no consultada, usada sin límite informado,
y usada con límite. Cuando el límite no se conoce, no se inventa uno. La cuota
es una decisión del servicio, no una garantía del juego (hipótesis H4 del
informe de investigación).

## 3. Resultados de pruebas

### 3.1 Unitarias (`tests/test_discord_bot.py`) — 30 pruebas

Cubren: mención inicial (simple y `!`), que una mención no inicial no se toca,
normalización de prefijos, delegación de entradas no textuales, `/cuota`,
`is_confirmed` en sus cinco casos (sin medición, estado solo, aumento sin
estado, sin cambio, decremento), y el renderizado (no medido, nada enviado,
sin cambio, HTTP 200 no es prueba, región desconocida, delta del llamante
ignorado, cuota opcional, errores, ayuda).

### 3.2 Integración (`tests/test_discord_integration.py`) — 11 pruebas

Cubren los endpoints reales vía `TestClient`: 401 sin credenciales, parseo de
mención, que nunca despacha, que la región no se inventa, que no se crea
ninguna solicitud (comparando `/api/metrics`), rol `viewer` suficiente, y los
cuatro casos de la tarjeta.

### 3.3 Suite completa

```
369 passed, 1 warning
```

(328 antes de esta fase + 41 nuevas. Sin regresiones.)

### 3.4 Verificación en vivo (backend real, HTTP real)

Servidor `uvicorn` en `127.0.0.1:18093`, clave de arranque con formato
`k999_<prefijo>_<secreto>`.

| Comprobación | Resultado |
|---|---|
| `simulate` con `<@123456> /like 907193902 BR` | `region: BR`, `would_dispatch: false`, «Nada fue enviado ni cobrado» |
| `simulate` sin clave | `401` |
| `result-card` con `status: enviado, likes_added: 9999` | `confirmed: false`, el 9999 **no** aparece |
| `result-card` con `confirmado` y 1000→1100 | `confirmed: true`, «Likes anadidos: +100 (medido)» |
| `result-card` sin clave | `401` |
| `total_requests` antes/después de 3 simulaciones | `0` → `0` |
| `/cuota` | «Cuota diaria: no consultada» |

### 3.5 Comprobaciones de humo

`backend/scripts/smoke.sh` §11 añade 10 comprobaciones de Discord (401, parseo,
no despacho, las cuatro reglas de la tarjeta, y que no crea solicitudes).
Resultado: `SMOKE OK`.

## 4. Plan de validación antes de activar el envío

Ninguna de estas etapas se ha ejecutado; se listan como el camino requerido.

1. **Documentación.** Obtener del proveedor la URL base, el contrato de
   autenticación, los códigos de región admitidos y los límites por UID/día.
2. **Autorización por escrito.** Una referencia citable que autorice el uso
   desde este proyecto. Sin ella, `authorization_reference` queda vacío y la
   puerta sigue cerrada.
3. **UID de prueba consentido.** Un UID cuyo propietario autorice la prueba.
4. **Adaptador.** Rellenar `TemplateLikeProvider` (URL, rutas, autorización).
   Solo esos tres puntos; el resto del pipeline ya existe.
5. **Diagnóstico no destructivo.** Solo lectura del contador. Sin envío.
6. **Simulación.** `dry_run` con el adaptador ya configurado.
7. **Una prueba real consentida.** Lectura antes, un único envío, lectura
   después. Se registra la evidencia.
8. **Verificación.** `confirmado` solo si `after > before`. Un `200` no basta.
9. **Rotación de clave** si la prueba usó una real.

## 5. Datos que faltan para confirmar el proveedor

> **Actualizado.** La fase de investigación desde `discord.gg/hyperultra` añadió
> hallazgos nuevos. Ver `docs/HYPERLIKE-PUBLIC-SOURCES.md` §D (lista de
> preguntas al desarrollador) y §Bloqueantes. Se ha añadido un bloqueante más:
> el campo «likes posteriores» del bot es aritméticamente `anteriores +
> enviados`, así que no sirve como medición independiente.

| # | Dato | Por qué es imprescindible |
|---|---|---|
| 1 | URL base del servicio | Sin endpoint no hay nada que llamar |
| 2 | Contrato de autenticación (cabecera, formato de clave) | Sin él, toda llamada da 401 |
| 3 | Códigos de región reales (BR, SAC, US, NA, IND…) | Una API que funciona en BR puede no cubrir LATAM |
| 4 | Endpoint de **lectura** de contador, separado del de envío | La verificación antes/después depende de él |
| 5 | Referencia de autorización por escrito | Requisito de la puerta `dispatch_allowed` |
| 6 | Límites por UID, por IP y por día | Para no duplicar ni abusar |
| 7 | Formato de respuesta y códigos de error | Para distinguir aceptado de confirmado |
| 8 | Condiciones de uso y licencia | Requisito legal del proyecto |
| 9 | Un UID de prueba consentido | Para la prueba real |
| 10 | Comportamiento en mantenimiento | Para no confundir error con entrega |

Sin los puntos 1, 2, 5 y 9, no se puede intentar ni siquiera la etapa de
diagnóstico.

## 6. Estado del envío real

**Desactivado.** No existe proveedor autorizado ni verificable. Los dos hosts
del prior art inspeccionado no responden (404 y 408 en su raíz). El endpoint
`/api/providers` sigue mostrando únicamente `simulated`, con
`authorized: false` y `performs_real_side_effects: false`, y el smoke test lo
comprueba en cada ejecución.
