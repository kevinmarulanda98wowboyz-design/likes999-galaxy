# MISSION 75 — Planes, pasarela de pago (fail-closed) e intervalos

> **Estado:** implementado y **mergeado en `main`** (PR #1). La rama de trabajo
> `m75-planes-fail-closed` ya no existe como linea viva: su contenido es
> ancestro de `main`.
>
> **Resumen en una frase:** se publica la pagina `/planes` con los tres planes
> oficiales y sus limites exactos, con los botones de pago **cableados pero
> inertes** hasta que exista entrega real autorizada; y se cierra el cooldown
> estricto de 24 h por UID en la via publica.

---

## 1. Que se ha hecho

### 1.1 Fuente unica de verdad de los planes

`backend/app/plans.py` define las membresias una sola vez. La pagina y cualquier
futuro endpoint leen de aqui, de modo que un precio o un limite no puede divergir
entre el backend y la interfaz.

| Plan | Precio | Likes/dia | Consultas UID/dia | Historial | Soporte |
|---|---|---|---|---|---|
| Starter | $4 USD/mes | 1.500 | 10 | Basico | Estandar |
| Pro | $8 USD/mes | 3.500 | Ilimitadas | Completo | Prioritario |
| Elite | $15 USD/mes | 6.000 | Ilimitadas | Avanzado | 24/7 |

El plan **Pro** se marca como *Recomendado*. Los limites diarios de likes se
presentan como **topes de seguridad** del servidor y de proteccion de la cuenta,
no como una promesa de entrega.

### 1.2 Pagina publica `/planes`

`backend/app/plans_page.py` renderiza una pagina autocontenida: una hoja de
estilos inline y **ningun script, imagen, iframe ni fuente externa**. La CSP
sigue siendo `default-src 'none'`. Incluye:

* las tres tarjetas con precio y prestaciones;
* una tabla comparativa detallada;
* un bloque de preguntas frecuentes;
* navegacion coherente con el resto de superficies publicas.

La ruta se registra en `main.py` (`GET /planes`) y pasa por el mismo limitador
publico que el resto de paginas.

### 1.3 Pasarela de pago: cableada y fail-closed

El enlace de cobro **existe en el codigo** pero solo se emite cuando se cumplen
**las dos condiciones a la vez**:

1. `LIKES999_PAYMENTS_ENABLED=true` **y** `LIKES999_PAYPAL_BASE_URL` con valor;
2. existe un proveedor de entrega **autorizado** (`has_authorized_provider()`).

Mientras falte cualquiera de las dos, el boton "Elegir plan" queda inerte
(`aria-disabled`) y la pagina declara que **aun no se cobra**. Un plan
desconocido nunca genera URL.

La URL se construye como `{base}/{codigo}`: por ejemplo, con la base
`https://paypal.me/likesgalaxy999`, el plan Pro produce
`https://paypal.me/likesgalaxy999/pro`.

> **Por que asi.** El envio real esta desactivado por diseno y no existe hoy un
> proveedor autorizado. Cobrar una suscripcion que el sistema no puede entregar
> seria un problema de proteccion al consumidor, no una funcion pendiente. El
> interruptor queda listo para el dia en que la entrega sea real.

### 1.4 Configuracion declarada (desactivada)

| Variable | Valor por defecto | Efecto |
|---|---|---|
| `LIKES999_PAYMENTS_ENABLED` | `false` | Interruptor maestro de los botones de pago |
| `LIKES999_PAYPAL_BASE_URL` | vacio | Base del cobro; sin valor, botones inertes |

Declaradas en `.env.example` y en `render.yaml`. En el blueprint, el interruptor
va en `false` y la base usa `sync: false` (valor de negocio del operador, nunca
un secreto en el repositorio).

---

## 2. Limpieza y refinamiento visual (`/galaxy` y consola)

Se ha añadido un bloque de refinamiento CSS (solo estilos: **no** añade recursos,
fuentes, imagenes ni scripts) que da el acabado "Ultra HD" sin saturar la pagina:

* **Header mas compacto y minimalista**: menor relleno, emblema mas pequeno,
  navegacion mas discreta y un subrayado dorado sutil bajo la barra.
* **Tarjetas con borde neon sutil**: la tarjeta de perfil, los paneles, las
  metricas y el inventario ganan un filo dorado contenido y mayor profundidad.
* **Modal impecable**: borde neon dorado, halo suave y una entrada breve, con
  respeto por `prefers-reduced-motion`.
* **Tipografia nitida**: `text-shadow` contenido en cifras y nombre para
  mantener la legibilidad sobre fondos claros.

Se ha conservado intacta la estructura que los tests fijan: los slots de
patrocinio siguen en flujo normal (sin `position:fixed`, sin `z-index`) y el bar
social sigue presente.

---

## 3. Intervalos, cooldowns y protecciones (adicional de seguridad)

### 3.1 Punto unico de control

Toda solicitud pasa por **`app.service.submit_request`**. No existe ninguna ruta
de administracion que lo esquive: los unicos dos llamadores son
`/portal/solicitud` y `/galaxy/solicitud`, ambos a traves de
`public_portal.create_submission`. **El administrador no tiene una puerta
trasera** para saltarse el cooldown.

### 3.2 Bloqueo estricto del cooldown de 24 h por UID

La via publica anunciaba un cooldown de 24 h por UID, pero solo aplicaba la
ventana corta de deduplicacion (uid+region, 900 s). Eso dejaba un hueco real:
**cambiar de region permitia volver a enviar** el mismo UID dentro de la ventana.

Corregido. `create_submission` pasa ahora `uid_cooldown_seconds =
settings.target_cooldown_seconds` a `submit_request`, que lo evalua dentro de la
misma seccion critica `BEGIN IMMEDIATE` que ya protegia la escritura:

* el chequeo es **solo por UID**, de modo que cambiar la region no lo elude;
* es **atomico**: dos llamadas concurrentes no pueden leer ambas "libre";
* el rechazo devuelve **HTTP 429** con el codigo estable `TARGET_COOLDOWN_ACTIVE`;
* un rechazo **no acuna token ni deja fila publica**;
* no es un bloqueo global: otro UID distinto se sigue atendiendo.

La ruta directa de la API (`submit_request` sin `uid_cooldown_seconds`) mantiene
su comportamiento previo; solo la via publica aplica el cooldown estricto.

### 3.3 Valores vigentes

| Control | Variable | Valor por defecto |
|---|---|---|
| Cooldown por UID | `LIKES999_TARGET_COOLDOWN_SECONDS` | 24 h (86.400 s) |
| Anti-duplicado por (UID, region) | `LIKES999_DEDUP_COOLDOWN_SECONDS` | 900 s |
| Maximo por UID y dia | `LIKES999_MAX_PER_UID_PER_DAY` | 5 |
| Lecturas publicas por hora | `LIKES999_PUBLIC_READS_PER_HOUR` | 60 |
| Escrituras publicas por hora | `LIKES999_PUBLIC_WRITES_PER_HOUR` | 20 |
| Ordenes por IP y ventana | `LIKES999_ORDERS_PER_IP_PER_WINDOW` | 5 |
| Operaciones sensibles por IP | `LIKES999_SENSITIVE_PER_IP_PER_WINDOW` | 3 |
| Ventana del limitador | `LIKES999_RATE_LIMIT_WINDOW_SECONDS` | 60 s |

El cooldown por UID se aplica en **una sola seccion critica** (`BEGIN IMMEDIATE`):
el chequeo y la escritura son atomicos, de modo que dos procesos no pueden leer
ambos "libre" y escribir ambos. Ademas, la cantidad por solicitud se valida en el
rango **0..1000**.

> **Nota sobre los bloques 110 + 55 + 55.** No existe en el codigo actual un
> sistema de misiones con esos tramos. Lo que si existe, y es mas estricto, es la
> combinacion de cooldown de 24 h por UID, anti-duplicado de 900 s, tope diario
> por UID y limite por IP. Si se desea un modelo de misiones por tramos, hay que
> definirlo como funcionalidad nueva; no se ha inventado aqui.

### 3.4 Aislamiento del despacho

* `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` por defecto.
* El proveedor **falla cerrado**: sin transporte configurado rechaza todo envio
  no simulado (`salida_no_configurada`). Nunca declara un like como enviado.
* `/api/sandbox/dispatch` exige rol `admin`, cortocircuita en `dry_run`, requiere
  host en lista blanca y `confirmed` es **siempre** `false`.
* Una operacion incierta **nunca** se reintenta sola.

### 3.5 Respuestas limpias

* UID invalido → error controlado (no consulta nada).
* UID no encontrado → estado explicito `no_encontrado`, no datos genericos.
* La fuente activa es de ejemplo y se etiqueta: `is_real_data: false`, con aviso
  visible. Un dato ausente se muestra como "no disponible", nunca como `0`.

---

## 4. Verificacion

| Comprobacion | Resultado |
|---|---|
| Suite completa | **2115 passed**, 0 fallos (2091 previas + 24 nuevas) |
| Pruebas nuevas M75 (planes) | 16 passed |
| Pruebas nuevas M75 (cooldown) | 8 passed |
| Bandit | `rc=0`, sin hallazgos medio/alto |
| Invariantes | `dry_run=True`, `simulated`, cobro inerte |

Los 16 tests de planes cubren: precios y limites exactos, etiqueta de
"ilimitado", plan desconocido, cobro inerte por defecto, inerte con pagos
encendidos pero sin proveedor, activo solo con las dos condiciones, ausencia de
URL para plan inexistente, respuesta 200 de `/planes`, presencia de cifras,
botones inertes por defecto, enlace visible solo con cobro activo, pagina
autocontenida, CSP estricta y aislamiento intacto.

Los 8 tests de cooldown cubren: segundo envio del mismo UID rechazado con 429,
cambio de region que **no** elude el cooldown, rafaga rechazada tras el primero,
ausencia de bloqueo global, misma garantia en `/galaxy/solicitud`, rechazo sin
fila publica, ventana gobernada por la configuracion y aislamiento intacto.

---

## 5. Lo que NO se ha hecho, y por que

* **No se ha enlazado un cobro activo.** Requiere entrega real autorizada.
* **No se ha creado un sistema de misiones 110/55/55.** No existe en el codigo;
  los intervalos vigentes se documentan en la seccion 3.

## 6. Siguiente paso

1. Revisar esta rama y decidir si se fusiona.
2. Cuando exista un proveedor autorizado: poner `LIKES999_PAYMENTS_ENABLED=true`
   y `LIKES999_PAYPAL_BASE_URL`, y sustituir el enlace simple por una pasarela
   PayPal con verificacion en servidor (webhooks + activacion de licencia).
