# MISIÓN 22 — Informe de pruebas y plan de despliegue (Blitz Cloud)

Verificado el 2026-10-27 sobre `2b56de3` (rama `release/m22-publication`).
Sin push, sin despliegue, sin conexión a Blitz Cloud. Envío real de likes:
**desactivado** (`dry_run=true`, proveedor `simulated`).

---

## Parte A — Pruebas de la versión candidata

Toda la evidencia se obtuvo ejecutando el comando tal cual.

### A.1 Suite completa

```
cd backend
../.venv/bin/python -m pytest
```

```
837 passed, 1 warning in 99.73s (0:01:39)
```

El warning es de Starlette sobre `httpx` en `TestClient`; preexistente y ajeno a
esta misión. Cero fallos, cero errores.

### A.2 Puerta de seguridad

```
../.venv/bin/python scripts/bandit_gate.py
```

```
OK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.
```

Código de salida **0**. El único hallazgo LOW del código de aplicación es `B311`
en `app/providers/simulated.py` (generador pseudoaleatorio del proveedor
simulado), ya aceptado en misiones anteriores.

### A.3 Verificaciones de privacidad y purga

```
../.venv/bin/python scripts/verify_m13_privacy.py   → RESULTADO: OK
../.venv/bin/python scripts/verify_m14_purge.py     → RESULTADO: OK
```

### A.4 Coherencia del paquete Termux

```
.venv/bin/python scripts/build-termux-package.py
```

```
Paquete: .../dist/LIKES999-termux-portal.zip
SHA-256: 19288c51fd2b015aba958f4004e7d7b5cb767835521eab55a9bbfe73f41617f0
Tamano:  89240 bytes
```

Comparé por SHA-256 cada entrada del ZIP con su origen en el árbol, usando el
propio mapeo del script (`APP_MODULES` + `EXTRA`):

```
modulos: 21 extras: 9
discrepancias: NINGUNA - paquete coherente con el arbol
```

`app/shared_state.py` (nuevo en M21) está incluido en el paquete. El paquete es
coherente con el backend.

### A.5 Arranque real del backend

```
LIKES999_DATABASE_URL="sqlite:///<tmp>/h.db" python -c "TestClient(app).get('/health')"
```

```json
{
  "status": "ok",
  "app": "LIKES 999",
  "version": "0.4.0",
  "provider": "simulated",
  "dry_run": true,
  "database": "<oculto>"
}
```

La aplicación arranca, crea las tablas y responde. `dry_run` sigue en `true`.

### A.6 Lo que NO se ha probado

* El push a GitHub (requiere aprobación).
* Ningún despliegue en Blitz Cloud; el plan de la Parte B es solo eso, un plan.
* PostgreSQL (no hay driver instalado).

---

## Parte B — Plan técnico para Blitz Cloud (sin desplegar)

Blitz Cloud (`blitz.cloud`, operado por BlitzWorks, servidores en la UE) es una
plataforma de hosting que construye un proyecto de GitHub y lo publica con HTTPS.
Datos tomados de su documentación pública el 2026-10-27. **No me he conectado ni
he desplegado nada.**

### B.1 Comando de inicio ASGI

El `Dockerfile` del repositorio ya define el arranque:

```dockerfile
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Como el proyecto tiene `Dockerfile`, Blitz Cloud lo usa tal cual al desplegar
desde GitHub. La aplicación escucha HTTP en un único puerto TCP (**8000**), que es
lo que la plataforma exige.

**Ajuste recomendado (pendiente de aplicar, no aplicado):** ejecutar uvicorn con
`--proxy-headers` y `--forwarded-allow-ips` para que la aplicación lea bien el
esquema y la IP real detrás del proxy TLS de Blitz Cloud:

```
uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
```

Sin esto, la aplicación ve las peticiones como HTTP (no HTTPS) y con la IP del
proxy. Consecuencias, ambas evitables con este ajuste:

* la cabecera HSTS del middleware no se emitiría (solo se emite bajo HTTPS real);
* el rate limit por IP y la deduplicación contarían a todos los clientes bajo la
  misma IP (la del proxy), lo que debilitaría el control antiabuso.

**Riesgo de puerto.** Si Blitz Cloud inyecta una variable `PORT` y espera que la
app escuche ahí, el `8000` fijo no coincidiría. Su documentación dice que
"detecta el puerto", lo que sugiere que respeta el `EXPOSE`/el puerto de la
imagen, pero conviene verificarlo en el asistente antes de publicar. Si hiciera
falta, el `CMD` pasaría a leer `$PORT`.

### B.2 Versión de Python y dependencias

| Elemento | Valor |
| --- | --- |
| Imagen base | `python:3.13-slim` |
| Python | 3.13 (probado con 3.13.15) |
| Dependencias | `backend/requirements.txt` |

`backend/requirements.txt`:

```
fastapi>=0.115
uvicorn[standard]>=0.30
sqlalchemy>=2.0
pydantic>=2.7
httpx>=0.27
python-multipart>=0.0.9
pytest>=8.0
pytest-asyncio>=0.23
anyio>=4.0
```

Nota: `pytest`, `pytest-asyncio` y `anyio` no son necesarios en tiempo de
ejecución; se podrían mover a `requirements-dev.txt` para acortar la imagen, pero
eso es una mejora opcional, no un bloqueo.

### B.3 Variables de entorno necesarias

**Sin revelar secretos.** Los valores se generan con
`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.

