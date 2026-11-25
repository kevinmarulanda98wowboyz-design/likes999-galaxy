# Operadores administrativos de GRIID

## Decisión

La cuenta pública de la marca, `oficial@griid.online`, **no es una cuenta de
administración**. Sigue siendo una fila normal de `users` con `is_verified=1` y
sin contraseña. No se crea una sesión falsa para ella.

Las personas que administran GRIID usan una identidad separada en
`admin_operators`. Cuando publican como la marca, el autor visible sigue siendo
`GRIID Oficial` y el operador queda registrado en `platform_audit.operator_id`.

## Bootstrap del primer owner

El mecanismo es un comando explícito; no hay contraseña fija en el código ni en
el repositorio:

```bash
cd backend
python scripts/create_operator.py \
  --username owner \
  --email owner@griid.online \
  --display-name "Owner GRIID" \
  --role owner \
  --generate-password \
  --must-change-password
```

El comando:

1. Comprueba que el usuario y el identificador no existan.
2. Genera una contraseña aleatoria de 32 bytes si se usa `--generate-password`.
3. Guarda únicamente `pbkdf2_sha256$...`, usando `app.security.hash_password`.
4. Imprime la contraseña **una sola vez** para que el operador la guarde.
5. No escribe la contraseña en la base de datos, en el repositorio ni en un
   archivo del frontend.
6. Con `--must-change-password`, el primer login redirige a
   `/admin/password?required=1` y el panel queda bloqueado hasta cambiarla.

Para crear un operador con una contraseña entregada por stdin:

```bash
printf '%s\n' "$PASSWORD" | python scripts/create_operator.py \
  --username editor \
  --role editor \
  --password-stdin
```

No se acepta una contraseña en la línea de comandos, porque quedaría visible en
la lista de procesos.

## Correo

En la fecha de esta implementación **no hay servicio de correo configurado** en
la aplicación ni registros MX/SPF/DMARC para `griid.online`. Por tanto:

- El acceso se hace por **nombre de usuario y contraseña**.
- El campo `email` de un operador es un identificador administrativo, no un
  buzón verificado.
- No se debe presentar ese identificador como un correo funcional hasta que
  exista un proveedor de correo y se verifique el buzón.

## Roles

| Rol | Alcance |
|---|---|
| `owner` | Control total; crea y modifica operadores, publica y audita. |
| `admin` | Administración operativa; no sustituye al owner para gestionar owners. |
| `editor` | Prepara contenido; no publica como la marca por sí solo. |
| `publisher` | Publica y programa contenido aprobado. |
| `viewer` | Consulta; no escribe. |

El endpoint de publicación oficial exige `owner`, `admin` o `publisher`.

## Acceso

- Panel legado: `https://griid.online/admin` (en desarrollo local, la URL que
  corresponda al servidor de desarrollo).
- Login: usuario y contraseña del operador.
- La cookie es `HttpOnly`, `SameSite=Lax` y `Secure` cuando
  `LIKES999_SESSION_COOKIE_SECURE=true`.
- `/admin/operadores` es la pantalla de gestión: crear operadores, cambiar rol,
  activar/desactivar y resetear contraseñas. Solo el rol `owner` entra.
- El login de operador se registra en `platform_audit`.
- `/api/v2/admin/operators` permite gestionar operadores; requiere rol `owner`.
- `POST /api/v2/admin/official/publish` publica como GRIID Oficial y registra
  `operator_id` en la auditoría.

## Cambio de contraseña

El panel ofrece el formulario `/admin/password`. Si la cuenta tiene
`must_change_password`, el login redirige allí y las demás páginas del panel
quedan bloqueadas hasta completar el cambio.

Con una sesión de operador también se puede usar:

```http
POST /api/v2/admin/password
X-CSRF-Token: <token de /api/v2/admin/session>
Content-Type: application/json

{"current_password":"...","new_password":"..."}
```

La contraseña nueva debe tener al menos 16 caracteres. El hash se recalcula y
nunca se guarda el texto plano. Un owner también puede resetear la contraseña de
otro operador con `POST /api/v2/admin/operators/{id}/password`.

## Migración y base existente

La tabla se crea de forma aditiva. En una base que ya existe y no tiene sello de
Alembic, `app.operators.ensure_schema(engine)` crea únicamente
`admin_operators` y añade `platform_audit.operator_id` si falta. No recrea la
base, no borra usuarios y no toca `social_posts`.

La migración versionada es
`backend/alembic/versions/griid2_operators.py` y encadena sobre
`griid2media`.

## Invariantes

- No se modifica ninguna de las publicaciones oficiales existentes IDs 1–6.
- No se publica el video promocional desde este módulo.
- No se crea una sesión de la cuenta oficial.
- No se guarda una contraseña en texto plano.
- No se despliega ni se cambia DNS/Nginx/SSL/VPS desde este repositorio.
