# MISIÓN 17 — Prueba física segura del portal en un Redmi (Android 16, solo datos móviles)

**Proyecto:** LIKES 999 GALAXY (backend 0.4.0)
**Fecha:** 2026-10-28
**Commit base verificado:** `4896c31` (M16)
**Estado del envío real:** **bloqueado** (único proveedor `simulated`, `dry_run` forzado)

> Este documento entrega **una** cosa: una vía **segura, reproducible y verificada**
> para abrir el **portal público** en el navegador de un Redmi que tiene
> **Internet únicamente por datos móviles**, **sin publicar** el proyecto, **sin
> exponer** el panel de administración y **sin túneles públicos**.
>
> Yo (el agente) **no** he ejecutado la prueba física: el dispositivo no está
> disponible en este entorno. Lo que sí he hecho, y queda demostrado aquí, es
> construir y **verificar en este entorno** el software exacto que el teléfono
> ejecutará, en las condiciones que el teléfono impone.

---

## 1. El bloqueo real y por qué M16 no aplica

M16 dejó el portal accesible desde la **red local (LAN)**: el servidor se ata a la
LAN y el teléfono entra por `http://<ip-del-ordenador>:8000`. Eso funciona **solo
si el ordenador y el teléfono comparten la misma red**.

En este caso **no la comparten**. El Redmi usa **exclusivamente datos móviles**,
de modo que:

* no hay ninguna IP de LAN que el teléfono pueda alcanzar;
* el ordenador remoto donde vive el proyecto **no es alcanzable** desde esa red
  móvil sin abrir un puerto público o un túnel, y ambas cosas están **prohibidas**
  por las restricciones de la misión.

**Conclusión de Fase A/B:** la vía de M16 queda descartada por física de red, no
por un fallo de configuración. La única forma de que el teléfono vea el portal
sin publicar nada es **ejecutar el portal en el propio teléfono**.

Eso plantea la pregunta decisiva de esta misión: **¿puede el stack correr en un
Android real?** La respuesta se decide por las dependencias **nativas**.

---

## 2. Hallazgo decisivo: qué depende de binarios nativos

### 2.1 Evidencia: ruedas publicadas en PyPI (consultado hoy)

Consulté el índice de PyPI y enumeré las etiquetas de plataforma de cada rueda:

| Paquete | Versión | Ruedas | ¿Rueda `android`? | Etiquetas nativas que publica |
| --- | --- | --- | --- | --- |
| `pydantic-core` | 2.50.1 | 137 | **NINGUNA** | `manylinux` (glibc), `musllinux` (musl), `macosx`, `win*`, `pyemscripten_wasm32` |
| `sqlalchemy` | 2.1.6 | — | no aplica | además de nativas, publica **`py3-none-any`** (Python puro) |
| `uvloop` | 0.23.0 | — | **NINGUNA** | `manylinux`, `musllinux` |
| `httptools` | 0.9.0 | — | **NINGUNA** | `manylinux`, `musllinux` |

**El dato que decide todo:** Android **no usa glibc ni musl, usa Bionic**. No
existe ninguna rueda con etiqueta `android`, y las ruedas `manylinux`/`musllinux`
**no son instalables** en Bionic. `pip` en Android, por tanto, **no puede
instalar `pydantic-core` desde una rueda**: tendría que **compilarlo desde el
código fuente** (Rust + toolchain), algo pesado y frágil en un teléfono.

Esto descarta el **stack completo** (`app.main`) en el teléfono sin una
compilación nativa seria.

### 2.2 El hallazgo que salva la misión: el portal no necesita lo nativo

Medí la **clausura de importación real** del portal público, ejecutándolo y
registrando qué módulos carga Python:

```
20 módulos de `app`, y CERO de fastapi / pydantic / pydantic_core / starlette.
```

Lo verifiqué en un **entorno limpio con solo SQLAlchemy instalado** (sin FastAPI,
sin pydantic):

