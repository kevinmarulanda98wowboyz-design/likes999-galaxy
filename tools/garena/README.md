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

Si hay `ARMADO` pero no `REQ`, pasar a `curl_easy_setopt`; no saltar a offsets
de IL2CPP.

## Resultado

- 200: `POST /internal/auth/ingest` con `source=manual`.
- 500: guardar el hex igual; si el cliente oficial también falla en el
  emulador, repetir en un teléfono real con datos móviles antes de concluir
  que es identidad de cliente.
