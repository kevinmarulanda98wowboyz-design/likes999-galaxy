# SECURITY REVIEW — LIKES 999 GALAXY

Fecha: 2026-10-27. Alcance: el repositorio tal como está en este commit.

> **Alcance explícito.** Esto describe *qué se comprobó*, no una garantía de
> seguridad. Pasar estas comprobaciones no significa que el sistema sea
> seguro frente a todo. Las limitaciones pendientes están al final.

---

## Resumen

| Comprobación | Herramienta | Resultado |
|---|---|---|
| Dependencias vulnerables | `pip-audit -r requirements.txt` | **0 vulnerabilidades conocidas** |
| Análisis estático | `bandit -r app` | **0 high, 0 medium, 1 low** |
| Secretos en el código | patrones + revisión manual | **0 encontrados** |
| Secretos en el APK | revisión de fuentes Kotlin | **0** (clave en runtime, cifrada) |
| Inyección SQL | revisión de acceso a datos | **0** (ORM parametrizado) |
| SSRF | revisión de salidas HTTP | Acotado (ver abajo) |
| Puerta fail-closed | pruebas + verificación manual | **Intacta** |

---

## 1. Dependencias

```
$ pip-audit -r requirements.txt
No known vulnerabilities found
```

Sin dependencias abandonadas detectadas por la herramienta. Esto no cubre
vulnerabilidades aún no publicadas ni el riesgo de una dependencia legítima
comprometida en origen.

## 2. Análisis estático

```
$ bandit -r app
Total lines of code: 6238
Low: 1   Medium: 0   High: 0
```

El único hallazgo:

| ID | Ubicación | Severidad | Evaluación |
|---|---|---|---|
| B311 | `app/providers/simulated.py:25` | Baja | **Intencional.** `random.Random(semilla)` genera un contador determinista para que los tests sean reproducibles. No hay nada de seguridad en juego: no se generan claves ni tokens con él. Las claves usan `secrets` (`app/security.py`). |

## 3. Secretos

Búsqueda de patrones de credenciales en `.py`, `.kt`, `.json`, `.yml`,
`.gradle`, `.properties`:

- **0 coincidencias** fuera de `.venv/` y de los archivos de prueba.
- **No existe `.env`** en el repositorio (correcto).
- `.gitignore` cubre `.env`, `*.env`, `*.db`, `*.jks`, `*.keystore`.
- **No hay keystores ni APK firmados** en el árbol de trabajo; solo el APK de
  depuración en `android/app/build/` y en `dist/`.

Diseño verificado:
- Las claves API se guardan como `HMAC-SHA256(pepper, clave)`. El pepper vive
  solo en el entorno.
- El panel `/admin` usa PBKDF2 (240 000 rondas), independiente del camino de
  claves API.
- `ApiClient.to_dict()` nunca incluye `key_hash`.
- Los payloads de proveedor pasan por `redact()` antes de guardarse.
- La app Android pide la clave en runtime y la guarda cifrada
  (`EncryptedSharedPreferences` + Keystore). **No hay secretos en el APK.**

## 4. Inyección SQL

Todo el acceso usa SQLAlchemy con parámetros vinculados. Se revisaron los
módulos nuevos:

- `app/followers.py` — usa `select(...).where(Follower.uid.like(...))`; el valor
  se vincula como parámetro.
- `app/verification_service.py` — mismas construcciones.
- `app/db.py` — la única SQL textual es `ALTER TABLE ... ADD COLUMN` con DDL
  fijo, sin interpolación de entrada.

**0 puntos de concatenación de SQL con entrada de usuario.**

## 5. SSRF

Salidas HTTP identificadas:

| Archivo | Destino | Controlado por |
|---|---|---|
| `app/profile_source.py:600` | `profile_api_base_url` | **entorno** |
| `app/providers/remote_profile.py:146` | `base_url` del resolutor | **entorno** |
| `app/providers/template.py:235,246` | `base_url` del adaptador | **entorno** |

Ninguna URL de destino proviene de la entrada del usuario. El usuario aporta el
**UID** y la **región**, que se normalizan (solo dígitos; región de una lista).
El UID se interpola en la ruta, así que un UID solo puede contener dígitos por
construcción, lo que impide recorrido de rutas o inyección de URL.