```
OK   app.config      OK   app.public_portal   OK   app.ratelimit
OK   app.db          OK   app.views           OK   app.html
OK   app.domain      OK   app.service
OK   app.validation  OK   app.providers
OK   app.sessions
```

Y ejecuté el **flujo funcional completo** en ese entorno mínimo (registro,
consulta por token, aislamiento, retirada con borrado, rechazo sin
consentimiento): todo correcto. Detalle en §4.

**Por qué funciona:** el portal usa **SQLAlchemy**, que publica una rueda
**Python pura** (`py3-none-any`) y cuyas extensiones C son **opcionales**
(SQLAlchemy cae a implementaciones Python si no están). Verificado: en el entorno
de prueba, `sqlalchemy.engine.util` cargó desde **Python**, no desde C.

**Conclusión de viabilidad:** el portal **sí** puede correr en un Redmi con
Termux, **instalando una sola dependencia pura**. El panel de administración y la
API de datos quedan **fuera** — lo cual es exactamente lo que la misión pide: no
exponer el panel.

---

## 3. Diseño de la prueba: el paquete mínimo

Creé un runner HTTP que:

* usa **`http.server` de la biblioteca estándar** (cero dependencias nuevas);
* llama a los **módulos reales** del proyecto para todo lo que importa:
  validación de UID y región, consentimiento, creación y *hash* del token,
  aislamiento de consultas, retirada y borrado, honestidad del proveedor y las
  plantillas de página;
* **reimplementa solo el cableado HTTP** (pedido/respuesta), no la lógica;
* registra **exclusivamente las rutas públicas**. Las rutas `/admin`, `/api`,
  `/docs`, `/redoc` y `/openapi.json` **no existen** en este proceso: no están
  bloqueadas, **no están registradas**.

### 3.1 Garantías de seguridad (impuestas, no prometidas)

| Garantía | Cómo se impone |
| --- | --- |
| Sin envío real | Fuerza `LIKES999_DRY_RUN=true` (sobrescribe el entorno) |
| Sin proveedor real | Fuerza `LIKES999_PROVIDER=simulated` |
| Sin panel | Las rutas de admin/API/docs no se registran (404) |
| Sin secretos | No se leen ni se ponen credenciales de admin |
| Solo loopback por defecto | Ata `127.0.0.1`; rechaza otro host salvo `--allow-lan` |
| Base desechable | SQLite en `/tmp`, creada vacía |
| Sin PII en registros | El log no incluye UID, token ni cuerpo |
| Límites aplicados | Reutiliza los límites públicos reales del proyecto |

### 3.2 Archivos producidos

| Archivo | Rol |
| --- | --- |
| `backend/scripts/portal_server.py` | Runner HTTP mínimo (biblioteca estándar) |
| `scripts/build-termux-package.py` | Empaquetador reproducible (22 archivos, lista explícita) |
| `packaging/termux/README.txt` | Instrucciones para el teléfono (Termux) |
| `backend/tests/test_m17_termux_package.py` | 19 pruebas automatizadas del runner y del paquete |
| `dist/LIKES999-termux-portal.zip` | Paquete listo para el teléfono |

---

## 4. Pruebas ejecutadas y evidencia

### 4.1 Entorno mínimo que simula el teléfono

Creé un *virtualenv* **sin FastAPI ni pydantic**, con **solo SQLAlchemy**:

```
SQLAlchemy 2.1.6        (única dependencia)
fastapi -> ModuleNotFoundError   (ausente a propósito)
```

En ese entorno, el **flujo completo del portal** pasó:

| Paso | Resultado |
| --- | --- |
| Registro con consentimiento | OK, `token_len=43`, estado `no_disponible` |
| Consulta por token | OK, coincide con la fila creada |
| Aislamiento entre dos participantes | OK, tokens y filas distintos |
| Retirada | OK, token deja de ser visible |
| Borrado tras retirada | OK, `uid`/`region`/`ip` vacíos, estado `deleted` |
| Rechazo sin consentimiento | OK, código `consentimiento_requerido` |

### 4.2 Paquete extraído y ejecutado de forma autónoma

