# Captura TLS de Free Fire (cliente stock)

Objetivo: capturar `MajorLogin` con el APK original, sin repack ni cuentas del
pool. El JWT resultante se ingesta con `source=manual`; el scheduler queda
apagado hasta tener un JWT real.

## Gate de la instancia

No instalar hasta confirmar:

```bash
adb connect <host>:<puerto>
adb devices
adb shell getprop ro.product.cpu.abilist   # debe incluir arm64-v8a
adb shell getprop ro.product.cpu.abi
adb shell getprop ro.build.version.release # Android 9 u 11
adb shell su -c id                         # uid=0
adb shell df /data                         # > 2 GB libres
adb shell settings put global verifier_verify_adb_installs 0
adb shell settings put global package_verifier_enable 0
```

Si el ABI no incluye `arm64-v8a` o `su` no da `uid=0`, parar.

## Instalación original

```bash
adb install-multiple base.apk split_arm64.apk asset_pack.apk
```

Si el asset pack revienta:

```bash
S=$(adb shell pm install-create -S $(stat -c%s asset_pack.apk) | grep -o '[0-9]\+')
adb push asset_pack.apk /data/local/tmp/asset_pack.apk
adb shell pm install-write -S $(stat -c%s asset_pack.apk) $S asset_pack.apk /data/local/tmp/asset_pack.apk
adb shell pm install-commit $S
```

Último recurso: instalar `base.apk` + `split_arm64.apk` y dejar que el juego
descargue el asset pack.

```bash
adb shell monkey -p com.dts.freefireth -c android.intent.category.LAUNCHER 1
```

## Captura

```bash
frida -U -f com.dts.freefireth -l tools/garena/ssl_capture.js 2>&1 | tee cap.log
```

Invitado, un intento. Esperar `=== ARMADO ===` y `REQ`; dejar 10 s tras el
error y cerrar. Guardar `cap.log` completo.

Si hay `ARMADO` pero no `REQ`, el transporte va enmascarado; usa
`CAPTURE_MODE=mitm` o revisa el diagnóstico `SIN-HOOKS`. No saltes a offsets
de IL2CPP.

Etiquetas del log:

- `SIN-HOOKS`: ningún módulo exporta `SSL_write`/`SSL_read`; el probe de
  símbolos dirá si el build cambió.
- `HOOK-GLOBAL`: se encontró el símbolo en la tabla global.
- `ARMADO`: el disparador vio un host/cadena de login.
- `DESARMADO`: venció la ventana de 240 s.
- `TOKEN`: JWT completo, listo para `pool_ingest.py`.

## Resultado

- 200: `POST /internal/auth/ingest` con `source=manual`.
- 500: guardar el hex igual; si el cliente oficial también falla en el
  emulador, repetir en un teléfono real con datos móviles antes de concluir
  que es identidad de cliente.

## Automatización (Genymotion Cloud + GitHub Actions)

`cloud_capture.sh` crea la instancia, pasa el gate, instala los splits
originales, ejecuta la captura y apaga la instancia con `trap` y watchdog.

```bash
GENYMOTION_API_TOKEN=... ./tools/garena/cloud_capture.sh
```

Para una corrida en seco local con los APKs ya descargados, sin asset pack:

```bash
APK_DIR=. MAX_MIN=20 WITH_ASSET_PACK=0 GENYMOTION_API_TOKEN=... \
  ./tools/garena/cloud_capture.sh
```

La segunda corrida usa `WITH_ASSET_PACK=1` para validar el paquete completo.

Si `APK_DIR` no contiene `base.apk`, el script intenta bajarlos del release
`apks` usando `APKS_REPO`/`GITHUB_REPOSITORY` y `gh`.

El workflow `.github/workflows/garena-capture.yml` descarga los APKs desde un
release llamado `apks` y sube `cap/` como artefacto. Requiere:

1. `GENYMOTION_API_TOKEN` como secret.
2. Un release `apks` con `base.apk`, `split_arm64.apk` y `asset_pack.apk`. Si
   vive en otro repo, define la variable `APKS_REPO` y el secret `APKS_TOKEN`
   con permiso de lectura sobre ese repo. El release de este repo es público,
   así que los APKs también; `cap/` sigue fuera de git y los artefactos duran
   3 días.
3. `MAX_MIN=20` por defecto; 25 como techo de coste.

El workflow fija `frida==17.32.1` y `frida-tools==14.13.2`; no uses
`frida-tools==17.x` porque el paquete de herramientas tiene numeración distinta
al núcleo de Frida.

`extract.sh` convierte `cap/cap-*.log` en `cap/endpoint.json` con URLs,
headers, `X-GA` y bearers; `cap/` está en `.gitignore` porque contiene JWT.

## Modos de captura

`cloud_capture.sh` inspecciona `split_arm64.apk` antes de arrancar y elige:

```bash
CAPTURE_MODE=auto   # frida si hay símbolos SSL; mitm si no
CAPTURE_MODE=frida  # hook SSL_write/SSL_read, export o offset
CAPTURE_MODE=mitm   # proxy + CA de sistema + adb reverse
```

El probe es local e instantáneo:

```bash
bash tools/garena/probe_symbols.sh split_arm64.apk cap/ssl_hooks.json
```

Los offsets valen solo para ese `sha256`; si Garena recompila, se regenera el
spec. Si `libFFWebRequest.so` no exporta los símbolos, `ssl_capture.js` los
engancha por `base + offset`.

Si aparece un proceso hijo con `:` (`:webview`, `:sandboxed_process`), Frida no
lo toca. Con la pantalla abierta:

```bash
adb -s localhost:5555 shell ps -A | grep -i freefire
```

Adjunta el mismo script al proceso hijo:

```bash
frida -H 127.0.0.1:44444 -n <nombre> -l tools/garena/ssl_capture.js
```

## Vinculación OAuth ("Potenciar cuenta")

Facebook y Google abren un Custom Tab de Chrome: el TLS no ocurre en el
proceso de Free Fire, así que Frida sobre `com.dts.freefireth` no lo verá.
Para OAuth usa **mitm**, no Frida.

```bash
mkdir -p cap
SER=<serial> LOGF=cap/cap-$(date -u +%s).log \
  CHECK_CA=1 bash tools/garena/oauth_capture.sh
```

El script limpia la identidad de invitado (`pm clear`), instala la CA, activa
el proxy, abre `https://mitm.it` para verificar la CA y lanza el juego. Si no
usas `CHECK_CA=1`, comprueba el certificado a mano antes de tocar el juego.

En el dispositivo: Perfil → **Potenciar cuenta** → **Conectar con Facebook**
(empieza por Facebook; su WebView es más fiable que el Custom Tab de Google).
Espera `TOKEN`; si sólo aparece `OAUTH`, el proveedor respondió pero el
`MajorLogin` posterior no se capturó.

`mitm_log.py` etiqueta por separado:

- `TOKEN`: JWT de sesión de Garena (`majorlogin`, `loginbp`, `freefiremobile`).
- `OAUTH`: `id_token` de Google, token de Facebook o Apple.

`extract.py` y `pool_ingest.py` descartan los JWT cuyo `iss` sea de un
proveedor OAuth; sólo `TOKEN` llega a `token_values`. Un `OAUTH` sin `TOKEN`
no se ingesta.

### XAPK parcheado actual

El `ff-patched.xapk` de `1.132.1` apunta `android:networkSecurityConfig` a
`res/xml/nsc_mitm.xml`, que confía en `user` y `system`; no lleva ningún
certificado embebido. Por eso **sí hay que instalar la CA de usuario**. La
firma cambió (`META-INF/ANDROIDD.*`), así que hay que desinstalar la versión de
Play Store antes de instalar el XAPK.

