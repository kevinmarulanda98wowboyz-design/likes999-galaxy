# Plan de monetización GRIID: AdSense y vídeo recompensado

Fecha: 2026-12-01. Estado: **AdSense integrado; recompensado no activado**.

Este documento separa lo que ya está implementado de lo que depende de una
cuenta, de una aprobación o de una confirmación por escrito de Google. No hay
una ruta que acredite monedas por un anuncio: el modo simulado sigue siendo el
único camino y está etiquetado como tal.

## 1. Línea A — Google AdSense (implementado)

### Qué se entrega

- Loader oficial de AdSense en las superficies públicas de contenido, una sola
  vez y con el `client` real `ca-pub-4628365603985976`.
- CSP por respuesta: solo hosts de AdSense/GAM, incluidos los beacons
  `ep1`/`ep2.adtrafficquality.google`; sin `unsafe-inline` para scripts.
- `GET /ads.txt` con la línea de vendedor autorizado.
- Unidades manuales **en flujo normal**, etiquetadas `Publicidad`, sin pop-up,
  sin capa flotante y sin refresco automático.
- Cada unidad se enciende por separado. Sin un `data-ad-slot` numérico válido
  no se pinta ni el marco: un ID pendiente no deja un hueco en producción.

| Ubicación | Variable | Página | Formato |
| --- | --- | --- | --- |
| `griid_galaxy_top` | `LIKES999_ADSENSE_SLOT_GALAXY_TOP` | `/galaxy` | horizontal |
| `griid_galaxy_result` | `LIKES999_ADSENSE_SLOT_GALAXY_RESULT` | resultado de `/galaxy/solicitud` | rectangle |
| `griid_comunidad_footer` | `LIKES999_ADSENSE_SLOT_COMUNIDAD_FOOTER` | `/comunidad` | horizontal |
| `griid_consulta_footer` | `LIKES999_ADSENSE_SLOT_CONSULTA_FOOTER` | `/consulta` | horizontal |
| `griid_directorio_footer` | `LIKES999_ADSENSE_SLOT_DIRECTORIO_FOOTER` | `/directorio` | horizontal |

### Lo que debe hacer el propietario (cuenta, no repositorio)

1. Confirmar que la cuenta `ca-pub-4628365603985976` está aprobada y que
   `griid.online` figura como sitio verificado.
2. Crear cada bloque manual en AdSense y copiar su `data-ad-slot` numérico.
3. Pegar cada ID en la variable de la tabla anterior. No hace falta tocar
   código ni reiniciar la aplicación: se lee en cada render.
4. **Apagar Auto ads** en AdSense si no se quiere que Google inserte unidades
   por su cuenta. El repositorio solo pide unidades manuales.
5. Revisar que el aviso de consentimiento (UE/Reino Unido/Suiza) esté
   configurado en la cuenta. El consentimiento es responsabilidad del
   propietario del sitio, no del helper de render.

### Límites reales

- AdSense puede no llenar una unidad. El CSS oculta el bloque cuando AdSense
  marca `data-ad-status="unfilled"`; la mejora usa `:has` y no es necesaria
  para que el bloque siga siendo compacto.
- Un `data-ad-slot` inventado no produce ingresos y puede producir tráfico
  inválido. No se inventan IDs en el código.
- No se usan anuncios automáticos, capas, pop-ups, refresco artificial ni
  clickbait. Cualquiera de esas prácticas arriesga la cuenta y no es una
  optimización legítima.

## 2. Línea B — Google Ad Manager rewarded

### Lo que Google documenta

- GPT permite `googletag.defineOutOfPageSlot(..., OutOfPageFormat.REWARDED)` y
  eventos `rewardedSlotReady`, `rewardedSlotGranted` y `rewardedSlotClosed`.
- El anuncio debe estar visible al menos 7 segundos si es display.
- GAM puede enviar un callback **SSV** por `GET` a un endpoint HTTPS del editor
  cuando el usuario completa la interacción.
- La documentación de rewarded **web** no imprime `user_id` ni `custom_data`
  para GPT. Los documentos de SSV móvil (AdMob/GAM) sí describen esos campos.

Conclusión: una firma SSV válida prueba que *alguien* completó un anuncio. Por
sí sola no prueba **qué cuenta GRIID** debe recibir las monedas.

### Diseño seguro (fail-closed)

La recompensa solo se acredita si se cumplen **todas** estas condiciones:

1. La petición llega a un endpoint HTTPS propio y pasa límite por IP, tope de
   cuerpo y método `GET`.
2. La firma ECDSA/SHA-256 se verifica sobre la query cruda anterior a
   `&signature=`; `signature` y `key_id` son los dos últimos parámetros.
3. La clave pública se obtiene del endpoint oficial de verificación y se
   cachea con TTL; una clave desconocida no se inventa.
4. `transaction_id` es la clave de idempotencia. Un reintento no paga dos veces.
5. `reward_amount`, `reward_item` y `ad_unit` coinciden con la unidad esperada.
6. Existe un **token de anuncio GRIID** emitido por el servidor
   (`credits.issue_ad_token`) y ese token viaja en `custom_data`; si llega
   `user_id`, debe coincidir con la cuenta del token.
7. El token es de un solo uso, tiene TTL corto y está ligado a la cuenta; un
   token robado no sirve desde otra sesión.
