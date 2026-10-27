# Probar el APK en un teléfono Android físico

Guía paso a paso para instalar `app-debug.apk` en un teléfono real y conectarlo
al backend en **modo de prueba**. El envío real de likes permanece desactivado:
lo que se prueba aquí es la app, la conexión y la resolución de región.

> **Alcance honesto.** Este documento describe el procedimiento. En esta sesión
> se compiló el APK y se ejecutaron sus pruebas automatizadas, pero **no se
> instaló ni se ejecutó en un teléfono físico** (no hay ninguno conectado a este
> entorno). Los pasos marcados como *verificar en el teléfono* deben ejecutarlos
> tú; no están confirmados por mí.

---

## 1. Qué necesitas

| Elemento | Detalle |
|---|---|
| Teléfono | Android 7.0 (API 24) o superior. El APK apunta a API 35. |
| Cable USB | O red Wi-Fi compartida con el equipo donde corre el backend. |
| Backend | `uvicorn` en el puerto `8000`, escuchando en `0.0.0.0`. |
| APK | `app-debug.apk` (descarga de la página de entrega). |
| Clave API | Una con rol `operator` (para enviar) o `viewer` (para consultar). |

---

## 2. Levantar el backend en modo de prueba

El modo de prueba es el **valor por defecto**: `LIKES999_DRY_RUN=true`. No lo
cambies para esta prueba.

```bash
cd backend
python -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt

export LIKES999_DRY_RUN=true
export LIKES999_API_KEY_PEPPER="pepper-de-prueba-al-menos-16-chars"
export LIKES999_BOOTSTRAP_API_KEY="k999_dev_bootstrap-key-1234567890abcdef"
export LIKES999_ADMIN_PASSWORD="admin-de-prueba"

# 0.0.0.0 para que el teléfono pueda alcanzarlo por la red local.
../.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Comprueba en el propio equipo:

```bash
curl -s http://127.0.0.1:8000/health
# {"status":"ok","app":"LIKES 999","version":"0.4.0","provider":"simulated",
#  "dry_run":true,"database":"<oculto>"}
```

`dry_run: true` es obligatorio. Si sale `false`, para el backend y corrige la
variable antes de seguir.

### 2.1 Obtener una clave API

La clave de arranque (`LIKES999_BOOTSTRAP_API_KEY`) es de rol admin. Para probar
la app conviene una clave `operator`:

```bash
curl -s -X POST http://127.0.0.1:8000/api/clients \
  -H "X-API-Key: k999_dev_bootstrap-key-1234567890abcdef" \
  -H "Content-Type: application/json" \
  -d '{"name":"telefono-de-prueba","role":"operator"}'
# {"client":{...},"api_key":"k999_xxxxx_yyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy"}
```

Copia el valor de `api_key`: **se muestra una sola vez**. El backend guarda solo
un HMAC; no se puede recuperar después.

---

## 3. Elegir la URL correcta del backend

Esta es la causa número uno de "no conecta". El APK trae compilada una URL por
defecto de `http://10.0.2.2:8000`, que **solo funciona en el emulador**. En un
teléfono físico hay que cambiarla.

| Escenario | URL a usar en la app | Por qué |
|---|---|---|
| Emulador Android (AVD) | `http://10.0.2.2:8000` | `10.0.2.2` es el host visto desde el emulador. |
| Teléfono físico, misma Wi-Fi | `http://<IP-LAN-del-equipo>:8000` | El teléfono llega por la red local. |
| Teléfono físico, USB | `http://127.0.0.1:8000` + `adb reverse` | El cable reenvía el puerto. |
| Backend con HTTPS público | `https://tu-dominio` | Único caso sin cleartext. |

### 3.1 Averiguar la IP LAN del equipo

```bash
hostname -I | awk '{print $1}'     # Linux
ipconfig getifaddr en0             # macOS
```

Supongamos que es `192.168.1.50`. La URL para la app será
`http://192.168.1.50:8000`.

### 3.2 Alternativa por USB (más fiable, sin Wi-Fi)

```bash
adb reverse tcp:8000 tcp:8000
```

Con eso, `http://127.0.0.1:8000` en el teléfono apunta al puerto 8000 del
equipo. El reenvío se pierde al desconectar el cable; repítelo entonces.

---

## 4. Permitir HTTP en claro (solo depuración)

El APK de **depuración** permite HTTP sin cifrar, pero **solo** hacia
`10.0.2.2`, `127.0.0.1` y `localhost` (`network_security_config.xml`). Si usas la
IP LAN (`192.168.1.50`), Android bloqueará la conexión con un error de
cleartext.