Extraje el ZIP en un directorio limpio, **fuera del repositorio**, y lo ejecuté
con el entorno mínimo:

| Ruta | Resultado |
| --- | --- |
| `/`, `/portal`, `/privacidad`, `/health`, `/portal/consulta` | **200** |
| `/admin`, `/admin/login`, `/api/requests`, `/api/followers`, `/docs`, `/openapi.json` | **404** |
| `POST /portal/solicitud` (con consentimiento) | 200, token de 43 caracteres |
| `POST /portal/consulta` (token propio) | 200 |
| `POST /portal/consulta` (token ajeno) | 404 |
| `POST /portal/retirar` | 200 |
| `POST /portal/consulta` (tras retirar) | 404 |
| `/health` | `dry_run: true`, `provider: simulated`, `database: <oculto>` |

### 4.3 Pruebas automatizadas

`backend/tests/test_m17_termux_package.py` — **19 pruebas**, todas en verde.
Arrancan el runner como **subproceso real** y lo manejan por **HTTP real** (sin
mocks). Cubren: superficie pública, ausencia de rutas privilegiadas, flujo
completo, aislamiento, consentimiento, honestidad del proveedor, **forzado del
modo seguro aunque el entorno diga lo contrario**, rechazo de host no loopback y
**contenido del paquete** (sin admin, sin `.db`, sin `.env`, sin `.pyc`).

### 4.4 Suite completa y auditoría

| Comprobación | Resultado |
| --- | --- |
| Suite completa | **775 pruebas pasan** (756 de M16 + 19 nuevas) |
| Puerta bandit del proyecto (`backend/app`) | **OK**, 0 medio/alto |
| Bandit sobre el runner nuevo | **0 hallazgos** |
| Contenido del paquete | 22 archivos, sin `__pycache__` |

### 4.5 Defectos reales encontrados y corregidos durante la misión

| ID | Defecto | Corrección |
| --- | --- | --- |
| F-M17-1 | El banner se imprimía **62 veces** por concatenación implícita de literales junto a `"=" * 62` | Construcción explícita con `+` y constante `sep` |
| F-M17-2 | La comprobación de rechazo por `dry_run=false` era **inalcanzable** (el runner lo fuerza) | Se conserva el forzado (garantía más fuerte); la prueba verifica el forzado real |
| F-M17-3 | `0.0.0.0` introducía 2 hallazgos bandit MEDIUM | Constante `ALL_INTERFACES` con `# nosec B104` y motivo explícito |

---

## 5. Procedimiento físico para el Redmi (a ejecutar por el operador)

> Estos pasos **no** los he ejecutado yo. Quedan como **pendientes de
> confirmación humana**. Son la parte que requiere el teléfono.

### 5.1 Requisitos

* Redmi con **Android 16** y **Termux** instalado desde **F-Droid** (no Play Store).
* Internet **solo por datos móviles**: suficiente. Solo se usa **una vez** para
  instalar Python y SQLAlchemy. Después, el servidor **no necesita red**.
* No requiere *root*.

### 5.2 Instalación (en Termux)

```bash
pkg update -y && pkg install -y python
pip install --only-binary :all: "sqlalchemy==2.1.6"
```

`--only-binary :all:` obliga a usar la **rueda pura**; si algo intentara compilar,
falla rápido en vez de lanzar una compilación larga.

### 5.3 Ejecución

Descomprimir `LIKES999-termux-portal.zip` en Termux y:

```bash
cd ~/likes999-termux-portal
python portal_server.py --port 8000
```

Abrir en el navegador del teléfono: **`http://127.0.0.1:8000/`**

### 5.4 Qué comprobar (y qué NO esperar)

| Comprobación | Esperado |
| --- | --- |
| Portada, `/portal`, `/privacidad` | Cargan (200) |
| `/admin`, `/api`, `/docs` | **No existen** (404) |
| Registrar una solicitud de prueba | Devuelve un **token** de seguimiento |
| Consultar el token | Muestra el estado |
| ¿Likes enviados? | **Ninguno.** El portal dirá **"sin confirmación / no disponible"** |

