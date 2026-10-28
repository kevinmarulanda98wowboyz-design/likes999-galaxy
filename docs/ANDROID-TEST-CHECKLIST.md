# Checklist de prueba desde Android — Redmi 15C

Fecha: 2026-10-28
Objetivo: probar el **portal web** de LIKES 999 GALAXY desde un Redmi 15C real,
en un entorno de prueba local. **No** se prueba el envío real de likes: está
bloqueado por diseño.

> **Alcance honesto.** Este documento describe pasos para que los ejecute la
> persona operadora con el teléfono en la mano. En el entorno de desarrollo de
> esta misión **no hay un Redmi 15C conectado**, así que **ninguna** de las
> pruebas marcadas como *(teléfono)* se ha ejecutado aquí. Las pruebas marcadas
> como *(automática)* sí se ejecutan en el equipo y están cubiertas por la
> suite/ensayos del repositorio.

---

## 0. Reglas de seguridad (leer antes)

- Usa **solo UID sintéticos** de prueba (por ejemplo `910000001`). Nunca el UID
  real de un seguidor.
- No introduzcas contraseñas de Free Fire: el portal no las pide y nunca debe
  pedirlas.
- El servicio escucha **solo en la red local**. No lo expongas a Internet
  (nada de *port forwarding* ni túneles públicos) durante esta prueba.
- El envío real permanece desactivado: `LIKES999_DRY_RUN=true`. No lo cambies.
- Al terminar, detén el entorno (§7) y borra la base de prueba.

---

## 1. Preparar el entorno de prueba (equipo)

*(teléfono, asistido)* — los comandos se ejecutan en el equipo; el teléfono solo
abre el navegador.

> **Atajo (Misión 12).** En lugar de exportar las variables a mano, puedes usar
> `bash scripts/run_test_server.sh`. Genera secretos aleatorios de un solo uso,
> usa una base desechable en `/tmp`, fuerza `DRY_RUN=true` con el proveedor
> `simulado` y **muestra la URL exacta** para escribir en el teléfono. Detalles
> en `docs/MISION-12-VALIDACION-ANDROID.md` §4.

```bash
cd backend

# Entorno virtual y dependencias (si no existen ya)
python -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt

# Valores de PRUEBA. No reutilizar en producción.
export LIKES999_DRY_RUN=true
export LIKES999_API_KEY_PEPPER="pepper-de-prueba-16-chars-min"
export LIKES999_SESSION_SECRET="session-de-prueba-32-chars-minimo-000"
export LIKES999_ADMIN_USERNAME="admin"
export LIKES999_ADMIN_PASSWORD="admin-de-prueba"
export LIKES999_DATABASE_URL="sqlite:////tmp/likes999-prueba.db"

# 0.0.0.0 para que el teléfono lo alcance por la red local.
# Con LIKES999_TEST_MODE=true, el portal se abre desde el teléfono pero /admin
# y /api quedan restringidos a loopback (solo este equipo).
export LIKES999_TEST_MODE=true
../.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

> **Atajo recomendado (Misión 16).** `bash scripts/run_test_server.sh` ya hace
> todo esto de forma segura: por defecto escucha en `127.0.0.1`, y para abrir a
> la LAN usa `LIKES999_TEST_BIND=0.0.0.0`, que activa el modo de prueba y deja
> `/admin` y `/api` solo en loopback. Ver `docs/MISION-16-VALIDACION-WEB-ANDROID.md`.

Comprobar en el equipo:

```bash
curl -s http://127.0.0.1:8000/health
# Debe responder con "dry_run":true y "provider":"simulated".
```

- [ ] `health` responde y muestra `dry_run: true` y `provider: simulated`.

### Averiguar la IP local del equipo

```bash
ip -4 addr show | grep -oP 'inet \K[\d.]+' | grep -v '^127\.'
# o: hostname -I
```

Anota la IP (por ejemplo `192.168.1.40`). La usarás en el teléfono.

---

## 2. Abrir el portal en el Redmi 15C

*(teléfono)*

1. Conecta el Redmi a la **misma red Wi-Fi** que el equipo.
2. Abre el navegador (Chrome) e introduce:
   `http://<IP-del-equipo>:8000/portal`
3. Debe aparecer la página "Solicitar likes (modo de prueba)".

- [ ] La página carga y se lee bien en vertical.
- [ ] El texto indica que **no es un servicio de entrega** de likes.
- [ ] No aparece ningún campo que pida contraseña.

---

## 3. Consentimiento y registro sintético

*(teléfono)*

1. En "UID", escribe un UID **sintético**: `910000001`.
2. En "Región", elige `BR`.
3. **No** marques la casilla de consentimiento y pulsa "Enviar".
4. Debe rechazar la solicitud (mensaje pidiendo el consentimiento).

- [ ] Sin consentimiento → **se rechaza** (error visible, no crea la solicitud).

5. Vuelve a enviar, ahora **marcando** la casilla de consentimiento.
6. Debe mostrar el **token de seguimiento** una sola vez.

- [ ] Con consentimiento → muestra un **token** (cadena larga tipo `mono`).
- [ ] El token se puede leer y copiar. **Anótalo** para los pasos siguientes.

