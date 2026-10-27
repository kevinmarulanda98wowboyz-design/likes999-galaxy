# SECURITY.md — LIKES 999

Este documento describe el modelo de seguridad del sistema, cómo configurar
secretos sin filtrarlos y qué queda pendiente antes de exponer el backend a
Internet.

## 1. Principios

1. **La app Android nunca contiene secretos.** No hay claves API, tokens ni
   credenciales compiladas en el APK. La clave del backend la introduce el
   operador en tiempo de ejecución y se guarda cifrada en el dispositivo.
2. **Nada de contraseñas de Free Fire.** El sistema solo acepta un UID (dato
   público), la región y metadatos de la operación. No se piden ni se almacenan
   credenciales de cuentas de jugador.
3. **El envío real está desactivado.** Mientras el único proveedor sea
   `simulated`, el backend no contacta con ningún servicio externo. Ver
   `docs/RESEARCH.md`.
4. **Un reporte del proveedor no es una entrega.** Solo una lectura
   independiente del contador produce el estado `confirmado`.
5. **Las claves de proveedor viven en el backend**, nunca en el cliente.

## 2. Autenticación

Todas las rutas de datos exigen credenciales. No hay endpoints de datos
anónimos.

| Superficie | Método | Cabecera / credencial |
|---|---|---|
| API (`/api/*`) | Clave API | `X-API-Key: k999_...` o `Authorization: Bearer k999_...` |
| Panel (`/admin`) | HTTP Basic | Usuario + contraseña del panel |
| `/health` | Público | Solo estado; el DSN está oculto salvo `LIKES999_EXPOSE_DATABASE_DSN=true` |

Sin credenciales válidas, la respuesta es `401`. Con credenciales válidas pero
rol insuficiente, `403`.

### Cómo se almacenan las claves API

- El backend genera claves con el formato `k999_<prefijo>_<secreto>`.
- **Nunca se guarda la clave en claro.** Se guarda `HMAC-SHA256(pepper, clave)`
  en la columna `key_hash`. Un volcado de la base de datos no permite
  reconstruir la clave.
- El `pepper` es `LIKES999_API_KEY_PEPPER`, obligatorio en producción.
- La clave en claro se muestra **una sola vez**, al crearla.
- La verificación es en tiempo constante (`hmac.compare_digest`).

### Contraseña del panel

- Se guarda como `pbkdf2_sha256$<iteraciones>$<salt>$<hash>`.
- Genera el hash así:
  ```bash
  cd backend
  python -c "from app.security import hash_password; print(hash_password('TU_PASSWORD'))"
  ```
- Prefiere `LIKES999_ADMIN_PASSWORD_HASH` sobre `LIKES999_ADMIN_PASSWORD`.

## 3. Autorización por roles

Cada cliente API tiene un rol. Los roles se ordenan de menor a mayor privilegio:

| Rol | Puede |
|---|---|
| `viewer` | Leer historial y métricas |
| `operator` | Lo anterior + crear solicitudes |
| `admin` | Lo anterior + gestionar clientes (crear, revocar, rotar) |

La comprobación se hace con dependencias de FastAPI por endpoint. Un `viewer`
que intente crear una solicitud recibe `403`.

## 4. Configuración de secretos

### Regla de oro

**Los secretos nunca entran al repositorio.** El `.gitignore` ya excluye
`.env`, `*.env`, `secrets/`, `*.pem`, `*.key`, `*.jks` y `*.keystore`.

### Procedimiento local

```bash
cp .env.example .env      # .env esta ignorado por git
chmod 600 .env            # solo tu usuario puede leerlo
# edita .env con valores reales
```

Para generar valores fuertes:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Verifica en cualquier momento que `.env` no está en el control de versiones:

```bash
git check-ignore -v .env    # debe imprimir la regla que lo ignora
git ls-files | grep -i env  # no debe listar .env
```

### Procedimiento con Docker

`docker-compose.yml` no tiene valores por defecto para los secretos: si
`LIKES999_API_KEY_PEPPER` no está definido, `docker compose config` falla.
Pásalos por el entorno o por un archivo `.env` junto al compose (también
ignorado por git):

```bash
export LIKES999_API_KEY_PEPPER="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
export LIKES999_ADMIN_PASSWORD_HASH='pbkdf2_sha256$...'
docker compose up --build
```

### Procedimiento en producción real

1. Usa el gestor de secretos de tu plataforma (AWS Secrets Manager, GCP Secret
   Manager, Vault, Kubernetes Secrets, etc.). No pases secretos por la línea de
   comandos: quedan en el historial y en la lista de procesos.
2. Inyecta los valores como variables de entorno en el proceso.
3. Rota el `pepper` y las claves API de forma periódica.
4. Nunca reutilices el `pepper` entre entornos (dev, staging, producción).

## 5. Rechazo de arranque inseguro

Con `LIKES999_ENV=production`, el arranque **falla** si:

- falta `LIKES999_API_KEY_PEPPER` o tiene menos de 16 caracteres;
- no hay ni `LIKES999_ADMIN_PASSWORD_HASH` ni `LIKES999_ADMIN_PASSWORD`;
- `LIKES999_DRY_RUN=false` mientras el proveedor sea `simulated`.

Comprobado con Docker: el contenedor sale con código 3 y un mensaje explícito.

## 6. Registro y errores

- El interceptor HTTP de Android usa nivel `BASIC` como máximo: registra método
  y URL, **nunca cabeceras ni cuerpos**, así que la clave API no se imprime.
- Los mensajes de error de autenticación son estáticos y no repiten la
  credencial enviada.
- Los payloads de proveedor se redactan antes de persistirse.
- El campo `actor` de cada solicitud registra qué cliente hizo la operación,
  para auditoría.

## 7. Riesgos abiertos

Ver `docs/LIMITATIONS.md` para la lista completa y actualizada. Resumen:

| Riesgo | Nivel | Estado |
|---|---|---|
| Exponer el backend a Internet | Alto | Mitigado en parte por auth; **no publicar** mientras haya riesgos críticos |
| Fuga de secretos por el repositorio | Alto | Mitigado: `.gitignore` + `.env.example` sin valores |
| Uso del sistema para spam | Medio | Límites por UID/IP/global + cooldown + auditoría |
| Límites no distribuidos | Medio | Pendiente: mover a Redis si hay varias instancias |
| SQLite bajo concurrencia | Bajo | Aceptable en prototipo; migrar a Postgres |

## 8. Lo que este proyecto no hace

- No implementa evasión de autenticación, CAPTCHA ni controles antiabuso.
- No usa cuentas de invitado ni granjas de bots.
- No almacena credenciales de terceros ni tokens robados.
- No publica ni vende datos de jugadores.
