# likeff.com.br — evaluación Tier B

- Fecha: 2026-12-13
- Tier: B (candidato; no activado)
- Autorizado: pendiente de `LIKESFFBR_API_KEY`
- Referencia: este documento
- Mecanismo de auth: API key `lk_...` de un plan activo
- Contrato observado: `GET /v1/like?uid=<uid>&qtd=<n>&region=<región>`
- Estado: **no implementado**; falta la clave y confirmar el plan contratado

## Lo que es

`https://likeff.com.br/painel/autolike` es el panel de Likesff (Brasil). Sin
sesión redirige a la portada. El acceso es con Google (`/entrar/google`) y no
hay formulario de registro. El panel muestra plan, claves, pedidos y Autolike;
el Autolike es un envío programado a las 04:05, no un envío gratuito.

## Precio y clave

- Los planes de API publicados empiezan en **R$ 29,90/mes** (Start).
- La documentación exige un plan activo para crear la clave: «Crie sua chave
  em Painel → Chaves de API (precisa de um plano ativo)». La clave empieza por
  `lk_`.
- La clave va en el servidor (`X-Api-Key`, `Authorization: Bearer` o `?key=`);
  nunca en el navegador.

## Contrato

`https://likeff.com.br/docs` documenta:

- `GET /v1/like` con `uid` (5 a 20 dígitos), `qtd` (1 a 2.000, por defecto 100)
  y `region` (por defecto `BR`).
- Respuesta con `sucesso`, `likes_antes`, `likes_depois`, `likes_enviados` y
  `uso` (límites diario/mensual).
- Un mismo ID no recibe de nuevo hasta 24 h después de la última entrega
  (`ID_COOLDOWN`, sin descuento).
- La respuesta del like puede tardar hasta ~90 s; recomienda timeout de 110 s.
- Límites diarios/mensuales según el plan; llamadas 60/min por clave.

## Sondas realizadas

| Petición | Resultado |
|---|---|
| `GET /v1/like?uid=999999999999999` sin clave | `401 SEM_CHAVE` |
| `GET /v1/like?uid=999999999999999&key=x` | `401 CHAVE_INVALIDA` |
| `GET /v1/info?uid=999999999999999&key=x` | `401 CHAVE_INVALIDA` |
| `GET /painel/autolike` sin sesión | redirige a la portada |

No se envió ningún like real: todas las sondas usaron un UID inexistente y una
clave inválida.

## Rutas de captura revisadas

- **Vía 1, clave en `/docs`:** no hay ninguna clave viva. El único texto que
  coincide con `lk_` es el marcador `lk_sua_chave` de los ejemplos.
- **Vía 3, bundle público de `/painel/autolike`:** sin sesión redirige a `/`.
  El único asset público es `/js/site.js`, que solo cierra el menú móvil; no
  contiene `/api/`, CSRF ni rutas de Autolike.
- **Vía 2, cookie de sesión del panel:** no se ejecutó. Usar la sesión para
  llamar endpoints internos de envío y evitar el plan de pago queda fuera del
  contrato de API y del alcance de este repositorio. La vía limpia es la clave
  `lk_...` de un plan activo o una clave de prueba que entregue el proveedor.

## Decisión

- **No es gratis.** El «envío al día» es el Autolike de un plan de pago, no un
  cupo gratuito.
- Es técnicamente mejor que likesffx para el envío público: no exige captcha,
  no vincula la cuenta del usuario, la clave vive en el servidor y el propio
  proveedor devuelve `likes_antes`/`likes_depois` (no necesita el medidor de
  Garena).
- El cupo diario es de la clave, compartido por todos los usuarios de GRIID.
  Si la comunidad crece, hay que dimensionar el plan o rotar claves.
- No se debe automatizar el panel con la sesión de Google: exigiría guardar
  cookies de sesión de un tercero, es frágil y queda fuera del contrato de API.

## Para activarlo

1. Contratar un plan y crear una clave `lk_...` en el panel.
2. Guardarla como `LIKESFFBR_API_KEY` en `.vps/.env` (nunca en el repo).
3. Implementar el proveedor `likeffbr` y un endpoint público sin captcha.
4. Probar un envío real con un UID propio y confirmar `likes_enviados > 0`.
