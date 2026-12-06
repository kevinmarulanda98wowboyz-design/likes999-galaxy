# Voluntarios — ceder la sesión de un invitado

Guía para el operador y plantilla de mensaje para el grupo. **Nada de esto está
autorizado por Garena**: es una tolerancia observada, no un permiso. Si Garena
cambia de criterio, el pool se para; no se discute con soporte ni se evade un
bloqueo.

## Qué cede el voluntario (y qué no)

| Cede | No cede |
| --- | --- |
| El **token de invitado** que el juego crea solo (openId + access/refresh). | Su contraseña, su correo o su cuenta de Facebook/Google. |
| El permiso de que ese invitado **dé likes** a UIDs que se le indiquen. | Cambiar la contraseña, el correo, la región o el nombre de la cuenta. |
| Nada más: no se lee su perfil social ni se publica en su nombre. | Su cuenta principal: si el invitado no es su cuenta de siempre, mejor. |

El token se guarda **cifrado** (`GUEST_TOKEN_KEY`, AES-GCM). La referencia de
login (`login_ref`) también se cifra y en toda salida solo se informa
`login_ref: si/no`, nunca su valor.

## Cómo se revoca

1. El voluntario **cierra sesión** del invitado en el juego (Ajustes → Cerrar
   sesión) y lo dice en el grupo.
2. El operador marca la fila: `state='revocada'` (`store.mark_revoked`).

`revocada` **no** es `quemada`: no cuenta como viva, no es reclamable, no la
borra `purge_burned` y `pool_health` la informa aparte (`revocadas`). El
voluntario no pierde nada y puede volver cuando quiera con un invitado nuevo.

Si el voluntario no avisa y el token deja de servir, el worker lo marca
`quemada` por credenciales (401/403). Un 4xx de negocio ya **no** quema la
cuenta (T-40): se libera y se informa `guest:rechazo`.

## Reciprocidad (el incentivo honesto)

El voluntario recibe, a cambio, likes para su cuenta con los créditos que
GRIID le acredite por su participación. No se promete "likes infinitos" ni
"prioridad": se promete lo que el pool pueda sostener, y `pool.autonomia()`
dice cuántos días aguanta el ritmo actual. Si el pool no llega, se dice.

## Plantilla de mensaje para el grupo

> **¿Nos prestas un invitado? (5 minutos, reversible)**
>
> Estamos midiendo cuántos likes puede dar una cuenta de invitado de Free Fire.
> Necesitamos que crees un **invitado nuevo** (Ajustes → Cerrar sesión → entrar
> sin vincular) y nos pases solo el token que genera el juego. No pedimos
> contraseña, ni correo, ni acceso a tu cuenta principal.
>
> - Solo se usará ese invitado para **dar likes** a UIDs que te diremos.
> - No cambiamos contraseña, correo, región ni nombre.
> - Cuando quieras salir: cierra sesión del invitado y avísanos. Lo marcamos
>   como **revocado** y no se vuelve a usar.
> - A cambio, te acreditamos créditos GRIID para likes en tu cuenta, al ritmo
>   que el pool pueda sostener (te decimos cuántos antes de empezar).
>
> No hay ningún acuerdo con Garena: es una prueba de tolerancia. Si Garena
> bloquea el método, paramos y te lo contamos.

## Qué NO se hace

* No se crean cuentas en serie desde un script ni se automatiza el registro.
* No se piden credenciales de la cuenta principal.
* No se cambia la región del invitado para "hacerlo servir".
* No se oculta al voluntario que el método puede dejar de funcionar.
