# Informe de Fase 4 — LIKES 999

**Fecha:** 2026-10-27
**Versión:** backend 0.4.0 · APK 0.4.0 (versionCode 4)
**Estado del envío real:** **desactivado** (sin proveedor autorizado).

Este informe responde a las dos peticiones de la Fase 4 y añade la actualización
de la investigación de "LegacyC7" con la evidencia visual aportada.

---

## 1. Enlaces de descarga y verificación de hashes

Se regeneró `dist/serve/` con `scripts/serve-dist.py`, que calcula los hashes
**sobre los archivos servidos** (no a mano) y los publica en `index.html` y en
`SHA256SUMS-entrega.txt`.

Enlaces (servidor de trabajo en el puerto 12000):

| Archivo | Enlace |
|---|---|
| Página de descargas | `https://work-1-ttzsqhslahrojssp.prod-runtime.all-hands.dev/` |
| APK de depuración | `https://work-1-ttzsqhslahrojssp.prod-runtime.all-hands.dev/app-debug.apk` |
| Proyecto completo | `https://work-1-ttzsqhslahrojssp.prod-runtime.all-hands.dev/LIKES999-proyecto-completo.zip` |
| Informe de pruebas y seguridad | `https://work-1-ttzsqhslahrojssp.prod-runtime.all-hands.dev/LIKES999-informe-seguridad.zip` |
| Hashes de la entrega | `https://work-1-ttzsqhslahrojssp.prod-runtime.all-hands.dev/SHA256SUMS-entrega.txt` |

> Los enlaces sirven mientras el proceso `scripts/serve-dist.py build 12000`
> siga en ejecución. Para reanudarlos: `python scripts/serve-dist.py build 12000`.

### 1.1 Verificación por descarga real

Se descargaron los tres artefactos **a través del enlace público** y se comparó
cada SHA-256 con el valor publicado en `SHA256SUMS-entrega.txt`:

| Archivo | HTTP | Tamaño | SHA-256 | ¿Coincide? |
|---|---|---|---|---|
| `app-debug.apk` | 200 | 19.004.490 B | `3917eeb98d7ef9d51a4a9544eff95ab8fc54b56d9889cf49905d30cfa74b65fe` | **Sí** |
| `LIKES999-proyecto-completo.zip` | 200 | ~250 kB | (publicado en el manifiesto) | **Sí** |
| `LIKES999-informe-seguridad.zip` | 200 | ~54 kB | (publicado en el manifiesto) | **Sí** |

El hash del APK se cita aquí porque es **estable**: no depende del contenido de
esta entrega. Los hashes de los dos ZIP **no** se reproducen en este documento a
propósito, porque este informe viaja *dentro* de ellos: si se escribieran aquí,
cambiarían el ZIP al regenerarlo y quedarían obsoletos de inmediato. La fuente
de verdad para esos dos valores es el manifiesto servido,
`SHA256SUMS-entrega.txt`, que `scripts/serve-dist.py` calcula sobre los archivos
ya empaquetados.

Reproducir la comprobación:

```bash
B=https://work-1-ttzsqhslahrojssp.prod-runtime.all-hands.dev
for f in app-debug.apk LIKES999-proyecto-completo.zip LIKES999-informe-seguridad.zip; do
  curl -sL -o "$f" "$B/$f"
  exp=$(grep "  $f\$" SHA256SUMS-entrega.txt | awk '{print $1}')
  got=$(sha256sum "$f" | awk '{print $1}')
  [ "$exp" = "$got" ] && echo "OK   $f" || echo "FAIL $f"
done
```

Resultado obtenido: **los tres OK**. Integridad de los ZIP comprobada con
`zipfile.testzip()`: sin errores (proyecto: 99 entradas; informe: 11 entradas).

El hash del APK coincide además con el registrado en `docs/SHA256SUMS.txt`, de
modo que la cadena "APK construido → artefacto de entrega → descarga" es
consistente de extremo a extremo.