8. La cuenta no supera el tope diario; la acreditación se hace en una sola
   transacción y deja rastro en el libro de créditos.

Sin los puntos 2, 4, 5 y 6, el endpoint devuelve error y **no acredita nada**.
El evento JavaScript `rewardedSlotGranted` nunca acredita por sí solo: el
cliente puede mentir.

### Pregunta exacta para Google (antes de programar la ruta)

> Para una unidad **rewarded web** servida con Google Publisher Tag en
> `griid.online`, ¿el callback SSV incluye `user_id` y/o `custom_data` además
> de `transaction_id`, `reward_amount`, `reward_item` y `ad_unit`? Si no los
> incluye, ¿cuál es el mecanismo oficial recomendado para correlacionar el
> callback con una cuenta de usuario propia? ¿Se puede enviar un identificador
> opaco de un solo uso en `custom_data` o en la query de la página?

No se abre la ruta hasta tener respuesta escrita. Si la respuesta es "no hay
correlación web", quedan dos caminos legítimos:

- **Recompensa móvil:** usar el SDK de anuncios en la app Android, donde el SSV
  documenta `user_id`/`custom_data`, y validar en el mismo backend.
- **Sin recompensa por vídeo web:** mantener el recompensado apagado y usar
  AdSense estándar. No se sustituye por un temporizador de cliente.

### Integración con la Wallet existente

- `credits.issue_ad_token(user)` ya emite el token de anuncio.
- `credits.claim_ad_reward(session, user, *, token)` ya cobra una sola vez y
  respeta cuotas.
- `gam_ssv.parse_and_verify` ya verifica firma, frescura y campos.
- Falta **solo** el adaptador que, tras verificar el SSV, llame al cobro con el
  token correlacionado. Ese adaptador no existe todavía porque falta la
  confirmación de Google.

## 3. Android (diseño, no implementado)

- SDK de anuncios con formato rewarded; la app obtiene el token de GRIID antes
  de mostrar el anuncio.
- El SSV se configura en la unidad de AdMob/GAM con la URL HTTPS del backend.
- `user_id` y `custom_data` se envían desde el SDK si la documentación de la
  red lo permite; el backend no confía en el cliente.
- La recompensa se acredita por el callback SSV, no por el callback local.
- La app muestra `Recompensa pendiente` hasta que el servidor confirma; nunca
  suma monedas de forma optimista.
- La app no pide contraseña, cookie ni sesión de Free Fire para ver un anuncio.

## 4. Riesgos de política que hay que respetar

- **No incentivar clics.** El usuario puede recibir una recompensa por ver un
  vídeo, pero no por hacer clic en un anuncio.
- **No usar recompensas para desbloquear contenido de forma engañosa.** Si se
  usa rewarded para una función, el usuario debe entender qué recibe y qué no.
- **No simular un anuncio real.** El modo simulado dice "Anuncio simulado" y
  "No hay proveedor de anuncios conectado".
- **No tráfico artificial.** Nada de refrescos automáticos, granjas de clics,
  bots ni recompensas por clics repetidos.
- **Consentimiento y privacidad.** AdSense/GAM pueden requerir CMP y aviso de
  cookies según la región; es una decisión de cuenta y de cumplimiento.
- **Una sola fuente de verdad.** AdSense y GAM no se mezclan en la misma
  ubicación. El loader de AdSense no se usa como sustituto de una unidad
  rewarded de GAM.

## 5. Fases de implementación

1. **Ahora:** AdSense manual preparado y apagado hasta tener IDs. Recompensado
   apagado. (Este commit.)
2. **Cuenta:** crear bloques, pegar IDs, apagar Auto ads, configurar CMP.
3. **Google:** enviar la pregunta de correlación SSV web y guardar la respuesta.
4. **Si hay correlación web:** implementar endpoint SSV, token de un solo uso,
   idempotencia y pruebas de firma/manipulación.
5. **Si no hay correlación web:** llevar el rewarded a Android o dejar solo
   AdSense estándar. No se inventa una confirmación.

## 6. Pruebas del repositorio

- `backend/tests/test_adsense_integration.py`: loader, CSP, `ads.txt`, páginas
  sensibles sin loader y las cinco ubicaciones nombradas (sin ID no renderizan,
  son independientes y aparecen solo en su página).
- `backend/tests/test_gam_ssv.py`: firma, manipulación, caducidad,
  `transaction_id`, `custom_data` ausente/ajeno, crédito único y libro mayor.
- `backend/tests/test_ad_rewards_verified.py`: contrato HMAC anterior intacto.
- `backend/tests/test_m86_accounts_credits.py`: el modal de créditos dice que
  no hay proveedor de anuncios conectado.

## 7. Fuentes oficiales

- AdSense, bloques manuales:
  `https://support.google.com/adsense/answer/9274025`
- AdSense, políticas de recompensas:
  `https://support.google.com/adsense/answer/7496282`
- GPT rewarded:
  `https://developers.google.com/publisher-tag/samples/display-rewarded-ad`
- GAM rewarded web (incluye SSV):
  `https://support.google.com/admanager/answer/9116812`
- Notas de versión con SSV web (29-oct-2026):
  `https://support.google.com/admanager/answer/16817645`
- SSV móvil (firma y claves):
  `https://developers.google.com/admob/android/ssv`
