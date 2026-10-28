# MISIÓN 16 — Validación física web desde Android (pre-beta)

**Proyecto:** LIKES 999 GALAXY (backend 0.4.0)
**Fecha:** 2026-10-28
**Commit base verificado:** `897a8f7`
**Producto prioritario:** **web-first** (portal en el navegador Android). No se
trabajó en recompilar un APK: ver §1.3.
**Estado del envío real:** **bloqueado** (único proveedor `simulated`).

> Este documento prepara y documenta una prueba **física** del portal web desde
> el navegador del operador en su Redmi 15C, en la misma red local, **sin
> publicar el servicio y sin datos reales**. Yo (el agente) **no** he ejecutado
> la prueba física: el dispositivo no está disponible aquí. Entrego el
> procedimiento y los resultados **automatizados** reproducibles; los pasos de
> teléfono quedan marcados como **pendientes de confirmación humana**.

---

## 1. Estado inicial verificado

### 1.1 Repositorio

| Comprobación | Resultado |
| --- | --- |
| Rama | `master` |
| Commit HEAD | `897a8f7` |
| Árbol de trabajo | **limpio** (sin cambios sin confirmar) |
| Remotos | **ninguno** (`git remote -v` vacío) |
| Documentación revisada | `MISION-15-AUDITORIA-BETA.md`, `BETA-READINESS.md`, `LIMITATIONS.md`, `ANDROID-TEST-CHECKLIST.md` |

### 1.2 Qué concluye la auditoría previa (M15)

- El software pasa **747 pruebas** y todos los ensayos (smoke, E2E 27, ensayo 39,
  bandit limpio).
- Dos defectos reales **ya corregidos**: la retirada ahora borra región y
  resultados (F-M15-1); la auditoría móvil ya no da "OK" si la página no cargó
  (F-M15-2).
- **Bloqueo de beta:** prueba física en Android, política de copias confirmada,
  hoja de invitación e identidad del responsable. Ninguno depende de terceros.

### 1.3 ¿El portal web depende del APK?

**No.** El portal (`/`, `/portal`, `/portal/consulta`, `/privacidad`) es
HTML servido por el backend FastAPI. Se abre en cualquier navegador. El APK es
un cliente aparte; el portal **no** lo necesita. Por eso, siguiendo la
instrucción de la misión, **no se recompiló el APK** en esta fase: no hay
dependencia real que lo justifique. (El APK sigue desactualizado respecto al
fuente —versionCode 4 vs 5—, pero eso pertenece a la fase B0 de M15, no a la
validación web.)

### 1.4 Hallazgo de seguridad en el script de prueba (CORREGIDO)

**Severidad: alta (exposición de red).**

El script `backend/scripts/run_test_server.sh` **escuchaba en `0.0.0.0` por
defecto**, es decir, toda la red local, y **no restringía el panel `/admin`**.
Cualquier dispositivo de la misma Wi-Fi podía abrir el panel de administración
(el login está protegido por contraseña efímera, pero el formulario y las rutas
quedaban expuestos, y la contraseña viaja sin cifrar por HTTP).

Esto **incumple** dos requisitos explícitos de la misión: «el servidor solo
escucha en loopback por defecto» y «no se expone la administración a otros
dispositivos». Se corrigió con la alternativa **más restrictiva** que mantiene
el objetivo (probar el portal desde el teléfono).

**Antes:**

```text
BIND por defecto = 0.0.0.0   ->  /admin  alcanzable desde cualquier dispositivo
```

**Después (medido en vivo):**

```text
BIND por defecto = 127.0.0.1 ->  solo este equipo

Con LIKES999_TEST_BIND=0.0.0.0 (abrir a la LAN):
  desde loopback:      portal=200  admin=200
  desde IP de LAN:     portal=200  admin=403
  cuerpo del 403: "Acceso restringido: en modo de prueba, el panel y la API
                   solo se pueden abrir desde el propio equipo (loopback)."
```

