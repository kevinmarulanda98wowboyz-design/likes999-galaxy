# MISIÓN 19 — Informe de pruebas

**Proyecto:** LIKES 999 GALAXY
**Fecha:** 2026-10-28
**Rama:** `audit/m19-nucleo`
**Commit de referencia:** `3f3fed79bbcef7193c25375ef8f5ee8d21ccff9f`

Todos los comandos se ejecutaron en este entorno (Debian, Python 3.13,
`.venv` del proyecto). Ninguno sale a Internet, ninguno envía likes reales.

---

## 1. Línea base (antes de tocar nada)

```
$ cd backend && ../.venv/bin/python -m pytest -q
794 passed
```

Conteo verificado contando los puntos del progreso: 794. 0 fallos, 0 errores,
0 omitidas.

```
$ ../.venv/bin/python scripts/bandit_gate.py
bandit: 30 hallazgo(s) (0 medio/alto, 1 bajo)   # alcance: solo backend/app
OK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.
```

La puerta pasaba porque **no miraba** `backend/scripts`:

```
$ ../.venv/bin/python -m bandit -q -r backend/scripts -f json
10 hallazgos MEDIOS:
  B310 x8   (urlopen en scripts de verificación)
  B608 x2   (SQL construido con f-string)
```

---

## 2. Pruebas del paquete Termux

```
$ cd backend && ../.venv/bin/python -m pytest tests/test_m17_termux_package.py tests/test_m18_termux_kit.py -q
38 passed
```

---

## 3. Pruebas de regresión nuevas (M19)

```
$ cd backend && ../.venv/bin/python -m pytest tests/test_m19_hardening.py tests/test_m19_bandit_gate.py -q
12 passed
```

Cubren: log sin query string (token y UID), cabeceras X-Frame-Options y CSP en
páginas y en 404, `nosniff`/`Referrer-Policy` conservadas, flujo completo intacto,
rutas admin/API todavía en 404, alcance de la puerta bandit, ausencia de B608 y
de medio/alto en app+scripts.

---

## 4. Suite completa (después de las correcciones)

```
$ cd backend && ../.venv/bin/python -m pytest -o addopts="" -p no:cacheprovider -q
806 passed, 1 warning in 91.01s (0:01:31)
```

**806 aprobadas, 0 fallidas.** Delta respecto a la línea base: +12 (las nuevas),
sin ninguna prueba eliminada ni debilitada.

---

## 5. Análisis estático

```
$ cd backend && ../.venv/bin/python scripts/bandit_gate.py
bandit: 29 hallazgo(s) (0 medio/alto, 29 bajo)
OK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.
```

Los 29 bajos son avisos de importación de `subprocess`/`urllib`, un PRNG con
semilla en el adaptador simulado (B311) y constantes de prueba (B105). Ninguno es
explotable; todos están en el conjunto explícito `KNOWN_LOW` de la puerta.

Herramientas **no** disponibles (no instaladas, no ejecutadas, no se declara
haberlas corrido): `ruff`, `mypy`, `flake8`, `pip-audit`, `shellcheck`.

---

## 6. Prueba en vivo del portal (paquete extraído)

Servidor real arrancado desde el ZIP extraído, en loopback:

```
$ python portal_selftest.py --base-url http://127.0.0.1:18410
...
Resultado: 26 ok, 0 fallos
```

Cabeceras verificadas con `curl -D -`:

```
HTTP/1.0 200 OK
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
X-Frame-Options: DENY
Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'
```

Comprobación de que el token no acaba en el log (antes/después de F-M19-1):

```
$ curl -s -o /dev/null "http://127.0.0.1:PORT/portal/consulta?token=SECRETLEAK..."
$ grep portal server.log
[portal] 127.0.0.1 GET /portal/consulta      <- antes: incluía "?token=SECRETLEAK..."
```

Métodos y rutas:

| Petición | Antes | Después |
|---|---|---|
| `GET /portal/solicitud` | 404 | 404 |
| `POST /` | 404 | 404 |
| `DELETE /portal` | 501 | 501 |
| `OPTIONS /` | 501 | 501 |
| `GET /admin`, `/api/...`, `/docs` | 404 | 404 |

---

## 7. Paquete final

```
$ python scripts/build-termux-package.py      # dos veces consecutivas
3dda7f3b6dd0b10d1fe01a99539603cc7da66c56764a0860f3127e79144b1f89  dist/LIKES999-termux-portal.zip
3dda7f3b6dd0b10d1fe01a99539603cc7da66c56764a0860f3127e79144b1f89  (segundo build)
```

Reproducible: mismo hash en dos builds. Tamaño: 84 929 bytes, 30 archivos.

```
$ cd /tmp/.../likes999-termux-portal && sha256sum -c MANIFEST.txt
... 29 OK, 0 FALLOS
```

---

## 8. Actualización desde Android (Termux), preservando la copia anterior

Copia los comandos tal cual. **No borra** la copia que ya probaste.

```bash
# 1. Ve a tu carpeta personal de Termux
cd ~

# 2. Conserva la copia anterior (renombrada, intacta)
mv likes999-termux-portal likes999-termux-portal-old-$(date +%Y%m%d) 2>/dev/null || true

# 3. Descarga el paquete nuevo (sustituye la URL por la que te indique el operador)
#    Si ya tienes el ZIP en el telefono, salta este paso.
# curl -L -o likes999-termux-portal.zip "URL_DEL_ZIP"

# 4. Comprueba el hash ANTES de extraer (debe coincidir con el de arriba)
sha256sum likes999-termux-portal.zip
#    esperado: 3dda7f3b6dd0b10d1fe01a99539603cc7da66c56764a0860f3127e79144b1f89

# 5. Extrae el paquete nuevo
unzip -o likes999-termux-portal.zip

# 6. Entra y verifica el manifest
cd likes999-termux-portal
sha256sum -c MANIFEST.txt

# 7. Instala dependencias (solo la primera vez; no hace dano repetirlo)
bash install.sh

# 8. Arranca el portal
bash start.sh
```

Abre en el navegador del teléfono: `http://127.0.0.1:8000/`

Para verificar y luego detener:

```bash
bash selftest.sh     # debe decir: 26 ok, 0 fallos
bash status.sh       # paginas publicas 200, rutas admin 404
bash stop.sh
```

Si algo va mal y quieres volver atrás:

```bash
cd ~ && rm -rf likes999-termux-portal && \
  mv likes999-termux-portal-old-* likes999-termux-portal
```

---

## 9. Limitaciones de esta ejecución

1. La instalación física en el Redmi la hace el usuario; aquí no hay dispositivo.
2. No se ejecutó ningún proveedor real: no existe uno autorizado.
3. `ruff`, `mypy`, `flake8`, `pip-audit` y `shellcheck` no estaban instalados.
4. La suite no cubre el backend completo con bandit (`backend/tests`, `android/`).
5. Las 26 comprobaciones del self-test acreditan el comportamiento probado, no
   una auditoría de seguridad completa ni la capacidad de enviar likes.
