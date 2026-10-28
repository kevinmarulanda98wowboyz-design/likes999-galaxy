# MISIÓN 18 — Kit completo de prueba física para Redmi (Termux + navegador)

**Proyecto:** LIKES 999 GALAXY (backend 0.4.0)
**Fecha:** 2026-10-28
**Commit base:** `9188fc3` (M17)
**Estado del envío real:** **bloqueado** (`dry_run` forzado, proveedor `simulated`)

> Esta misión empaqueta, en un ZIP descargable, todo lo necesario para instalar,
> arrancar, usar, verificar y detener el portal **en el propio teléfono**, usando
> solo Termux y el navegador del Redmi, sin PC y con datos móviles.
>
> Yo (el agente) **no** he ejecutado la prueba física: el dispositivo no está
> aquí. He construido y **verificado en este entorno** el kit exacto que el
> teléfono ejecutará, en un entorno que simula sus condiciones (solo SQLAlchemy,
> sin dependencias nativas).

---

## 1. Qué se entrega

Un ZIP real y descargable: **`LIKES999-termux-portal.zip`**

| Dato | Valor |
| --- | --- |
| Nombre | `LIKES999-termux-portal.zip` |
| Tamaño | 84 540 bytes |
| Archivos | 30 |
| SHA-256 | `f29e9c6394f3a174ae3b0a084b50d80d22c3386f5c46cd6ae5047b220f6392cb` |
| Descarga | Página de descargas del entorno (ver §6) |

### 1.1 Contenido (30 archivos)

**Lógica real del proyecto (21 módulos `app/`, reutilizados sin cambios):**

```
app/__init__.py            app/db.py                  app/privacy.py
app/config.py              app/domain.py              app/ratelimit.py
app/html.py                app/service.py             app/validation.py
app/public_portal.py       app/views.py
app/providers/__init__.py  app/providers/base.py      app/providers/gateway.py
app/providers/capabilities.py  app/providers/profile.py
app/providers/region_map.py    app/providers/remote_profile.py
app/providers/simulated.py     app/providers/template.py
```

**Servidor y scripts del kit (8):**

```
portal_server.py      servidor HTTP minimo (biblioteca estandar)
portal_selftest.py    pruebas funcionales por HTTP real (biblioteca estandar)
install.sh            instala Python + SQLAlchemy (rueda pura)
start.sh              arranca el portal en 127.0.0.1:8000
status.sh             comprueba estado y que /admin,/api,/docs dan 404
selftest.sh           arranca un servidor temporal y corre las pruebas
stop.sh               detiene SOLO el proceso del portal
cleanup.sh            borra la base de datos y el registro de prueba
```

**Documentación y manifiesto (2):**

```
README.txt            guia en espanol, paso a paso, para copiar y pegar
MANIFEST.txt          SHA-256 de cada archivo, generado de los bytes enviados
```

Todos los `.sh` van con permiso de ejecución (0755) dentro del ZIP.

---

## 2. Interfaz del portal (móvil, sin CDN)

La interfaz es la del proyecto (marca **LIKES 999 GALAXY**, tema oscuro), con
mejoras de esta misión:

* **Aviso visible permanente** en todas las páginas públicas:
  *«Modo de prueba: no se envían likes reales. No hay ningún proveedor
  autorizado.»* (barra destacada, legible en móvil).
* **Estado honesto del proveedor** en el portal: *«No disponible; no hay
  proveedor autorizado.»*
* **Formulario** de registro con UID, región y **consentimiento explícito**.
* **Pantalla de confirmación** con el **token de seguimiento** (43 caracteres,
  se muestra una sola vez).
* **Consulta** por token, **retirada** de consentimiento con borrado.
* Mensajes claros de error/éxito y **diseño adaptable** (botones grandes,
  tipografía legible, sin recursos externos).

Cada acción del formulario llega al **backend real** por HTTP; la página no
simula nada. El HTML no contiene secretos ni enlaces administrativos.

---

## 3. Compatibilidad Android (Termux)

