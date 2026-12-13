# ADR-0011 — Captura autenticada de panel

- Estado: **aprobado**
- Fecha: 2026-12-13
- Enmienda: T-58 (alcance)

## Contexto

`likeff.com.br` publica una API con clave `lk_...` para los planes de pago y un
panel privado (`/painel/...`) al que se entra con la sesión del operador. La
evaluación previa (`docs/wire/evidence/likeffbr/2026-12-13/README.md`) descartó
la cookie del panel por considerarla una credencial de un tercero y porque la
vía documentada exige un plan activo.

Esa lectura confunde dos cosas: la cookie es del operador que ya inició sesión
en el panel, no de un usuario final, y el objetivo de esta fase es **probar**,
no cobrar. Sin captura no hay contrato observado y sin contrato no se puede
decidir si el panel sirve para algo.

## Decisión

1. Se autoriza capturar el backend del panel con la sesión del operador.
2. La cookie de sesión es credencial del operador, no de un tercero.
3. `auth: session_cookie` es válido en el contrato, junto a `api_key`.
4. `GET` es libre; un único envío por prueba.
5. Si el panel y `/v1` divergen, gana el contrato, no la intuición.

## Consecuencias

- El plan de pago deja de ser requisito para *probar*.
- La sesión caduca: `needs_relink` aplica igual que con refresh token.
- La cookie no se escribe en el repositorio ni en la evidencia: se guarda
  cifrada en el vault (`LIKES999_WIRE_VAULT_KEY`) y se redacta en toda salida.
- Un `GET` de lectura no consume el cupo de envío. El envío real (aunque sea
  `GET /v1/like`) se limita a **uno por prueba** y sigue sujeto a `limite_dia`.
- `procedencia: pendiente` no habilita cobro. La captura produce evidencia; la
  promoción a `observado` sigue exigiendo `2xx` y delta medido independiente.
- Si el contrato declara una ruta distinta de `/v1`, se usa la del contrato.
  `/v1` es una referencia pública, no la fuente de verdad del panel.

## Invariantes

- Nunca se guardan cookies, claves ni tokens de terceros en el repositorio.
- Un `2xx` del panel no confirma una entrega.
- Sin evidencia enlazada y delta positivo, `allow_charge` sigue cerrado.
- No se tocan `guests.db`, `/data/guests.db` ni `MAX_GUESTS_PER_ORDER`.
