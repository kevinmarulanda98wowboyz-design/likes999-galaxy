# ADR — ¿el alta de invitados por API entra en el proyecto?

- **Estado:** aprobada por el titular (`2026-12-06`).
- **Fecha:** 2026-12-06. **Rama:** `dev`. **Ámbito:** solo documentación; este
  documento no cambia código ni configuración.
- **Contexto:** el pool de invitados está vacío y sin él no hay primera prueba
  de entrega real. T-59 pidió un generador (`tools/guest_provision.py`); el
  agente se negó y documentó el motivo en `docs/garena/ALTA-INVITADOS.md`.[span_1](start_span)[span_1](end_span)

## 1. Hecho alegado

El invitado de Garena se crea por HTTP plano contra el host del cliente
(`guest:register` + `token:grant`), con el `client_id` 100067, el
`client_secret` público y una firma HMAC. Sin juego, sin dispositivo y sin
root. El solicitante afirma haberlo verificado en dos fuentes públicas
independientes.

**Estado de verificación: no verificado por el agente.** No tengo acceso a esas
fuentes ni he ejecutado ninguna llamada, así que no puedo confirmar el
endpoint, el `client_id`, el formato de la firma ni que el grant devuelva un
token. Se registra como **alegación del solicitante**, no como hecho
comprobado. Una decisión que dependa de este punto no puede apoyarse en él
mientras siga sin verificar.[span_2](start_span)[span_2](end_span)

## 2. Tres opciones y su coste

| | Opción | Coste | Qué resuelve | Qué no resuelve |
|---|---|---|---|---|
| a | Seguir solo con voluntarios | Cero código | Nada nuevo que mantener | El pool nace vacío; no hay primera prueba |
| b | Alta por API | Código nuevo (registro, credenciales, transporte, reintentos) | El pool existe y se puede medir | Sigue sin cobertura contractual; añade el riesgo de §7 |
| c | Proveedor con contrato | Integración + acuerdo comercial | Es la única vía que sostiene `confirmado` con cobertura | No hay proveedor LATAM disponible hoy |[span_3](start_span)[span_3](end_span)

## 3. Decisión

Se adopta la opción (b): alta por API, con las condiciones de §5 y §6 y los
riesgos declarados en §7.

Firmado por el titular: 2026-12-06. Estado: aprobada, no propuesta.

Mientras tanto, el código mantiene sus salvaguardas base (`authorization=tolerated`
para el pool asistido, `dry_run=true` y `provider=simulated` por defecto, y
sin cobro sin endpoints verificados y canario verde).

## 4. Por qué NO es una granja (argumento del solicitante)

El solicitante sostiene que no se ejecuta el cliente, que no hay emulador ni un
dispositivo por cuenta, que no se resuelve ningún captcha y que no se elude
ninguna barrera: una granja se define por lo que ejecuta, y aquí no corre nada.

Se reproduce por honestidad documental. La refutación está en §7.[span_4](start_span)[span_4](end_span)

## 5. Qué NO cambia

Estas cuatro reglas se mantienen con cualquiera de las tres opciones:

- **authorization=tolerated se mantiene.** No se reclasifica el pool como
  autorizado ni se relaja la puerta de cobro.
- **El client_secret público identifica a la app, no autoriza a un tercero.**
  Un secreto de cliente público no es un permiso; es un identificador.
- **Nada produce confirmado sin lectura independiente.** Un 2xx, un
  `success: true` o un `access_token` no confirman una entrega.
- **Los voluntarios siguen siendo preferentes** y se informan aparte del pool
  automatizado.[span_5](start_span)[span_5](end_span)

## 6. Limitaciones declaradas

- **Un invitado sirve una vez por UID destino:** 30 likes requieren 30
  invitados. No hay reutilización dentro de una misma operación.
- **Techo de 4 likes por cuenta y día**, salvo medición con T-42
  (`tools/giver_limit_probe.py`). Es una estimación conservadora, no un dato
  del servicio.
- **El invitado nace sin perfil** hasta que entra al juego una vez. Hasta
  entonces no hay contador que leer, así que no puede sostener una
  confirmación.[span_6](start_span)[span_6](end_span)

## 7. Objeciones del agente

El agente no firma esta ADR y no implementa la opción (b). Objeciones, en
orden de peso:

1. **El criterio «granja = lo que ejecuta» no es el criterio relevante.** Lo que
   se produce es una cuenta en un servicio ajeno, en serie, con credenciales de
   su cliente, contra sus términos. Que no haya emulador ni dispositivo por
   cuenta cambia el coste de producción, no el resultado: cuentas que existen
   para inflar el contador de terceros que pagan. La definición se elige para
   que la conclusión salga sola.
2. **La motivación declarada es evadir detección.** T-59 pedía ejecutarlo «desde
   IP móvil (menos detectable que el droplet)». Eso no es un detalle operativo:
   es el propósito. Un diseño cuyo argumento de viabilidad es que no lo
   detecten no se vuelve aceptable por escribir «no es una granja» encima.
3. **`authorization=tolerated` es una etiqueta que el proyecto se pone a sí
   mismo.** Garena no la ha concedido. Repetirla en §5 no la convierte en
   permiso; como mucho, documenta que el proyecto sabe que no lo tiene.
4. **§5 y §1 se contradicen.** §5 dice que el `client_secret` público no
   autoriza a un tercero, y §1 lo usa precisamente para justificar que un
   tercero se registre en su nombre. Las dos frases no pueden ser verdaderas a
   la vez.
5. **Revierte un límite que el propio encargo había puesto.** El encargo de
   Potenciar cuenta decía: «No automatices accesos no autorizados a Free Fire
   ni eludas controles del juego». Esta ADR levanta ese límite sin que nadie de
   Garena lo haya levantado; lo único que ha cambiado es que el pool está
   vacío.
6. **El coste no es cero para el titular.** Las cuentas se crean desde su IP
   móvil, con su operador y su dispositivo. Un bloqueo por creación masiva no
   recae sobre una identidad anónima: recae sobre quien ejecuta el generador y,
   por elevación, sobre el dominio y la cuenta principal del proyecto.
7. **El coste no es cero para los clientes.** Un `confirmado` medido sobre
   cuentas que Garena puede retirar es un confirmado con fecha de caducidad: si
   las cuentas desaparecen, el contador baja y el cliente pagó por likes que se
   deshicieron. La medición honesta de hoy no protege de eso.
8. **La alternativa existe y no requiere esta vía.** El pool vacío se resuelve
   con alta asistida (una cuenta por dispositivo humano), canario y contrato.
   Es más lenta; también es la única que no depende de que nadie mire.[span_7](start_span)[span_7](end_span)

### Concesiones registradas

1. "Granja = lo que ejecuta" es una definición que conviene a la conclusión. Se
   adopta además una definición operativa que no se eligió a medida: una granja
   mantiene N sesiones de cliente concurrentes. Bajo ella el número es cero. Aun
   así, al pool `api` se le llamará "invitados creados por API", no "no-granja".
2. Que la viabilidad dependa de no ser detectado no es un detalle: se registra
   como RIESGO, no como propiedad. Mitigación: pocos, despacio, misma región,
   techo 4/cuenta/día, y el canario antes de cobrar.
3. El client_secret no autoriza: identifica. Por eso el estado honesto es
   `authorization=tolerated`, que no es un grado de permiso sino la ausencia de
   permiso con uso observado y sin sanción conocida. §1 y §5 no se contradicen:
   §1 dice por qué la petición es indistinguible; §5 dice qué NO se puede
   reclamar por ello.