---

## 2. Cómo funciona la garantía (alternativa más restrictiva)

Se añadió `LIKES999_TEST_MODE` (por defecto **desactivado**). Cuando está activo:

- El **portal público** (`/`, `/portal`, `/portal/consulta`, `/privacidad`,
  `/health`) es alcanzable desde cualquier dispositivo: es lo que el teléfono
  necesita.
- El **panel** (`/admin*`), la **API de datos** (`/api*`) y la **documentación**
  (`/docs`, `/redoc`, `/openapi.json`) solo responden a clientes de **loopback**.
  A un cliente remoto se le devuelve **403**.
- Un host que no sea una IP parseable (por ejemplo el centinela `testclient` de
  las pruebas) cuenta como **no loopback**: la restricción **falla cerrada**.
- **Producción rechaza** el modo de prueba: `validate_for_environment()` añade un
  problema fatal si `LIKES999_TEST_MODE` está activo con `ENV=production`.

Esta es la opción **más restrictiva** que aún permite el objetivo: no se abre el
panel, no se usa un túnel público, no se despliega nada, no se cambia la
configuración de producción.

### Por qué no se abrió el panel por LAN con otra protección

Se evaluaron tres alternativas:

1. **Abrir todo por LAN** (comportamiento anterior). Expone `/admin`. **Descartada.**
2. **Restringir por IP de origen** (permitir solo la IP del teléfono). Requiere
   fijar la IP del móvil (suele cambiar por DHCP) y no protege si otra persona
   usa esa IP. Más frágil y más permisiva que loopback. **Descartada.**
3. **Portal por LAN, privilegiado solo por loopback** (elegida). El teléfono
   prueba todo el flujo **público**, que es el objeto de la validación; el
   operador mira el panel desde el propio equipo. Máxima restricción con el
   objetivo intacto.

---

## 3. Procedimiento de prueba local seguro

### 3.1 Garantías que deben cumplirse **antes** de abrir a la LAN

El script las aplica por sí solo; el operador solo debe **verificarlas** en el
banner de arranque:

- [ ] **Base desechable:** `sqlite:////tmp/likes999-prueba.db` (solo en `/tmp`).
- [ ] **Envío real desactivado:** `Envio real: DESACTIVADO (dry-run, proveedor simulado)`.
- [ ] **Proveedor simulado:** el banner y `/health` muestran `simulated`.
- [ ] **Admin solo loopback:** el banner muestra `Panel /admin: solo desde loopback`.
- [ ] **Secretos de prueba efímeros:** `PEPPER`, `SESSION` y `ADMIN_PASS` se
      generan al arrancar y **no se guardan en ningún archivo**.
- [ ] **Sin credenciales de producción:** usuario `admin` y contraseña aleatoria
      de un solo uso.
- [ ] **Parada segura:** `Ctrl+C` y `rm -f /tmp/likes999-prueba.db` (§7).

### 3.2 Pasos (equipo)

```bash
cd /workspace/project/backend

# 1) Comprobar el comportamiento por defecto (solo loopback; NO lo ve el telefono)
bash scripts/run_test_server.sh 8000
#    -> "Escuchando solo en 127.0.0.1: el telefono NO puede alcanzarlo."
#    Deten con Ctrl+C.

# 2) Abrir el PORTAL a la red local (el panel sigue solo en loopback)
LIKES999_TEST_BIND=0.0.0.0 bash scripts/run_test_server.sh 8000
#    Anota la URL que imprime, p. ej. http://192.168.1.23:8000/
```

### 3.3 Pasos (Redmi 15C, misma Wi-Fi)

1. Conectar el teléfono a la **misma red Wi-Fi** que el equipo.
2. Abrir el navegador e ir a la URL que imprimió el script
   (`http://<IP-del-equipo>:8000/`).
3. Seguir la lista de §4.