| Requisito de la misión | Cómo se cumple |
| --- | --- |
| Solo Python estándar y deps de Termux | El portal usa `http.server` + SQLAlchemy |
| Sin FastAPI, pydantic-core, uvloop, httptools | `install.sh` no los instala; el portal no los importa |
| Sin root, Shizuku, PC, ADB, Wi-Fi ni entradas de Internet | Solo el teléfono; loopback |
| Escucha solo en `127.0.0.1` | Se elimina la opción `--allow-lan`; cualquier otro host se rechaza |
| Sin `0.0.0.0`, IP pública, túneles, CDN | Verificado: **cero** apariciones de `0.0.0.0` en el paquete |
| Base de datos desechable e independiente | SQLite en `$HOME`, distinto del de desarrollo |
| `dry_run=true` y proveedor simulado obligatorios | **Forzados**, no solo por defecto |

---

## 4. Seguridad y privacidad

* **No** se incluye el panel administrativo ni sus rutas. En el servidor móvil,
  `/admin`, `/admin/login`, `/api/requests`, `/api/followers`, `/docs`, `/redoc`
  y `/openapi.json` devuelven **404 porque no están registradas**, no porque se
  bloqueen.
* **Sin** secretos, `.env` reales, bases de datos de desarrollo, sesiones ni
  claves privadas. Verificado con inspección automática del ZIP.
* **Sin** PII en la consola: el registro no incluye UID, token ni cuerpo.
* **Sin** datos reales de seguidores: todas las pruebas usan UIDs sintéticos
  (`9990000xx`).
* Las páginas de error del servidor móvil **no enlazan** al panel.

---

## 5. Verificación ejecutada (en este entorno)

### 5.1 Lo que SÍ he comprobado aquí

| # | Comprobación | Resultado |
| --- | --- | --- |
| 1 | Suite completa del proyecto | **794 pruebas pasan** (775 + 19 nuevas) |
| 2 | Pruebas específicas de M17 | **19 pasan** |
| 3 | Pruebas específicas de M18 | **19 pasan** |
| 4 | Generación del ZIP | Reproducible, 30 archivos |
| 5 | Inspección de secretos y archivos prohibidos | **Limpio** |
| 6 | Extracción y arranque autónomo | OK desde un directorio limpio |
| 7 | Prueba HTTP real del portal | **26 comprobaciones ok, 0 fallos** |
| 8 | Registro, consentimiento, consulta, aislamiento, retirada, borrado | **Todas correctas** |
| 9 | Rutas administrativas inexistentes | **404** en las siete |
| 10 | Manifiesto del paquete | **29/29 hashes coinciden** |
| 11 | Bandit (puerta del proyecto) | **0 medio/alto** |
| 12 | Bandit sobre los scripts nuevos | **0 hallazgos** |

### 5.2 Entorno que simula el teléfono

Creé un *virtualenv* con **solo SQLAlchemy 2.1.6** (sin FastAPI, pydantic, uvloop
ni httptools — confirmado ausentes) y ejecuté el paquete **extraído** con ese
intérprete:

```
=== banner de arranque ===
 LIKES 999 - PORTAL PUBLICO (prueba, solo lectura/registro)
 Escucha en:     127.0.0.1:18350
 Envio real:     DESACTIVADO (dry-run, proveedor simulado)
 Superficie:     SOLO portal publico (sin /admin, /api ni /docs)

=== selftest funcional ===
Resultado: 26 ok, 0 fallos
```

### 5.3 Defectos reales encontrados y corregidos

| ID | Defecto | Corrección |
| --- | --- | --- |
| F-M18-1 | El manifiesto usaba el **nombre base**, y dos `__init__.py` colisionaban (hash ambiguo) | Manifiesto con **ruta relativa** dentro del paquete |
| F-M18-2 | El self-test volcaba un **traceback enorme** si el servidor no estaba arrancado | Mensaje claro en una línea + código de salida 1 |
| F-M18-3 | El runner aún exponía `--allow-lan` (y el literal `0.0.0.0`), prohibido por la misión | Opción **eliminada**; solo loopback, sin excepción |

---