Para usar un portátil con IP residencial en vez del VPS:

```bash
STAMP=$(date -u +%s)
LOGF=cap/local-$STAMP.log FLOWS=cap/local-$STAMP.flows \
MITM_PORT=8890 bash tools/garena/proxy_capture.sh
```

Apunta el Wi-Fi del teléfono a `<IP-LAN-del-portátil>:8890`. Para servir sólo
el certificado (nunca el directorio completo de `~/.mitmproxy`, que tiene la
clave privada):

```bash
mkdir -p ~/ff-ca
cp ~/.mitmproxy/mitmproxy-ca-cert.cer ~/ff-ca/
python3 -m http.server 8000 --directory ~/ff-ca
```

Si el dispositivo es físico y no tiene `adb`, usa el mismo proxy que produjo
`/root/ff/capture.flows`:

```bash
STAMP=$(date -u +%s)
LOGF=cap/oauth-$STAMP.log FLOWS=cap/oauth-$STAMP.flows \
MITM_PORT=8890 bash tools/garena/proxy_capture.sh
```

En el teléfono: Wi-Fi → proxy manual → `<IP-del-host>:8890`; abre
`http://mitm.it` para instalar la CA; usa `ff-patched.xapk` si el APK stock no
confía en la CA. No hace falta Genymotion ni `adb`. El proxy escucha en
`0.0.0.0`; protégelo con firewall y ciérralo al terminar.

## Del log al pool

```bash
python3 tools/garena/extract.py cap/cap-*.log cap/endpoint.json
python3 tools/garena/pool_ingest.py --endpoint cap/endpoint.json --dry-run
python3 tools/garena/pool_ingest.py --endpoint cap/endpoint.json
```

`pool_ingest.py`:

1. toma los JWT de `token_values`, `bearers`, `tokens` y `entries`;
2. rechaza tokens vencidos o incompletos;
3. valida el perfil con `verify_session`;
4. guarda la sesión cifrada y el JWT en el mismo vault que usa el pool;
5. usa `farm:<uid>` / `farm-<uid>` por defecto (puedes fijar `--user-id` y
   `--alias`);
6. no imprime el token.

Para que `cloud_capture.sh` lo haga al terminar una captura con `TOKEN`, define
`CAPTURE_INGEST=1` en un entorno que tenga `LIKES999_USER_CREDS_DB` y
`LIKES999_WIRE_VAULT_KEY`. El runner de GitHub no tiene ese vault; no se activa
allí por defecto.

Después:

```bash
python3 tools/run_like_pool.py --capacity
```

## Desenlaces del veredicto

```text
SIN-HOOKS               -> revisar cap/ssl_hooks.json; el build cambió o no hay símbolos
TRANSPORTE-ENMASCARADO  -> ARMADO sin REQ; usar CAPTURE_MODE=mitm
TOKEN-HECHO             -> captura válida; extraer e ingestar
SIN-ARMAR               -> ni frida ni proxy; adjuntar cap.log completo
```

`TOKEN-HECHO` gana aunque `ARMADO` no haya coincidido con el host real: el
token es el objetivo, el hex queda como respaldo para reconstruir la petición.

## Plan D: `apk-mitm`

Si frida y el proxy fallan, el siguiente escalón es repack con `apk-mitm` sobre
`base.apk` + `split_arm64.apk`, re-firma del conjunto e instalación. Elimina el
pinning sin root ni instrumentación, pero cambia el APK y debe hacerse en una
instancia desechable. No está automatizado en este repo: se activa solo si el
dry run tumba frida y mitm.

## Seguridad

`cap/` contiene JWT y cookies; sigue fuera de git. El `TOKEN` se imprime
completo en el log para que `extract.py` lo consuma, así que no publiques el
artefacto ni lo pegues en un issue. El vault guarda la sesión cifrada; el pool
nunca lee el log.