> **Comprobación de que la restricción funciona:** intenta abrir
> `http://<IP-del-equipo>:8000/admin` **desde el teléfono**. Debe responder
> **403** ("Acceso restringido…"). Si abre el formulario de login, **detén la
> prueba** y avisa: la restricción no está activa.

---

## 4. Lista de comprobación funcional (para el operador)

Marca cada casilla **desde el teléfono**. La columna «Auto» indica si además hay
una prueba automatizada que ya lo cubre (no sustituye la comprobación manual).

### 4.1 Carga y navegación

- [ ] `/` (portada) carga y se lee bien. · Auto: sí
- [ ] `/portal` carga desde el teléfono. · Auto: sí
- [ ] `/privacidad` carga y explica qué datos se guardan y por cuánto tiempo. · Auto: sí
- [ ] `/health` responde con `"dry_run":true` y `"provider":"simulated"`. · Auto: sí
- [ ] La navegación entre páginas funciona (sin enlaces rotos). · Auto: parcial

### 4.2 Registro sintético y consentimiento

- [ ] Registrar con un **UID sintético** (p. ej. `999000001`) y región `BR`,
      **marcando** el consentimiento → se crea la solicitud y se muestra un
      **token** una sola vez. · Auto: sí
- [ ] Registrar **sin** marcar el consentimiento → se **rechaza** (400) con
      mensaje claro. · Auto: sí
- [ ] El token tiene ~43 caracteres y se muestra **una sola vez**. · Auto: sí

### 4.3 Validación de entradas y errores

- [ ] UID inválido (`abc`) → error de validación legible. · Auto: sí
- [ ] Formulario vacío → error, sin pantalla en blanco ni caída. · Auto: sí
- [ ] Región no admitida (p. ej. `XX`) → error legible. · Auto: sí

### 4.4 Seguimiento mediante token privado

- [ ] En `/portal/consulta`, pegar el token → muestra **solo** esa solicitud. · Auto: sí
- [ ] Consultar con **UID** en vez del token → **404** (no revela nada). · Auto: sí
- [ ] Consultar con un token **ajeno** → **404**. · Auto: sí

### 4.5 Aislamiento entre participantes

- [ ] Registrar **dos** UID distintos → cada token ve **solo** su fila. · Auto: sí
- [ ] Con el token A no aparece nada del participante B. · Auto: sí

### 4.6 Retirada y eliminación de datos personales

- [ ] En `/portal/retirar`, introducir el token → confirma
      "Consentimiento retirado…". · Auto: sí
- [ ] Volver a consultar el **mismo** token → **404** (registro borrado). · Auto: sí
- [ ] (Equipo, opcional) La fila conserva solo `status`; sin UID, sin región y
      sin resultados. · Auto: sí

### 4.7 Diseño móvil, objetivos táctiles y desbordamiento

- [ ] Sin **desplazamiento horizontal** en vertical. · Auto: sí (headless 360/390/400 px)
- [ ] Rotar a horizontal y volver: se reacomoda sin desbordar. · Auto: parcial
- [ ] Botones y enlaces se pulsan con comodidad (objetivo ≥ 24 px). · Auto: **parcial**
      (un enlace de texto de 18 px está pendiente de pulido, ver M15 §3)
- [ ] Texto legible sin zoom. · Auto: no (juicio humano)

### 4.8 Ausencia de promesas engañosas de envío/entrega

- [ ] En ninguna pantalla se promete una **entrega** de likes. · Auto: sí
- [ ] Se indica claramente que **no hay proveedor autorizado** y que el envío
      real está **desactivado**. · Auto: sí
- [ ] No aparece una cantidad estimada presentada como **confirmada**. · Auto: sí

### 4.9 Panel administrativo inaccesible sin autorización

