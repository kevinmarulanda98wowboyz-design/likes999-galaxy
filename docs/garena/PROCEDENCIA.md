# Procedencia de los endpoints — qué está verificado y qué no (T-57)

Este documento responde a una sola pregunta: **¿de dónde salió la forma de
cada petición que hace el adaptador `ff-guests`?** No contiene tokens, claves
ni valores de cabecera. La fuente de verdad es `config/garena.yaml`; esto es su
explicación.

## Las dos procedencias

| `procedencia` | Qué significa | ¿Sirve para cobrar? |
| --- | --- | --- |
| `capturado` | La forma (host, ruta, método, campos) salió de **nuestro propio tráfico**, observado con HAR o mitmproxy en un dispositivo que controlamos. | Sí, si el pool puede despachar. |
| `repos` | La forma se copió de **repositorios públicos de referencia** que documentan el protocolo. Nadie ha comprobado que el servicio la acepte hoy. | **No.** Permite una prueba técnica; el cobro queda cerrado. |
| `""` (vacío) | Sin declarar. Si `estado: capturado`, se hereda como `capturado` (un YAML anterior a T-57 solo podía llenarse capturando). En cualquier otro caso, no verificado. | Solo en el caso heredado. |

`verificado_en` es una fecha ISO que se escribe **a mano** tras el primer `2xx`
real contra el servicio. A partir de ahí el endpoint cuenta como verificado
aunque su forma venga de `repos`: la llamada real es la prueba.

## Qué se tomó de dónde

> Estado al 2026-12-06: **no hay ningún endpoint cargado**. `config/garena.yaml`
> sigue con los cuatro endpoints en `estado: pendiente`, `procedencia: ""` y
> `verificado_en: ""`. Esta sección se rellena cuando se cargue algo; hasta
> entonces, decir que algo "viene de un repo" sería inventarlo.

Cuando se cargue un endpoint desde un repositorio de referencia, se anota aquí:

| Endpoint | Origen (enlace y fecha) | Qué se copió | Qué sigue sin verificar |
| --- | --- | --- | --- |
| — | — | — | — |

Reglas para rellenar esa tabla:

1. Enlace exacto (URL del archivo y fecha de consulta). Sin enlaces no se
   apunta nada.
2. Qué se copió: ruta, método y **nombres** de campos. Nunca valores de tokens,
   ni claves, ni identificadores de cuenta.
3. Qué sigue sin verificar: el esquema de respuesta, los códigos de error, si
   el servicio exige una cabecera nueva, si la ruta sigue viva.

## Cómo se refleja en el sistema

* `garena.endpoints_status()` publica `procedencia`, `verificado_en` y
  `verificado` por endpoint.
* `tools/capture_check.py` los imprime y calcula `cobrable` (forma completa
  **y** verificada).
* `boost.provider_state()` publica `endpoints`, `test_dispatch_ready` y
  `procedencia_warning`; la pantalla de Potenciar cuenta muestra el aviso.
* La puerta de cobro (`GuestPoolAdapter.payment_allowed`) rechaza con
  `endpoint_no_verificado:like,refresh` mientras falte la verificación. La
  puerta de despacho de prueba (`dispatch_allowed`) no la exige.

## Cómo se verifica un endpoint

1. Cargar la forma con `tools/capture_to_yaml.py --procedencia repos` (o a mano).
2. Ejecutar **una** llamada real con un invitado de prueba.
3. Si responde `2xx`, escribir la fecha en `verificado_en`.
4. Volver a pasar `tools/capture_check.py`: `cobrable` debe pasar a `true`.

Si la llamada falla, **no** se escribe la fecha: el endpoint sigue en `repos` y
el cobro sigue cerrado. Un fallo no se convierte en una verificación.
