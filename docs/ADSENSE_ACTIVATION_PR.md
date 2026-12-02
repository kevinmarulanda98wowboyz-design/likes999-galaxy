# PR: integrar AdSense limpio en GRIID

> Documento de soporte del PR `feat/adsense-clean`. **No se ha hecho merge ni
> despliegue.** Los IDs reales de AdSense siguen pendientes.

## Título

`feat: integrate clean Google AdSense implementation`

## Base / cabeza

- Base: `main` (`b4fc03e`)
- Cabeza: `feat/adsense-clean`
- Origen selectivo: `7ad9305`, `055430a`, `d1fa1d0`, `939d97c`
- Fuera del PR: Wallet 2.0, Rewards/GAM SSV, AdMob y Adsterra

## Resumen

- Añade cinco ubicaciones manuales de AdSense, independientes y apagadas por
  defecto, en `/galaxy`, resultado de `/galaxy/solicitud`, `/consulta`,
  `/comunidad` y `/directorio`.
- Sin un `data-ad-slot` numérico válido no se emite ni el contenedor: no hay
  huecos por IDs pendientes.
- Mantiene las unidades en flujo normal, etiquetadas `Publicidad`, sin pop-up,
  sin capa flotante y sin refresco automático.
- Añade el loader de AdSense a la página de resultado y la ruta
  `/galaxy/solicitud` a la allowlist CSP.
- Corrige la CSP tras reproducir en Chromium un bloqueo real del beacon
  `ep1.adtrafficquality.google`; añade `ep1`/`ep2` y los hosts auxiliares de
  Google. No abre `https:` ni `unsafe-inline` para scripts.
- No activa vídeo recompensado, no acredita monedas y no toca pagos, retiros ni
  saldos reales.
- No incorpora Wallet, Rewards/GAM SSV, AdMob ni Adsterra.
- **Alcance exacto:** el loader y los hosts publicitarios de la CSP se limitan a
  `/galaxy`, `/galaxy/solicitud`, `/consulta`, `/comunidad` y `/directorio`.
  `/v2`, `/explorar`, `/perfiles`, `/soporte`, `/buscar`, `/herramientas` y
  `/u/*` no cargan el loader ni reciben hosts de AdSense. El shell React `/v2`
  conserva su `V2_CSP` original.

## Correcciones de CI

- El job `Backend tests` ahora instala Node, ejecuta `npm ci` y
  `npm run build` en `frontend/`, y verifica que exista
  `frontend/dist/index.html` **antes** de pytest. Así `/v2` no devuelve 503 por
  falta de build; no se ignora ni se simula la prueba.
- `scripts/build-termux-package.py` incluye `app/adsense.py` en `APP_MODULES`.
  `chrome.py` lo importa, y sin ese archivo el paquete extraído no arrancaba.

## Pruebas incluidas en el PR

- `backend/tests/test_adsense_integration.py`:
  - loader exactamente una vez en las cinco ubicaciones;
  - cero loader en admin, cuenta, planes, portal, `/explorar`, `/perfiles`,
    `/soporte`, `/buscar`, `/herramientas` y `/v2`;
  - CSP clásica con `ep1.adtrafficquality.google` solo en las cinco rutas;
  - `/v2` conserva su CSP original sin hosts de AdSense;
  - `ads.txt`;
  - unidad ausente sin ID y unidad en flujo con ID;
  - independencia de las cinco ubicaciones;
  - página de resultado con su slot.
- `backend/tests/test_m76_visual_ads.py`: contrato de anuncios en flujo normal.
- `backend/tests/test_m115_root_stitch_entry.py`: shell `/v2` servido con su
  CSP original.
- `backend/tests/test_m18_termux_kit.py`: paquete extraído arranca y sirve el
  portal público.
- Resultado local: **69 passed** en
  `test_adsense_integration.py`, `test_m76_visual_ads.py`,
  `test_m115_root_stitch_entry.py` y `test_m18_termux_kit.py`.
- Frontend: `npm run build` OK; nueve suites node (`ux`, `video`, `story`,
  `music`, `rights`, `overlay`, `media`, `native`, `paging`) con **0 fallos**.
- Bandit: **0 hallazgos medio/alto**; 35 bajos conocidos, rc=0.
- Evidencia y capturas: `docs/evidence/adsense/`.

No se validó llenado real de anuncios, aprobación de cuenta ni ingresos: eso
depende de la cuenta de AdSense y de los IDs reales.

## Variables necesarias (no son secretos)

| Variable | Página | Formato |
| --- | --- | --- |
| `LIKES999_ADSENSE_SLOT_GALAXY_TOP` | `/galaxy` | horizontal |
| `LIKES999_ADSENSE_SLOT_GALAXY_RESULT` | resultado de `/galaxy/solicitud` | rectangle |
| `LIKES999_ADSENSE_SLOT_COMUNIDAD_FOOTER` | `/comunidad` | horizontal |
| `LIKES999_ADSENSE_SLOT_CONSULTA_FOOTER` | `/consulta` | horizontal |
| `LIKES999_ADSENSE_SLOT_DIRECTORIO_FOOTER` | `/directorio` | horizontal |

Cada valor es el `data-ad-slot` numérico del bloque manual creado en AdSense.
No se inventa ninguno. Si una variable falta o no es numérica, esa ubicación no
se renderiza.

## Qué falta para producción

1. Que la cuenta `ca-pub-4628365603985976` esté aprobada y `griid.online`
   verificado en AdSense.
2. Crear los cinco bloques manuales y copiar sus IDs.
3. Configurar las cinco variables en el entorno de producción.
4. Decidir si se apaga **Auto ads** en la cuenta; el código no lo activa.
5. Configurar consentimiento/CMP si corresponde por región.
6. Reiniciar solo `likes999-backend` para que lea las variables nuevas.

## Procedimiento seguro cuando se autorice

```bash
# 1) Publicar la rama (solo con autorización expresa)
git push -u origin feat/adsense-clean

# 2) Abrir el PR
gh pr create \
  --repo kevinmarulanda98wowboyz-design/likes999-galaxy \
  --base main \
  --head feat/adsense-clean \
  --title "feat: integrate clean Google AdSense implementation" \
  --body-file docs/ADSENSE_ACTIVATION_PR.md

# 3) Tras merge y CI verde, desplegar solo el backend según el flujo del VPS.
#    No usar deployctl a ciegas ni reiniciar otros servicios.
```

No se debe desplegar hasta tener los IDs reales y la cuenta/dominio aprobados;
sin ellos el código es seguro pero no genera ingresos.
