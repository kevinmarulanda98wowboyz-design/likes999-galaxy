# guest_farm para Termux (IP residencial)

Corre la granja/sonda de **tus propias cuentas** desde el móvil, para que el tráfico salga
por tu **IP residencial** y no por el VPS (datacenter = bans).

## 1. Crear el bundle (en tu PC o VPS, desde el repo)

```bash
bash packaging/termux/farm/make_bundle.sh
# genera ff_farm_termux.zip
```

> Ejecútalo **donde esté el `.env` con `GARENA_MAIN_KEY`/`GARENA_MAIN_IV`** (el VPS).
> El script inyecta las claves AES en el `config.env` del zip; sin ellas el bundle no cifra.
> El zip contiene esas claves: **no lo compartas**.

## 2. Pasar el zip al móvil

Cópialo por USB, Drive, Telegram, etc. a la carpeta `Download` del teléfono.

## 3. Instalar en Termux

Instala Termux desde **F-Droid** (no Play Store). Luego:

```bash
pkg update -y && pkg install -y python unzip
termux-setup-storage
cd ~/storage/downloads        # o donde esté el zip
unzip -o ff_farm_termux.zip -d ~/ff_farm
cd ~/ff_farm
bash install.sh
```

`install.sh` instala `pycryptodome httpx pyyaml protobuf` y verifica imports.

## 4. Usar

```bash
# crear cuentas propias (uid+password)
bash run.sh --create 10 --region US --pause 3

# ver nivel/XP
bash run.sh --list

# sonda diaria con 3-4 canarios tuyos (rota automáticamente)
bash run.sh --probe --canary 449151906 111111111 222222222 --min-level 0 --wait 30

# ver evolución día a día
bash run.sh --history
```

Los datos quedan en `~/ff_farm_data/` (`farm.csv`, `eligibility.json`, `ledger.json`).

## 5. Diario automático (un solo comando)

```bash
bash setup_daily.sh
```

Esto:
1. crea `~/ff_farm_data/config.env` (edítalo con tus canarios),
2. programa `daily.sh` cada 24 h con **termux-job-scheduler** (corre aunque Termux esté cerrado),
3. si no hay JobScheduler, deja un **bucle de respaldo** con `termux-wake-lock`.

`daily.sh` hace todo en una corrida: **crea** las cuentas que falten, **lista** nivel/XP,
**sondea** con los canarios y muestra el **historial**. Log en `~/ff_farm_data/daily.log`.

Ver/forzar:
```bash
termux-job-scheduler --pending      # ver el job
bash ~/ff_farm/daily.sh             # forzar una corrida ahora
tail -f ~/ff_farm_data/daily.log    # ver progreso
```

> Edita `~/ff_farm_data/config.env` antes de dejarlo correr:
> ```bash
> FF_CANARIES="449151906 111111111 222222222"
> FF_ACCOUNTS_TARGET="10"
> FF_REGION="US"
> FF_PROBE_WAIT="30"
> FF_CREATE_PAUSE="3"
> ```

## Avisos

- **IP residencial**: por eso se corre en el móvil. No lo corras desde el VPS.
- **Guests nivel 1–2**: el login diario rara vez llega al umbral; esto prueba la **antigüedad**.
- **1 like por par de por vida**: usa **3–4 canarios**; el tool rota y no repite par.
- **Protection Bypass**: 1 login por cuenta por corrida; espera entre corridas.
- **Solo cuentas tuyas**: no metas credenciales de terceros.