Obligatorias (el backend rechaza el arranque en `production` si faltan):

| Variable | Para qué |
| --- | --- |
| `LIKES999_ENV=production` | Activa las comprobaciones de producción |
| `LIKES999_API_KEY_PEPPER` | Pepper HMAC de claves API (≥16 caracteres) |
| `LIKES999_ADMIN_PASSWORD_HASH` | Credenciales del panel (hash, preferido) |
| `LIKES999_SESSION_SECRET` | Firma de cookies de sesión y CSRF (≥32) |
| `LIKES999_SESSION_COOKIE_SECURE=true` | Cookie solo por HTTPS |

Recomendadas:

| Variable | Para qué |
| --- | --- |
| `LIKES999_DRY_RUN=true` | Mantener el envío real desactivado |
| `LIKES999_PROVIDER=simulated` | Único adaptador implementado y revisado |
| `LIKES999_TRUST_FORWARDED_FOR=true` | IP real del cliente tras el proxy (junto con `--proxy-headers`) |
| `LIKES999_ENABLE_API_DOCS=false` | No exponer `/docs` en producción |
| `LIKES999_DATABASE_URL=sqlite:////data/likes999.db` | Ruta persistente (ya en el `Dockerfile`) |
| `LIKES999_PRIVACY_CONTROLLER`, `LIKES999_PRIVACY_CONTACT` | Desbloquean la página de privacidad para uso público |

Los secretos se introducen en la pestaña **Environment** de Blitz Cloud, que los
guarda cifrados (hasta 64 variables por app) y los aplica al reiniciar. **No van
al repositorio.**

### B.4 Persistencia de SQLite y sistema de archivos

* El contenedor de Blitz Cloud descarta su sistema de archivos al reiniciar;
  solo sobreviven las carpetas declaradas como persistentes (las que la imagen
  declara con `VOLUME`, más las que la detección sugiera). El `Dockerfile` ya
  declara `VOLUME ["/data"]`, así que `/data` es la carpeta que debe conservarse,
  y ahí apunta `LIKES999_DATABASE_URL=sqlite:////data/likes999.db`.
* **Compatibilidad:** SQLite funciona en un contenedor con un volumen persistente
  y un solo proceso. El proyecto está preparado para esto: `busy_timeout` y
  `BEGIN IMMEDIATE` ya están configurados, y el estado compartido de M21 vive en
  la misma base. No hace falta Postgres para este despliegue.
* **Advertencia de respaldo (importante).** En el plan gratuito, Blitz Cloud hace
  copia nocturna de las **bases de datos gestionadas**, pero **no** de los
  archivos que guarda la app. Una SQLite en `/data` es un archivo, así que **en el
  plan gratuito no tendría copia automática**. Opciones, en orden de preferencia:
  1. Contratar Pro (7 EUR/mes), que sí copia cada noche los archivos de la app
     (30 noches).
  2. Mantener copias propias con `backend/scripts/backup_db.py` (respaldo en
     caliente, permisos 600/700) y descargarlas.
  3. Usar una base gestionada. **Pero** esto requeriría el driver `psycopg` y una
     migración, que están fuera del alcance de esta misión; el UPSERT de M21 ya es
     compatible, pero no está probado contra Postgres.
* El plan gratuito permite **una** base de datos gestionada, pero nosotros no la
  necesitamos si usamos SQLite.

### B.5 Health check

* La aplicación expone `GET /health` (200 con JSON de estado). Ya está en el
  `Dockerfile`:

  ```
  HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
      CMD python -c "...urlopen('http://127.0.0.1:8000/health').status==200..."
  ```

* Blitz Cloud también tiene su propia comprobación de preparación ("Starting" →
  "Online" cuando la app responde en su puerto). Ambas son compatibles.
