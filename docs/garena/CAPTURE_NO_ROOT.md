# Capturar/obtener protos de mail/misiones SIN root

## Por qué Frida sin root no es viable

- **`frida-server`** se ejecuta como root → no sirve en un móvil sin root.
- **Frida Gadget** obliga a **repackagear y re-firmar el APK**. Free Fire tiene anti-tamper
  (`libanogs`), lo detecta y **banea**; además modifica el cliente (ToS).
- **`mitmproxy` sin root** no descifra: Android 7+ no confía en CA de usuario, y FF hace
  **pinning** de TLS. Sin root/bypass no se lee el protobuf.
- Emulador con root: FF detecta emulador/root → ban.

Conclusión: **captura en vivo = root o gadget (riesgo alto)**. Para no arriesgar, ir **estático**.

## Camino sin root (recomendado)

### 1. Analizar el APK con jadx (en PC)

```bash
# descarga el APK (APKMirror/APKPure) y abre jadx-gui
jadx-gui FreeFire.apk
```

Busca (Ctrl+Shift+F): `GetMailList`, `ClaimMail`, `ClaimMission`, `GetMissionData`,
`GetVipData`, `GetLevelRewards`, `ReceiveMail`, `Claim`. Anota:
- ruta del endpoint (suele ser `/{Nombre}`),
- clase/mensaje protobuf del request y del response,
- campos y números.

### 2. Reutilizar protos públicos ya compilados

Repos con `*_pb2.py` (no necesitas la app):

- `iamnilechakraborty/freefire` → `proto/FreeFire_pb2.py`, `proto/main_pb2.py`
- `0xMe/FreeFire-Api` → `Proto/compiled/`
- `ffmania/FreeFireApi2025` → `proto/`
- `kaifcodec/freefire-like-and-guest-api` → `ff_proto/` (login, like, account_show, count_likes)
- `HussnainsK/Free-Fire-TCPBOT-OB54` → `Pb2/`

### 3. Inspeccionar esos protos (sin root, sin ejecutar nada)

```bash
python tools/proto_inspect.py ruta/FreeFire_pb2.py --grep mail
python tools/proto_inspect.py ruta/FreeFire_pb2.py --grep mission
python tools/proto_inspect.py ruta/main_pb2.py --grep claim
```

Te lista `message` y campos (`número: nombre (tipo)`). Si aparece el mensaje de mail/misión,
ya tienes el protobuf para construir el request.

### 4. Probar contra una cuenta PROPIA (sin root)

Con el mensaje ya conocido, se añade el endpoint a `config/garena.yaml` y se prueba el request
cifrado (AES-CBC) contra tu cuenta. Verifica que sube el XP (campo 7).

## Si el proto no está en ningún repo público

Entonces la única vía es **captura** (root/gadget) → riesgo de ban/ToS. No lo recomendamos.
Antes de eso, prioriza: (a) medir el umbral a nivel 8/10/15 con el canario, (b) subir cuentas
jugando, (c) usar el login diario que ya hace `guest_farm`.

## Fuentes

- kaifcodec (protos login/like): https://github.com/kaifcodec/freefire-like-and-guest-api
- 0xMe/FreeFire-Api (protos compilados): https://github.com/0xMe/FreeFire-Api
- iamnilechakraborty/freefire (FreeFire_pb2): https://github.com/iamnilechakraborty/freefire
- Discusión mitm+Frida (dificultad): https://github.com/kaifcodec/freefire-like-and-guest-api/issues/11
