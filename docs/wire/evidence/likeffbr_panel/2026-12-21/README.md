# likeffbr_panel — activación autenticada (2026-12-21)

- Superficie: `likeffbr_panel`
- Contrato: `POST /painel/autolike/novo`, `auth: session_cookie`, `limite_dia: 1`
- Operador: `kevin`
- Resultado: **sesión válida**, **un único envío de activación aceptado**.

## Secuencia

1. `GET /painel/autolike` con la cookie del operador: `200`, panel autenticado.
2. `POST /painel/autolike/conferir` (consulta de solo lectura) con
   `uid=449151906` en BR y US: `200 {"ok":true, "nick":"ᴋᴇᴠɪɴ⁹⁹⁹ꫝ",
   "likes":24533, "ja_cadastrado":false}`. También se consultó
   `8587184740` en US: `200 {"ok":true, "likes":933}`.
3. `GET /painel/autolike` libre para obtener el `_csrf` del formulario.
4. `POST /painel/autolike/novo` con `uid=449151906`, `regiao=BR` y `_csrf`:
   `200` tras el redirect. El panel quedó con **1 ID** (`449151906 · BR`).
5. `GET /painel/autolike` de verificación: `200`; el HTML muestra
   `Seus IDs 1` y el ID agregado.

## Qué significa

El panel es un **autolike programado**: la activación agrega el ID a la cola
diaria de las 04:05 (Brasília). No entrega likes en el momento, así que esta
captura **no** mide un delta de contador. Por eso el contrato sigue en
`procedencia: pendiente` y `habilitado_cobro: false`.

Evidencia:

- `request.curl` y `response.txt` del POST: esta carpeta.
- `../2026-12-21-verify/`: GET libre posterior que muestra el ID agregado.

La cookie no aparece en la evidencia: solo `Cookie: <REDACTADO>`.
