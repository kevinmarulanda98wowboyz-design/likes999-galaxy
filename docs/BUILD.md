# Compilación, despliegue y firma

## Requisitos

| Herramienta | Versión usada | Notas |
|---|---|---|
| Python | 3.13 | Backend |
| Docker | 29.x | Opcional, para despliegue |
| JDK | 21 (17+ válido) | Android |
| Android SDK | platform 35, build-tools 35.0.0 | Android |
| Gradle | 8.11.1 (vía wrapper) | Android |

## Backend

### Local

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Docker

```bash
docker compose up --build      # API en http://127.0.0.1:8000
```

### Variables de entorno

Copia `.env.example` a `.env` (ignorado por git) y rellena los valores. Ver
`SECURITY.md` para el modelo completo.

| Variable | Por defecto | Descripción |
|---|---|---|
| `LIKES999_ENV` | `dev` | `dev` o `production`. En `production` se exige configuración segura |
| `LIKES999_DATABASE_URL` | `sqlite:///./likes999.db` | DSN de SQLAlchemy |
| `LIKES999_UPLOADS_DIR` | vacío | Directorio físico de media; vacío usa `backend/app/static/uploads`; en VPS `/data/uploads` con UID/GID `10001`. |
| `LIKES999_ALLOWED_REGIONS` | `BR,SAC,US,NA` | Allowlist de regiones |
| `LIKES999_PROVIDER` | `simulated` | Adaptador activo |
| `LIKES999_DRY_RUN` | `true` | Fuerza modo simulación |
| `LIKES999_DEDUP_COOLDOWN_SECONDS` | `900` | Cooldown por UID+región |
| `LIKES999_MAX_PER_UID_PER_DAY` | `5` | Límite por UID/24h |
| `LIKES999_MAX_PER_IP_PER_HOUR` | `30` | Límite por IP/hora |
| `LIKES999_MAX_GLOBAL_PER_HOUR` | `200` | Límite global/hora |
| `LIKES999_PUBLIC_READS_PER_HOUR` | `60` | Lecturas del portal público por IP/hora |
| `LIKES999_PUBLIC_WRITES_PER_HOUR` | `20` | Escrituras del portal público por IP/hora |
| `LIKES999_ADMIN_LOGIN_ATTEMPTS_PER_HOUR` | `20` | Intentos de login del panel por IP/hora (0 desactiva) |
| `LIKES999_PUBLIC_RETENTION_DAYS` | `30` | Días que se conserva la fila de auditoría de una solicitud retirada |
| `LIKES999_TRUST_FORWARDED_FOR` | `false` | Confiar en `X-Forwarded-For` para la IP del cliente (solo tras un proxy propio) |
| `LIKES999_ENABLE_API_DOCS` | según entorno | Servir `/docs`, `/redoc` y `/openapi.json` (off en producción) |
| `LIKES999_SESSION_TTL` | `3600` | Duración de la sesión del panel, en segundos |
| `LIKES999_SESSION_COOKIE_SECURE` | on fuera de dev | Flag `Secure` de la cookie de sesión |

**Obligatorias en `production`** (el arranque se rechaza si faltan):

| Variable | Descripción |
|---|---|
| `LIKES999_API_KEY_PEPPER` | Pepper del HMAC de las claves API. Mínimo 16 caracteres |
| `LIKES999_ADMIN_PASSWORD_HASH` | Hash PBKDF2 de la contraseña del panel (preferido) |
| `LIKES999_ADMIN_PASSWORD` | Alternativa en claro (solo desarrollo) |
| `LIKES999_SESSION_SECRET` | Firma las cookies de sesión del panel y los CSRF. Mínimo 32 caracteres |
| `LIKES999_BOOTSTRAP_API_KEY` | Opcional: clave API inicial, formato `k999_<prefijo>_<secreto>` |

Genera el hash del panel así:

```bash
cd backend && python -c "from app.security import hash_password; print(hash_password('TU_PASSWORD'))"
```

> `LIKES999_DRY_RUN=true` es el valor seguro y por defecto. Cambiarlo solo tiene
> efecto si además existe un adaptador de proveedor real y revisado.

## Android

### Compilar el APK de depuración

```bash
cd android
export JAVA_HOME=/ruta/al/jdk
export ANDROID_HOME=/ruta/al/android-sdk
./gradlew :app:assembleDebug
# Salida: app/build/outputs/apk/debug/app-debug.apk
```

### Instalar en un dispositivo/emulador

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

La app apunta por defecto a `http://10.0.2.2:8000` (host visto desde el emulador
de Android). En un dispositivo físico, cambia la URL en la pantalla principal a
la IP de tu backend.

### Configurar la clave API en la app

El APK **no incluye** ninguna clave. Al abrir la app:

1. En la tarjeta "Clave de API", pega la clave del backend
   (`k999_<prefijo>_<secreto>`), creada con `POST /api/clients` o la de arranque.
2. Pulsa guardar. La clave se cifra con `EncryptedSharedPreferences` (clave
   maestra en el Android Keystore) y no se vuelve a mostrar completa.
3. Mientras no haya clave válida, la app bloquea el envío antes de tocar la red.

Si el backend responde `401`, la app muestra que la clave falta o es inválida.
Si responde `403`, muestra que el rol no permite la operación.

### Pruebas unitarias Android

```bash
cd android && ./gradlew :app:testDebugUnitTest
# Reporte: app/build/reports/tests/testDebugUnitTest/index.html
# 29 pruebas (ApiKeyHandlingTest, ApiAuthHttpTest, LikesRepositoryTest)
```

## Firma de la versión de lanzamiento (procedimiento seguro)

El repositorio **no incluye** keystore ni contraseñas. Para firmar un release:

1. Genera un keystore fuera del repositorio (nunca lo subas a git):

   ```bash
   keytool -genkeypair -v \
     -keystore ~/kevin999-release.jks \
     -alias kevin999 \
     -keyalg RSA -keysize 4096 -validity 10000
   ```

2. Guarda las credenciales en variables de entorno o en un gestor de secretos,
   no en el código:

   ```bash
   export KEVIN999_STORE_FILE="$HOME/kevin999-release.jks"
   export KEVIN999_STORE_PASSWORD='...'
   export KEVIN999_KEY_ALIAS='kevin999'
   export KEVIN999_KEY_PASSWORD='...'
   ```

3. Añade un `signingConfigs` que lea esas variables (no lo dejamos cableado en
   el repo a propósito) y compila:

   ```bash
   ./gradlew :app:assembleRelease
   ```

4. Verifica la firma:

   ```bash
   apksigner verify --print-certs app/build/outputs/apk/release/app-release.apk
   ```

> El `.gitignore` ya excluye `*.jks`, `*.keystore` y `*.apk`.