- [ ] Desde el **teléfono**, `http://<IP>:8000/admin` → **403**. · Auto: sí
- [ ] Desde el **equipo**, `http://127.0.0.1:8000/admin` pide login (200). · Auto: sí
- [ ] `/api/requests` desde el teléfono → **403**. · Auto: sí

### Resumen de cobertura

| Área | Automática | Requiere teléfono |
| --- | --- | --- |
| Carga y navegación | Mayoría | Render real y enlaces |
| Registro y consentimiento | Sí | Confirmación visual |
| Validación y errores | Sí | Legibilidad |
| Seguimiento por token | Sí | Flujo real |
| Aislamiento | Sí | — |
| Retirada | Sí | Confirmación visual |
| Diseño móvil | Overflow sí; táctil parcial | Rotación, legibilidad |
| Promesas honestas | Sí | — |
| Admin inaccesible | Sí | Comprobación desde el móvil |

---

## 5. Resultados automatizados reproducibles

Ejecutados en este entorno, sobre `897a8f7` más las correcciones de esta misión.

| Prueba | Comando | Resultado |
| --- | --- | --- |
| Suite completa | `../.venv/bin/python -m pytest` | **756 passed** (antes 747; +9 M16) |
| Humo | `bash scripts/smoke.sh` | **SMOKE OK** |
| End-to-end | `../.venv/bin/python scripts/e2e_validate.py` | **27 ok, 0 fallos** |
| Ensayo de beta | `../.venv/bin/python scripts/beta_rehearsal.py` | **pasa** |
| Seguridad | `../.venv/bin/python scripts/bandit_gate.py` | **sin hallazgos medio/alto** |
| Acceso local (M16) | `../.venv/bin/python -m pytest tests/test_m16_local_access.py` | **9 passed** |

### 5.1 Prueba en vivo de la restricción (medida, no supuesta)

```text
$ LIKES999_TEST_BIND=0.0.0.0 bash scripts/run_test_server.sh 18092
# desde loopback (mismo equipo):
  portal=200   admin=200
# desde la IP de la LAN (10.2.51.4, como el telefono):
  portal=200   admin=403
  "Acceso restringido: en modo de prueba, el panel y la API solo se pueden
   abrir desde el propio equipo (loopback)."
```

Y por defecto (sin variables):

```text
$ bash scripts/run_test_server.sh 18091
  Escuchando en: 127.0.0.1:18091
  "Escuchando solo en 127.0.0.1: el telefono NO puede alcanzarlo."
```

### 5.2 Qué prueban las 9 pruebas de M16

- Un cliente remoto **no** alcanza `/admin*`, `/api*`, `/docs`, `/redoc`,
  `/openapi.json` (todos **403**).
- Un cliente remoto **sí** alcanza `/`, `/portal`, `/privacidad`,
  `/portal/consulta`, `/health` (todos **200**) y **puede registrar**.
- Un cliente de loopback **sí** alcanza el login del panel y la API (401 sin
  credenciales, no 403).
- **Sin** modo de prueba, el comportamiento normal **no cambia** (opt-in).
- **Producción rechaza** el modo de prueba (fallo de configuración fatal).

---

## 6. Pasos pendientes de confirmación humana

Ninguno de estos se ha ejecutado aquí; el dispositivo no está disponible.

- [ ] Abrir la portada, `/portal` y `/privacidad` en el Redmi 15C y confirmar
      que se ven bien.
- [ ] Registrar un UID sintético y anotar el token mostrado.
- [ ] Consultar por token y confirmar el aislamiento con un segundo UID.
- [ ] Retirar el consentimiento y confirmar el borrado.
- [ ] Rotar el teléfono y comprobar que no desborda.
- [ ] Comprobar que `/admin` da **403** desde el teléfono.
- [ ] Registrar el resultado de cada casilla de §4.

**Nada de esto se afirma como hecho.** Si el operador encuentra un fallo, se
anota en la lista y se abre un hallazgo para la siguiente misión.

---

