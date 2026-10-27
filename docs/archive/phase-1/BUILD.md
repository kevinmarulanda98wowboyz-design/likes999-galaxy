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

| Variable | Por defecto | Descripción |
|---|---|---|
| `LIKES999_DATABASE_URL` | `sqlite:///./likes999.db` | DSN de SQLAlchemy |
| `LIKES999_ALLOWED_REGIONS` | `BR,SAC,US,NA` | Allowlist de regiones |
| `LIKES999_PROVIDER` | `simulated` | Adaptador activo |
| `LIKES999_DRY_RUN` | `true` | Fuerza modo simulación |
| `LIKES999_DEDUP_COOLDOWN_SECONDS` | `900` | Cooldown por UID+región |
| `LIKES999_MAX_PER_UID_PER_DAY` | `5` | Límite por UID/24h |
| `LIKES999_MAX_PER_IP_PER_HOUR` | `30` | Límite por IP/hora |
| `LIKES999_MAX_GLOBAL_PER_HOUR` | `200` | Límite global/hora |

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

### Pruebas unitarias Android

```bash
cd android && ./gradlew :app:testDebugUnitTest
# Reporte: app/build/reports/tests/testDebugUnitTest/index.html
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
