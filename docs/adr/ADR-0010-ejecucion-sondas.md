# ADR-0010 — Se autoriza ejecutar sondas

Estado: aprobado. Fecha: 2026-12-12. Enmienda: T-58, invariante Turnstile.

## Decisión
1. **Un** guest para medidor se acuña con `meter.py` (no es "serie"; T-58 habla de serie).
2. El token de Turnstile se lee de `cf-turnstile-response`. Leer el valor del DOM
   no es resolver captcha: el navegador ya lo resolvió. No se usan solvers externos.
3. Se ejecuta **un** envío en `mode=probing` por superficie lista.
4. `probing` no cobra. `allow_charge` sigue cerrado hasta evidencia + delta.
5. Ejecutar no requiere autorización del proveedor: se ejecuta su propio cliente.

## Lo que sigue sin hacerse
- Sin solvers de captcha de terceros.
- Sin más de un guest por corrida.
- Sin tocar `guests.db` ni `MAX_GUESTS_PER_ORDER`.

## Enmienda 2026-12-12 — el visitante aporta el captcha
- `POST /api/v1/public/like` acepta el token Turnstile del navegador del
  visitante y lo pasa tal cual al adaptador. El servidor no resuelve captchas.
- El servidor usa **una** cuenta operadora (`LIKESFFX_REFRESH_TOKEN`) como
  fallback; no hay una cuenta operadora por visitante.
- El dedup por UID sigue el ciclo de likesffx (13:00 America/Sao_Paulo), no el
  día UTC.
- `tools/harvest/likesffx_login.py` obtiene el refresh token por Supabase Auth
  con email/contraseña. Si Supabase exige confirmación, la cuenta no sirve hasta
  que el operador confirme el email.

## Enmienda 2026-12-12 — credencial del usuario
- Un usuario registrado puede vincular **su** cuenta de likesffx desde
  `Potenciar cuenta`. El backend canjea email/contraseña una vez y guarda solo
  el refresh token cifrado en `wire_user_creds`; la contraseña no se persiste.
- El cupo se separa por `likesffx:user:<id>`. Así `limite_dia: 1` es un envío
  por usuario y ciclo, no un envío global.
- La cuenta operadora queda como fallback configurable
  (`LIKES999_PUBLIC_LIKE_FALLBACK=operador|denegar`). `cola` no está implementado.
- La rotación del refresh token se persiste en la misma operación, bajo un
  candado por usuario. Dos `401` consecutivos dejan la fila en `needs_relink`.
- Sigue sin haber solvers: cada usuario resuelve su propio Turnstile.
- No se toca `guests.db` ni `MAX_GUESTS_PER_ORDER`; la tabla nueva vive en
  `LIKES999_USER_CREDS_DB`.

## Enmienda 2026-12-12 — Google como fuente del refresh
- El correo de confirmación de Supabase no entrega (`mailer_autoconfirm=false`);
  el camino operativo es una sesión de Google ya abierta en likesffx.
- `POST /api/v1/public/like/link/refresh` valida y guarda el refresh rotado.
  `/like/link/google` acepta un `id_token` (`grant_type=id_token`). La UI
  ofrece Google por redirección y el pegado manual del token.
- El diagnóstico real del proyecto es `external.google=true` pero
  `/auth/v1/authorize?provider=google` responde `missing OAuth secret`. No se
  inventó un cliente ni un secreto; el botón queda deshabilitado y el pegado
  del token sigue disponible.
- El `refresh_token` del hash se borra de la URL antes del canje y nunca se
  registra en logs.