### 1.2 Contenido de cada entrega

- **APK:** `app-debug.apk`, versionCode 4, versionName 0.4.0. Sin secretos
  incrustados (ver §4).
- **Proyecto completo:** todos los archivos versionados (98), sin `.env`, sin
  bases de datos, sin keystores, sin APK.
- **Informe:** `SECURITY.md`, `TEST-RESULTS.md`, `LIMITATIONS.md`,
  `SHA256SUMS.txt`, más `RESEARCH.md`, `LEGACYC7-RESEARCH.md`,
  `PROVIDER-AUTHORIZATION.md`, `WHATSAPP-INTEGRATION.md`,
  `ANDROID-DEVICE-TESTING.md` y `TEST-PROCEDURE.md`.

---

## 2. Probar el APK en un teléfono físico

Procedimiento completo en **`docs/ANDROID-DEVICE-TESTING.md`**. Resumen:

1. **Backend en modo prueba** (por defecto): `LIKES999_DRY_RUN=true`, uvicorn en
   `0.0.0.0:8000`. Comprobar `dry_run: true` en `/health`.
2. **Clave API de rol `operator`** creada con el cliente admin; se muestra una
   sola vez.
3. **URL del backend**: en emulador `http://10.0.2.2:8000`; en teléfono físico,
   o bien `http://<IP-LAN>:8000`, o bien `adb reverse tcp:8000 tcp:8000` con
   `http://127.0.0.1:8000`.
4. **HTTP en claro**: la app solo lo permite hacia loopback. Con IP LAN hay que
   usar `adb reverse` o añadir temporalmente la IP al
   `network_security_config` de depuración (y revertirlo).
5. **Instalar:** `adb install -r app-debug.apk`, o abrir el APK descargado en el
   teléfono.
6. **Configurar:** URL + clave. El proveedor debe aparecer como `simulated` y
   "envío real desactivado".
7. **Probar:** `Consultar` con un UID de prueba; `Enviar` con cantidad 0 debe
   responder `simulado`, nunca `confirmado`.

El documento incluye una tabla de diagnóstico para los errores habituales
(URL incorrecta, cleartext bloqueado, 401, 403, timeout) y un apartado de "qué
no debe pasar nunca".

> **No ejecutado en esta sesión.** No hay ningún teléfono conectado a este
> entorno, así que la instalación y la prueba en dispositivo quedan
> **pendientes de verificar por el usuario**. No se afirma que funcione en
> hardware.

---

## 3. Actualización de la investigación "LegacyC7" (evidencia visual)

Se añadió la **sección 8** a `docs/LEGACYC7-RESEARCH.md` con los datos de las
capturas aportadas, etiquetados como `[CAPTURA]` para no confundirlos con
hallazgos verificados:

- Grupo "LEGACYC7 OFC #2", bot "LEGACYC7 Bot", comando `/like UID`.
- Error "LEGACYC7 — SENDING ERROR" y texto "The server is temporarily
  unavailable... Nothing was charged."
- Cuota "AVAILABLE: 2" / "RESET: 00h00" y una solicitud exitosa que no consumió
  cuota.

### 3.1 Comparación con `legacyc7.com.br` (consultado hoy)

| Comprobación | Resultado |
|---|---|
| El HTML de la web contiene "AVAILABLE", "RESET", "SENDING" | **No** (0 apariciones) |
| Contiene "OFC" | **No** (0 apariciones en portada, `/terms`, `/privacy`) |
| Contiene `/like`, "comando", "saldo", "quota" | **No** (0 apariciones) |
| Contacto público de la web | `wa.me/<número redactado>`, `<correo personal redactado>` |
| Subdominios de bot en `crt.sh` | **Ninguno** (solo `www` y comodín) |
| `bot/api/likes/painel.legacyc7.com.br` resuelven | **No** (NODATA) |
| Cuenta GitHub `legacyc7ofc` | Existe, vacía, creada 2026-09-27 |