## 7. Detener el servidor y retirar el entorno desechable

1. Localizar el proceso del servidor de prueba (puerto 8000):

   ```bash
   pgrep -af "uvicorn app.main:app --host 0.0.0.0 --port 8000"
   ```

2. Detener **ese** PID concreto (sin comodines amplios):

   ```bash
   kill <PID>
   ```

3. Confirmar que ya no responde:

   ```bash
   curl -s -m 3 http://127.0.0.1:8000/health || echo "detenido"
   ```

4. Borrar la base de prueba (solo la de `/tmp`) y sus ficheros WAL/SHM:

   ```bash
   rm -f /tmp/likes999-prueba.db /tmp/likes999-prueba.db-wal /tmp/likes999-prueba.db-shm
   ```

- [ ] El servidor ya no responde.
- [ ] La base de prueba se eliminó.
- [ ] No se tocó ninguna base fuera de `/tmp`.
- [ ] No quedó ningún proceso de prueba en ejecución.

---

## 8. Cambios aplicados en esta misión

| Archivo | Cambio |
| --- | --- |
| `backend/app/config.py` | Nuevo `test_mode` (`LIKES999_TEST_MODE`, off por defecto); producción lo rechaza |
| `backend/app/main.py` | `_is_loopback()` + middleware que restringe `/admin`, `/api`, docs a loopback en modo de prueba; import de `ipaddress` |
| `backend/scripts/run_test_server.sh` | Bind por defecto `127.0.0.1`; activa `LIKES999_TEST_MODE=true`; banner y avisos actualizados |
| `backend/tests/test_m16_local_access.py` | 9 pruebas nuevas de acceso local |
| `backend/tests/conftest.py` | `test_mode` entra en el snapshot de ajustes restaurados |
| `docs/ANDROID-TEST-CHECKLIST.md` | Añade `LIKES999_TEST_MODE`; corrige la nota obsoleta de F1 (ya resuelta en M15) |

Ninguna corrección toca el contrato de envío (sigue *fail-closed*), añade
proveedores ni activa el envío real.

---

## 9. Bloqueadores restantes para la beta

Sin cambios respecto a M15; esta misión cierra la parte **web** de la prueba.

| # | Bloqueador | Estado tras M16 |
| --- | --- | --- |
| 1 | Prueba física en Android | **Procedimiento listo; pendiente de ejecutar por el operador** |
| 2 | Política de copias confirmada | Pendiente (decisión del operador) |
| 3 | Hoja de invitación | Pendiente (redacción) |
| 4 | Identidad del responsable de datos | Pendiente (`LIKES999_PRIVACY_CONTROLLER/CONTACT`) |
| 5 | APK al día (versionCode 5) | Pendiente, **no bloquea la beta web** |
| 6 | Proveedor autorizado (solo si se entregan likes reales) | No aplica |

**Lectura:** la validación web **no necesita el APK**. Con el procedimiento de
§3, el operador puede cubrir la prueba física del portal hoy. La beta privada de
**gestión y seguimiento** se desbloquea resolviendo 1–4.

---

## 10. Recomendación

**Ejecutar la prueba de §3 desde el Redmi 15C** siguiendo la lista de §4. Es el
paso de mayor peso que sigue abierto y ya no depende de nada más. En paralelo, el
operador cierra los bloqueadores 2–4. **No** se recomienda conectar proveedores
ni activar el envío real: no existe autorización verificable.

---

## 11. Limitaciones de esta misión

- **No se ejecutó la prueba física**: el Redmi 15C no está disponible aquí.
- La auditoría de diseño móvil es de *layout* en Chromium headless; **no**
  sustituye la prueba en teléfono.
- No se publicó, no se usó túnel público, no se desplegó y no se hizo *push*.
- No se recopilaron datos reales; todos los UID e IP son sintéticos.
- No se cambió la configuración de producción ni se tocó ninguna base real.
