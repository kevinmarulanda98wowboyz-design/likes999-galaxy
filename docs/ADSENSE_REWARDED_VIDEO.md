# AdSense y vídeo recompensado (2026-12-01)

## Estado

- **AdSense estándar:** código oficial integrado en las superficies públicas de
  contenido. El loader se sirve con el `client` real
  `ca-pub-4628365603985976`.
- **Unidades de anuncio:** helper listo (`app.adsense.manual_unit_html`), pero
  **sin slot IDs**. Un `<ins class="adsbygoogle">` sin `data-ad-slot` no se
  publica: AdSense lo rechazaría. Los slot IDs se crean en la cuenta y se
  configuran después; no se inventan.
- **Vídeo recompensado:** **no activado**. No hay ruta que acredite monedas, ni
  temporizador de cliente que sustituya una verificación de servidor.

## Espacios manuales preparados

Cada ubicación se activa por separado con una variable de entorno. Sin un
`data-ad-slot` numérico válido el helper devuelve cadena vacía: no se pinta ni
el marco, así que un ID pendiente no deja un hueco vacío en producción.

| Ubicación | Variable | Página |
| --- | --- | --- |
| `griid_galaxy_top` | `LIKES999_ADSENSE_SLOT_GALAXY_TOP` | `/galaxy` |
| `griid_galaxy_result` | `LIKES999_ADSENSE_SLOT_GALAXY_RESULT` | resultado de `/galaxy/solicitud` |
| `griid_comunidad_footer` | `LIKES999_ADSENSE_SLOT_COMUNIDAD_FOOTER` | `/comunidad` |
| `griid_consulta_footer` | `LIKES999_ADSENSE_SLOT_CONSULTA_FOOTER` | `/consulta` |
| `griid_directorio_footer` | `LIKES999_ADSENSE_SLOT_DIRECTORIO_FOOTER` | `/directorio` |

Todos son bloques en flujo normal, con etiqueta visible **Publicidad**, sin
`position:fixed`, sin pop-up y sin reproducción automática. El CSS oculta el
bloque cuando AdSense marca la unidad como `unfilled` (mejora progresiva con
`:has`; sin ese selector el bloque sigue siendo compacto).

No se activan anuncios automáticos desde el código. Si la cuenta tiene *Auto
ads* encendido, el propietario debe apagarlo en AdSense: el repositorio solo
solicita unidades manuales.

## Código oficial entregado

```html
<script async
  src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4628365603985976"
  crossorigin="anonymous"></script>
```

Se emite **una sola vez** en el `<head>` de:

`/galaxy`, `/consulta`, `/comunidad`, `/explorar`, `/soporte`, `/directorio`,
`/buscar`, `/herramientas`, `/perfiles`, `/u/<nick>` y el shell React `/v2`.

No se emite en `/admin`, `/vendedores`, `/cuenta`, `/planes`, `/portal`,
`/privacidad` ni `/docs`: son superficies autenticadas, transaccionales o
legales, donde el loader no aporta y amplía la superficie de terceros.

La CSP conserva `default-src 'none'` en las páginas HTML clásicas y solo abre
los hosts que el loader y la medición de calidad de tráfico de AdSense usan:

- `https://pagead2.googlesyndication.com`
- `https://googleads.g.doubleclick.net`
- `https://tpc.googlesyndication.com`
- `https://ep1.adtrafficquality.google`
- `https://ep2.adtrafficquality.google`
- `https://www.google.com`
- `https://www.gstatic.com`

`ep1`/`ep2.adtrafficquality.google` son el beacon SODAR de calidad de tráfico:
bloquearlo genera una violación de CSP real en cada página con anuncio y
degrada la comprobación de tráfico inválido. Se añadieron tras reproducir la
violación en Chromium.

No se usa `https:` ni `unsafe-inline` para scripts. El HTML clásico usa
`nonce`; el shell React inyecta el nonce en `frontend/index.html` al servir.

`GET /ads.txt` publica la línea de vendedor autorizado:

```text
google.com, pub-4628365603985976, DIRECT, f08c47fec0942fa0
```

## Vídeo recompensado: auditoría de Google Ad Manager