**Coincidencias:** marca "LegacyC7" y el concepto "solo UID, sin contraseña".
**Diferencias:** la web **cobra** (Pix, R$) mientras el bot muestra una **cuota
gratuita** con reinicio diario; el token "OFC" no aparece en la web; y no hay
infraestructura pública de bot.

**Conclusión:** la web y el bot son **compatibles pero no demostrablemente el
mismo sistema**. No se declara identidad. Se necesitaría un enlace cruzado
(bot→web o web→grupo) para cerrarla.

### 3.2 Hipótesis del error de envío

Se documentaron **siete hipótesis falsables** (backend caído, sin stock, cuota
global agotada, UID no elegible, rate limit, fallo de un proveedor aguas arriba,
mensaje genérico) con la evidencia que distinguiría cada una, y se indicó qué
observación pasiva (permitida) las separaría. **Ninguna se da por cierta.**

---

## 4. Bloqueo de envío: verificado, no prometido

`tests/test_phase4_regression.py` (9 pruebas) ataca la puerta de envío:

| Escenario | Resultado | Verificado |
|---|---|---|
| `dry_run=false` + adaptador real no autorizado | rechazado y **adaptador nunca invocado** (contador de llamadas = 0) | Sí |
| Adaptador autodeclarado autorizado sin referencia | rechazado | Sí |
| Adaptador real en el registro por defecto | imposible | Sí |
| Adaptador que pide contraseña del jugador | rechazado en el registro | Sí |
| Proveedor que dice "success" sin cambio de contador | `no_confirmado` | Sí |
| Contador ilegible | `no_confirmado` / `no_verificable` | Sí |

Escaneo del APK 0.4.0 (122 entradas): `apiKey=` 0, `password=` 0, `secret=` 0;
`k999_` aparece solo como texto de formato y `X-API-Key` como nombre de cabecera.
**Sin credenciales incrustadas.**

---

## 5. Resultados de pruebas

| Suite | Resultado |
|---|---|
| Backend (`pytest`) | **232 passed**, 0 failed |
| Smoke HTTP (`backend/scripts/smoke.sh`) | **27/27 OK** (`SMOKE OK`) |
| Matriz del resolutor | **16/16 casos** → `docs/evidence/` |
| Android (`gradlew testDebugUnitTest`) | **35 passed**, 0 failed |
| Docker (`docker/verify-startup.sh`) | **8/8 OK** (requiere `sudo` en el sandbox) |
| APK (`assembleDebug`) | **BUILD SUCCESSFUL** |

---

## 6. Limitaciones y tareas pendientes

1. **No se ha enviado ningún like real.** Sin proveedor autorizado.
2. **No se probó el APK en un teléfono físico** (sin dispositivo conectado).
3. **No hay adaptador real de WhatsApp**; solo la lógica de decisión y su
   endpoint de simulación.
4. **La identidad bot↔tienda sigue sin confirmar** (ver §3.1).
5. Rate limiting distribuido, PostgreSQL y CI: pendientes (ver
   `docs/LIMITATIONS.md`).
6. **Los enlaces de descarga dependen de que el servidor de trabajo siga vivo.**

---

## 7. Recomendación técnica

1. **Mantener el envío desactivado.** No existe proveedor autorizado; la única
   vía es el permiso escrito de Garena (`docs/PROVIDER-AUTHORIZATION.md`).
2. **Cerrar la identidad LegacyC7** pidiendo al usuario un enlace cruzado
   bot→web o web→grupo, si le interesa.
3. **Verificar el APK en un teléfono físico** siguiendo
   `docs/ANDROID-DEVICE-TESTING.md` y reportar el resultado.
4. **No integrar** ningún servicio que dependa de cuentas-bot o que no permita
   medir el contador antes/después.