### 5.5 Detener y limpiar

```bash
# Ctrl+C para detener el servidor, luego:
rm -f /tmp/likes999-termux.db /tmp/likes999-termux.db-wal /tmp/likes999-termux.db-shm
rm -rf ~/likes999-termux-portal
```

---

## 6. Limitaciones y riesgos

1. **No se envía ningún like.** El proveedor real no existe; el portal lo dice con
   honestidad. Esta prueba valida **software**, no entrega.
2. **Termux, no APK.** No se compila APK en esta misión: el camino verificable es
   el portal en el navegador, y el teléfono no comparte red con el ordenador.
3. **El teléfono no está aquí.** Los pasos de §5 los confirma una persona. La
   parte de software está verificada en este entorno con las **mismas**
   condiciones (solo SQLAlchemy, sin nativas).
4. **SQLAlchemy puro es más lento** que con extensiones C. Para un portal de
   prueba en un teléfono es irrelevante.
5. **Bionic no acepta ruedas glibc/musl.** Cualquier intento futuro de correr el
   **stack completo** en Android exige compilar `pydantic-core` (Rust), que queda
   **fuera de alcance** y no se intentó.

---

## 7. Integridad (SHA-256)

Artefactos de esta misión:

```
fe8a2b0e737a21bc6d21547ac54f4470ebac3e3f5485b71b725e9c9806b3eb74  backend/scripts/portal_server.py
77749d314f0b813390efe2f31b8ab389cc51c2b81c78306ae1e29e4cce79b7c0  scripts/build-termux-package.py
479a048997f0c4f0580e71ca1e5636f068c0d9e5c2c0df46ef15ce02e9caf31b  packaging/termux/README.txt
f43c2c046eae5ddbb594f10b0fe20b491c303e9669f38dec7524e20082b85b49  backend/tests/test_m17_termux_package.py
ba63afe675562f2247f99caa5bab8512505412c579ac3b9d6046c2bab4428c77  dist/LIKES999-termux-portal.zip
```

El paquete contiene 22 archivos y su construcción es **reproducible**
(timestamps fijos, lista ordenada y explícita).

---

## 8. Criterios de aceptación

| # | Criterio | Estado |
| --- | --- | --- |
| 1 | Código fuente completo y reproducible | **Sí** (§3.2, §7) |
| 2 | El backend arranca correctamente | **Sí** (775 pruebas) |
| 3 | Las solicitudes por UID se validan | **Sí** (pruebas M17) |
| 4 | Los proveedores están separados por adaptadores | **Sí** (sin cambios; sigue igual) |
| 5 | Las pruebas simuladas pasan | **Sí** (19 nuevas) |
| 6 | Resultados reales vs. no confirmados | **Sí** (el portal marca "sin confirmación") |
| 7 | Regiones, límites y dependencias documentadas | **Sí** (§2, §6) |
| 8 | La aplicación se instala y funciona en un dispositivo | **Pendiente humano** (§5) |
| 9 | Prueba real consentida con antes/después | **No aplica**: no hay proveedor autorizado |
| 10 | Si no hay proveedor viable, informar con evidencia | **Sí** (este documento) |

---

## 9. Recomendación del siguiente paso

**Ejecutar §5 en el Redmi** y devolver la evidencia (capturas de las páginas
públicas, el 404 de `/admin`, y el token de una solicitud de prueba). Con eso, el
criterio 8 queda cerrado.

En paralelo, y solo si se quiere el **stack completo** en Android, la decisión
técnica honesta es: **no** perseguir la compilación de `pydantic-core` en el
teléfono. El portal mínimo ya cubre la prueba física segura que la misión pedía.

---

*Informe generado por el agente (OpenHands) en el marco del proyecto LIKES 999
GALAXY. Los datos de PyPI se consultaron el 2026-10-28. Todas las UIDs e IPs
usadas en las pruebas son sintéticas.*