Tienes dos opciones limpias:

1. **Recomendada para la prueba:** usa `adb reverse` y la URL `127.0.0.1:8000`.
   Ya está permitida, sin tocar nada.
2. **Si insistes en la IP LAN:** añade temporalmente tu IP al archivo
   `android/app/src/main/res/xml/network_security_config.xml` dentro del bloque
   `domain-config`, recompila el APK de depuración y **reviértelo después**. No
   lo dejes en el repositorio.

> No uses esto como excusa para poner `cleartextTrafficPermitted="true"` global:
> eso permitiría HTTP sin cifrar hacia cualquier host y es un riesgo real. El
> archivo lo desactiva a propósito.

---

## 5. Instalar el APK

```bash
# Con el teléfono conectado y la depuración USB activada.
adb devices                      # debe listar tu teléfono como "device"
adb install -r app-debug.apk
```

Si `adb install` falla con `INSTALL_FAILED_UPDATE_INCOMPATIBLE`, desinstala la
versión anterior: `adb uninstall com.kevin999.likes`.

Alternativa sin cable: descarga el APK en el teléfono desde la página de
entrega, ábrelo y acepta *instalar apps de esta fuente* para el navegador.

---

## 6. Configurar la app

1. Abre **LIKES 999**.
2. En la tarjeta **URL del backend**, escribe la URL de la sección 3 y confirma.
3. En la tarjeta **Clave de API**, pega la clave `k999_...` y confirma. La app la
   guarda cifrada con `EncryptedSharedPreferences` (Keystore). **No** se
   muestra en claro ni se registra en el log.
4. La tarjeta **Proveedor activo** debe decir `simulated` y
   `Envio real: desactivado (solo simulacion)`.
5. Introduce un UID de prueba y pulsa **Consultar**. Debe mostrar el estado de
   la resolución (región o "desconocida").
6. Pulsa **Enviar** con `Cantidad = 0`. Debe responder `simulado`, nunca
   `confirmado`.

*Verificar en el teléfono:* los pasos 4 a 6 no se han ejecutado en un dispositivo
real en esta sesión.

---

## 7. Diagnóstico de errores de conexión

| Síntoma en la app | Causa probable | Comprobación y arreglo |
|---|---|---|
| `NetworkError` / no conecta | URL incorrecta o backend no escucha en `0.0.0.0`. | Desde el teléfono, abre `http://<IP>:8000/health` en el navegador. Si no carga, el backend no es alcanzable. |
| `Cleartext HTTP traffic not permitted` | Usas la IP LAN con HTTP. | Usa `adb reverse` + `127.0.0.1`, o añade la IP al `network_security_config` de depuración. |
| `401 Unauthorized` | Clave ausente o mal pegada. | Vuelve a pegar la clave completa `k999_...`. La app no la muestra, así que si dudas, genera otra. |
| `403 Forbidden` | La clave es `viewer` y la acción exige `operator`. | Crea una clave `operator` (sección 2.1). |
| Timeout | El firewall del equipo bloquea el puerto 8000. | Permite el puerto, o usa `adb reverse`. |
| La app arranca pero "Proveedor: desconocido" | La app no pudo leer `/api/providers`. | Revisa URL y clave; el error exacto aparece en el banner. |
| `simulado` en lugar de un envío | **Correcto.** El envío real está desactivado. | No es un error. |

Comprobar conectividad sin la app:

```bash
# Desde el equipo, contra la IP LAN:
curl -s http://192.168.1.50:8000/health

# Desde el teléfono (Termux o el navegador):
#   http://192.168.1.50:8000/health
```

---

## 8. Qué NO debe pasar nunca

- La app **no** debe mostrar `confirmado` en modo de prueba. Si lo hace, es un
  bug: repórtalo.
- La app **no** debe pedir la contraseña de Free Fire. No existe ese campo, y no
  debe añadirse.
- La app **no** debe contener ninguna clave del proveedor. La clave API la
  introduce el operador en tiempo de ejecución.
- Con `LIKES999_DRY_RUN=false` y el proveedor `simulated`, el backend **se niega
  a arrancar** en producción y, en desarrollo, sigue sin enviar nada real.

---

## 9. Cierre de la prueba

```bash
adb uninstall com.kevin999.likes   # limpia la app y su clave cifrada
# y en el equipo:
# Ctrl+C en uvicorn
```

Borra la clave `telefono-de-prueba` si ya no la usas:

```bash
curl -s -X POST http://127.0.0.1:8000/api/clients/<id>/revoke \
  -H "X-API-Key: <clave-admin>"
```