Google Ad Manager **sí** soporta rewarded ads para web con GPT:

- El editor crea la pantalla de opt-in y entrega la recompensa.
- Se usan `googletag.defineOutOfPageSlot(..., OutOfPageFormat.REWARDED)` y los
  eventos `rewardedSlotReady`, `rewardedSlotGranted` y `rewardedSlotClosed`.
- El anuncio debe estar visible al menos **7 segundos** si es display.
- GAM puede validar la interacción con **SSV**: un `GET` de los servidores de
  Google al endpoint del editor cuando el usuario completa la interacción.
- SSV para rewarded web está disponible desde el **29 de octubre de 2026**
  según las notas de versión de Ad Manager.

### Lo que falta para poder acreditar una Wallet

La página oficial de rewarded web describe el callback SSV, pero **no documenta
`user_id` ni `custom_data` para GPT**. Sin uno de esos campos, una llamada SSV
firmada prueba que *alguien* completó un anuncio, no **qué cuenta GRIID** debe
recibir las monedas. Acreditar por el evento JavaScript `rewardedSlotGranted`
sería confiar en el cliente y permitiría recompensas sin anuncio.

Por eso `app/gam_ssv.py` implementa la parte verificable y deja el crédito en
fallo cerrado:

1. La firma es ECDSA/SHA-256 sobre la query cruda anterior a `&signature=`.
2. `signature` y `key_id` deben ser los dos últimos parámetros.
3. Se valida frescura, `transaction_id`, `reward_amount`, `ad_unit` y
   `reward_item`.
4. Para acreditar se exige un token de anuncio de GRIID (el mismo de
   `credits.issue_ad_token`) repetido en `custom_data`; además `user_id`, si
   viene, debe coincidir.
5. El `transaction_id` es la clave de idempotencia; un reintento no paga dos
   veces.

El módulo **no está conectado a ninguna ruta** y no se usa hasta confirmar con
la cuenta de Ad Manager que el SSV web entrega `custom_data` (o acordar otro
mecanismo de correlación). El servidor de claves oficial de las guías SSV de
Google es `https://www.gstatic.com/admob/reward/verifier-keys.json`; la página
de rewarded web no imprime la URL, así que debe confirmarse antes de programar
un descargador de claves.

## Configuración pendiente (cuenta, no repositorio)

1. Crear/confirmar la cuenta de AdSense `ca-pub-4628365603985976` y verificar
   `griid.online`.
2. Crear los bloques de anuncio y copiar sus `data-ad-slot`.
3. Si se activa recompensado: crear la unidad *rewarded* en GAM, configurar
   `reward_amount`/`reward_item`, habilitar SSV y registrar la URL HTTPS del
   endpoint.
4. Confirmar por escrito con Google cómo se correlaciona el SSV web con la
   cuenta. Sin esa confirmación, el recompensado queda apagado.
5. Solo entonces exponer una ruta de callback que llame a
   `parse_and_verify` + `claim_gam_ssv_reward`, con límite por IP, cuerpo
   máximo, registro sin secretos y las mismas cuotas de `credits`.

## Pruebas

- `backend/tests/test_adsense_integration.py`: loader exacto y una sola vez,
  páginas sensibles sin loader, CSP por host, shell React con nonce, `ads.txt`,
  helper de unidad sin `position:fixed` y las cinco ubicaciones nombradas
  (desactivadas sin ID, independientes entre sí y colocadas en su página).
- `backend/tests/test_gam_ssv.py`: firma ECDSA válida, manipulación, caducidad,
  `transaction_id` inválido, `custom_data` ausente/ajeno, crédito único y libro
  mayor.
- `backend/tests/test_ad_rewards_verified.py`: contrato HMAC anterior sigue
  intacto.

## Fuentes oficiales

- AdSense: `https://support.google.com/adsense/answer/9274025`
- GPT rewarded: `https://developers.google.com/publisher-tag/samples/display-rewarded-ad`
- GAM rewarded web (incluye SSV): `https://support.google.com/admanager/answer/9116812`
- Notas de versión con SSV web (29-oct-2026):
  `https://support.google.com/admanager/answer/16817645`
- SSV ECDSA y claves: `https://developers.google.com/admob/android/ssv`