## 6. Link directo y descarga

La página de descargas del entorno está servida en el puerto 12000 y publicada en:

**https://work-1-ttzsqhslahrojssp.prod-runtime.all-hands.dev/**

Descarga directa del kit:

**https://work-1-ttzsqhslahrojssp.prod-runtime.all-hands.dev/LIKES999-termux-portal.zip**

Verificado: descarga de 84 540 bytes con SHA-256
`f29e9c6394f3a174ae3b0a084b50d80d22c3386f5c46cd6ae5047b220f6392cb` (coincide).

La página muestra el nombre, el tamaño y el **SHA-256 visible** de cada archivo,
calculados sobre los archivos servidos.

---

## 7. Comandos para el Redmi (copiar y pegar)

```bash
# 1. En Termux, preparar acceso al almacenamiento y descomprimir
termux-setup-storage
cd ~ && cp /sdcard/Download/likes999-termux-portal.zip . && unzip -o likes999-termux-portal.zip && cd likes999-termux-portal

# 2. Instalar (una sola vez; usa Internet)
bash install.sh

# 3. Arrancar
bash start.sh
#   -> abre en el navegador:  http://127.0.0.1:8000/

# 4. En otra sesion de Termux: estado, pruebas, parada y limpieza
bash status.sh
bash selftest.sh
bash stop.sh
bash cleanup.sh
```

---

## 8. Criterios de aceptación

| # | Criterio | Estado |
| --- | --- | --- |
| 1 | Código fuente completo y reproducible | **Sí** (§1) |
| 2 | El backend arranca correctamente | **Sí** (§5.2) |
| 3 | Las solicitudes por UID se validan | **Sí** (§5.1) |
| 4 | Proveedores separados por adaptadores | **Sí** (sin cambios) |
| 5 | Las pruebas simuladas pasan | **Sí** (794) |
| 6 | Resultados reales vs. no confirmados | **Sí** (estado honesto en pantalla) |
| 7 | Regiones, límites y dependencias documentadas | **Sí** |
| 8 | La aplicación se instala y funciona en un dispositivo | **Pendiente humano** (§7) |
| 9 | Prueba real consentida con antes/después | **No aplica**: no hay proveedor autorizado |
| 10 | Si no hay proveedor viable, informar con evidencia | **Sí** (este documento) |

---

## 9. Limitaciones y riesgos

1. **No se envían likes reales.** No hay proveedor autorizado. El portal lo dice
   en pantalla. Esta entrega valida **software**, no entrega.
2. **La prueba física la ejecuta el operador.** Yo no tengo el Redmi. Todo lo
   verificable aquí está verificado con las **mismas** condiciones (solo
   SQLAlchemy, sin nativas).
3. **Termux, no APK.** El camino verificado es el navegador; el APK existente no
   se recompiló en esta misión.
4. **SQLAlchemy puro es más lento** que con extensiones C. Irrelevante para una
   prueba en teléfono.
5. **El servidor de descargas del entorno** (puerto 12000) es el mecanismo de
   entrega; si se reinicia el entorno, debe volver a arrancarse con
   `python scripts/serve-dist.py build 12000`.

---

## 10. Integridad (SHA-256)

Artefactos y fuentes de esta misión:

```
f29e9c6394f3a174ae3b0a084b50d80d22c3386f5c46cd6ae5047b220f6392cb  dist/LIKES999-termux-portal.zip
```

Los hashes de los archivos fuente están en `docs/SHA256SUMS.txt` (regenerado).
El paquete incluye su propio `MANIFEST.txt` con los 29 hashes, generados de los
bytes enviados.

---

## 11. Recomendación del siguiente paso

Ejecutar §7 en el Redmi y devolver evidencia (capturas de las páginas públicas,
el 404 de `/admin` y el token de una solicitud de prueba). Con eso, el criterio 8
queda cerrado y la prueba física consta como completada.

---

*Informe generado por el agente (OpenHands) en el marco del proyecto LIKES 999
GALAXY. Todas las UIDs usadas en las pruebas son sintéticas. Envío real
desactivado.*