* `/health` no expone el DSN (sale como `<oculto>`), como confirma la prueba A.5.

### B.6 HTTPS, cookies y seguridad

* HTTPS es automático en Blitz Cloud: emite y renueva certificados para tu
  dirección y sus subdominios. No hay que configurar nada.
* Con HTTPS real, activar `LIKES999_SESSION_COOKIE_SECURE=true` (obligatorio en
  producción) y, si se quiere, HSTS (`LIKES999_HSTS_MAX_AGE`). **Matiz importante:**
  como el TLS lo termina el proxy de Blitz Cloud, la aplicación solo verá HTTPS
  si uvicorn corre con `--proxy-headers` (ver B.1). Si no, el HSTS del middleware
  no se emitirá; en ese caso el HSTS lo pondría la propia plataforma. La cookie
  `Secure` sí se marca siempre que la variable esté activa, con independencia del
  proxy.
* Cabeceras ya presentes en cada respuesta: `X-Frame-Options`, CSP restrictiva,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy` (M19/M20).
* Dominio propio: es función de **Pro** (7 EUR/mes). En el plan gratuito se usa
  una dirección `<nombre>.blitz.cloud` y un subdominio por app.

### B.7 Comportamiento del plan gratuito ante inactividad

* Una app **sin visitas durante 30 minutos se duerme** y despierta en la
  siguiente visita (~10 segundos). La primera petición tras el reposo es lenta.
* Implicaciones para el portal: aceptable para un portal de tráfico bajo; la
  primera visita tras inactividad tardará unos segundos. No afecta a la
  integridad de los datos (SQLite está en `/data`, que persiste).
* Límites del plan gratuito: 5 apps, 512 MB de memoria reservada compartida,
  10 GB de almacenamiento, 1 base de datos gestionada, 1 build a la vez,
  300 minutos de build al mes. Nuestro backend es una app pequeña (128 MB
  reservados), así que cabe de sobra.

### B.8 Costes reales y renovación

| Plan | Precio | Notas |
| --- | --- | --- |
| Free | **0 EUR**, sin límite de tiempo | Sin tarjeta. 5 apps, 512 MB, 10 GB, 1 BD, copias de BD 7 noches, **sin copia de archivos** |
| Pro | **7 EUR/mes** (70 EUR/año, = 2 meses gratis) | 50 apps, 4 GB, 50 GB, 5 BDs, copias de archivos 30 noches, dominio propio. IVA incluido |
| Power | **19 EUR/mes** (190 EUR/año) | Todo lo de Pro con más margen |

* Prueba de Pro gratis 14 días; solo se añade pago si se decide continuar.
* Plan mensual: cancelable cualquier mes. Plan anual: dura el primer año y luego
  cancelable con un mes de preaviso.
* Si Pro termina y se excede el plan gratuito, todo sigue 14 días y luego se
  pausa lo más nuevo; **nada se borra**.

**Recomendación de coste:** empezar en **Free** para validar, asumiendo que no hay
copia de archivos; pasar a **Pro (7 EUR/mes)** en cuanto los datos importen, por
las copias nocturnas de la SQLite.

### B.9 Pasos previstos del despliegue (a ejecutar solo con aprobación)

1. Crear cuenta gratuita en `blitz.cloud` y reclamar una dirección
   `<nombre>.blitz.cloud`.
2. "Host something new" → "My own code" → conectar GitHub y elegir
   `kevinmarulanda98wowboyz-design/likes999-galaxy` (repo privado).
3. Elegir la rama (`main`) y confirmar que detecta el `Dockerfile` y el puerto
   8000.
4. Rellenar las variables de entorno de B.3 (secretos en la pestaña Environment).
5. Confirmar que `/data` queda como carpeta persistente.
6. Publicar y comprobar `/health` y el portal.
7. Decidir respaldo: Free sin copia automática, o Pro.

Nada de esto se ha ejecutado. No se ha comprado ningún plan ni dominio.

---

## Parte C — Clasificación

**LISTO CON PENDIENTES.**

* La versión acumulada M19–M21 está verificada: 837 tests en verde, bandit rc=0,
  verificaciones M13/M14 OK, paquete Termux coherente.
* El destino es el correcto y es privado.
* No hay secretos reales en el árbol ni en el historial.
* Pendientes: la aprobación del push (obligatoria), decidir el nombre de la rama
  remota, decidir qué hacer con los datos de contacto de terceros en la
  documentación, y decidir si se aplica el ajuste `--proxy-headers` del
  `Dockerfile` antes del despliegue en Blitz Cloud.

Ver el detalle en `docs/MISSION22_RELEASE_AUDIT.md`.