---

## 4. Consultar la solicitud con el token propio

*(teléfono)*

1. Ve a `http://<IP>:8000/portal/consulta` (enlace "Consultar estado").
2. Pega **tu** token y envía.

- [ ] Muestra **tu** solicitud: tu UID `910000001` y la región `BR`.
- [ ] El estado se muestra tal cual es (hoy `no_disponible`/`simulado`),
      **sin** inventar una cantidad de likes.

---

## 5. Un participante no puede ver la solicitud de otro

*(teléfono + verificación automática)*

En el teléfono:

1. En la pantalla de consulta, prueba a introducir el **UID** de otra persona
   (`910000002`) como si fuera un token.
2. Debe responder "No se encontró ninguna solicitud con ese token".

- [ ] El UID ajeno **no** devuelve ninguna solicitud.
- [ ] No hay ninguna forma de consultar por UID desde la interfaz.

*(automática)* — ya verificado en la Misión 9 y cubierto por la suite: la
consulta por UID devuelve 404, el UID usado como token devuelve 404, y 20
tokens aleatorios devuelven 404. El token propio solo muestra su propio UID.

---

## 6. Retirada de consentimiento y borrado

*(teléfono)*

1. En `http://<IP>:8000/portal/retirar`, introduce tu token y confirma.
2. Debe responder "Consentimiento retirado. Tus datos han sido borrados."

- [ ] La retirada se confirma con un mensaje claro.

3. Vuelve a `/portal/consulta` y prueba el **mismo** token.

- [ ] El token ya **no** muestra la solicitud (404). El registro se ha borrado.

*(automática)* — verificado: tras la retirada, `uid`, `region`, `client_ip` y los
resultados (`likes_before/after/added`) quedan vacíos y el estado pasa a
`deleted`. La fila de auditoría `like_requests` se conserva solo con `status`
(para métricas agregadas), sin UID, sin región y sin resultados. Corregido en la
Misión 15 (hallazgo F-M15-1 en `docs/MISION-15-AUDITORIA-BETA.md`); antes
sobrevivían `region` y los contadores.

---

## 7. Errores, recarga, navegación atrás y diseño móvil

*(teléfono)*

- [ ] **Token inválido**: introduce basura (`xxxx`) en la consulta → mensaje de
      error claro, sin "pantalla en blanco".
- [ ] **UID inválido**: intenta registrar `abc` → error de validación legible.
- [ ] **Campo vacío**: envía el formulario vacío → error, no se cuelga.
- [ ] **Recargar** la página de resultado del token: no debe regenerar ni
      duplicar la solicitud (el token se muestra una sola vez).
- [ ] **Navegación atrás** después de registrar: no debe reenviar el formulario
      ni crear una solicitud duplicada.
- [ ] **Rotar el teléfono** a horizontal y volver a vertical: el diseño se
      reacomoda sin desbordar.
- [ ] **Diseño móvil**: no hay desplazamiento horizontal; los botones se pulsan
      bien; el texto es legible.
- [ ] **Sin consentimiento** en un segundo intento → sigue rechazando.

*(automática)* — la auditoría móvil headless (`scripts/mobile_audit.py`) ya
confirma que `/portal` y `/portal/consulta` no desbordan a 360/390/400 px. Esto
**no** sustituye la comprobación en el teléfono real.

---

## 8. Detener el entorno de prueba de forma segura

*(teléfono, asistido)*

1. En el equipo, localiza el proceso del servidor de prueba (usa el puerto que
   hayas elegido; aquí 8000):

   ```bash
   pgrep -af "uvicorn app.main:app --host 0.0.0.0 --port 8000"
   ```

2. Detén **ese** PID concreto (no uses comodines amplios):

   ```bash
   kill <PID>
   ```

3. Confirma que ya no responde:

   ```bash
   curl -s -m 3 http://127.0.0.1:8000/health || echo "detenido"
   ```

4. Borra la base de datos **de prueba** (solo la de `/tmp`):

   ```bash
   rm -f /tmp/likes999-prueba.db
   ```

- [ ] El servidor de prueba ya no responde.
- [ ] La base de prueba se eliminó.
- [ ] No se tocó ninguna base fuera de `/tmp`.

---

## 9. Resumen de qué es automático y qué requiere el teléfono

| Prueba | Tipo | Estado |
| --- | --- | --- |
| Suite, smoke, E2E, ensayo de beta | Automática | Ejecutada en el equipo |
| Aislamiento por token / no consultar por UID | Automática | Verificada (Misión 9) |
| Retirada con borrado real | Automática | Verificada (Misión 9) |
| Sin desbordamiento a 360/390/400 px | Automática | Verificada (headless) |
| Carga real en Redmi 15C | **Teléfono** | **Pendiente — no ejecutada** |
| Registro/consulta/retirada desde el teléfono | **Teléfono** | **Pendiente** |
| Navegación atrás, recarga, rotación | **Teléfono** | **Pendiente** |

Ninguna fila marcada como **Pendiente** se ha ejecutado en esta misión. Se
listan para que las ejecute el operador con el Redmi 15C.