**Riesgo residual:** si un operador configura `LIKES999_PROFILE_API_BASE_URL`
con un valor malicioso, el sistema haría peticiones a ese destino. Es una
decisión de despliegue, no una vulnerabilidad del código. El timeout está
acotado (`profile_api_timeout_seconds`, por defecto 10 s).

## 6. La puerta fail-closed

Verificada tras todos los cambios de esta fase:

```
registro por defecto: ['simulated']
efectos reales: NINGUNO
template no autorizado          -> False
autorizado sin referencia       -> False
autorizado con referencia       -> True
```

`dispatch_allowed` exige **ambas** cosas: `authorized=True` **y** una
`authorization_reference` no vacía. La autorización debe vivir en el backend;
ninguna configuración del cliente Android puede habilitarla.

Las capacidades del gateway **añaden** comprobaciones antes de la puerta y son
fail-closed, así que no pueden abrirla.

## 7. Permisos y configuración

- Arranque en `production` **rechazado** si falta el pepper, las credenciales
  del panel, o si `dry_run=false` con el proveedor `simulated`
  (`Settings.validate_for_environment`).
- `/health` no revela el DSN salvo `LIKES999_EXPOSE_DATABASE_DSN=true`
  (desactivado por defecto).
- Todas las rutas de datos exigen autenticación; sin credenciales → 401; rol
  insuficiente → 403.
- Errores de autenticación deliberadamente vagos («no autorizado»): no
  distinguen clave ausente de clave incorrecta.

## 8. Datos y privacidad

| Dato | ¿Se guarda? | Nota |
|---|---|---|
| Contraseña de Free Fire | **Nunca** | No se pide en ningún camino |
| Cookie / sesión / token | **Nunca** | No se pide ni se almacena |
| UID | Sí | Público en el juego |
| Región declarada | Sí | Lista permitida |
| Consentimiento | Sí | Booleano + fecha |
| Nombre real, correo, teléfono | **No** | No se recogen |
| IP del cliente | Sí, en `like_requests` | Anti-abuso; no en seguidores |

La retirada de consentimiento borra los datos del registro y lo oculta de todos
los listados.

---

## Limitaciones pendientes

1. **No hay pentest externo.** Todo es revisión de código y herramientas
   automáticas.
2. **No hay rate limiting en el gateway HTTP.** Los límites existen a nivel de
   negocio (por UID, IP, global) dentro de `submit_request`, pero no un
   middleware que corte antes de parsear el cuerpo. Un atacante puede enviar
   cuerpos grandes antes de ser rechazado.
3. **SQLite no es para producción con concurrencia.** El prototipo usa SQLite;
   para producción hace falta PostgreSQL (la `database_url` es configurable,
   pero no se ha probado contra él en esta fase).
4. **Sin rotación automática de claves.** Existe revocación manual
   (`POST /api/clients/{id}/revoke`) pero no caducidad.
5. **La IP se toma de `X-Forwarded-For` sin verificar el proxy.** Si el
   servicio no está detrás de un proxy de confianza, un cliente puede falsificar
   su IP para evadir el límite por IP. El límite por UID y el global siguen
   aplicando.
6. **`pip-audit` y `bandit` son una foto del día.** Las dependencias deben
   reauditarse en cada actualización.
7. **No se ha auditado la app Android con herramientas específicas** (p. ej.
   MobSF). Se revisó el código fuente; no se decompiló el APK.

---

## Cómo reproducir las comprobaciones

```bash
cd backend
../.venv/bin/pip install pip-audit bandit
../.venv/bin/pip-audit -r requirements.txt
../.venv/bin/bandit -r app

# secretos (sin imprimir valores)
grep -rInE '(api[_-]?key|secret|password|token)\s*[:=]\s*["'"'"'][^"'"'"']{12,}' \
  --include='*.py' --include='*.kt' --include='*.json' . | grep -v '/.venv/'

# la puerta
../.venv/bin/python -c "
from app import providers as p
from app.providers.template import TemplateLikeProvider
p.reset_registry_for_tests()
print([x.key for x in p.list_providers()])
print(p.dispatch_allowed(TemplateLikeProvider())[0])
"
```
