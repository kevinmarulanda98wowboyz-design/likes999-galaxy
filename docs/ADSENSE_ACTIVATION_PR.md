# PR preparado: activar AdSense en GRIID

> Borrador local. **No se ha hecho push, merge ni despliegue.** El PR real se
> abre solo cuando el propietario lo autorice.

## Título

`feat(ads): named AdSense slots, CSP fix, and activation guide`

## Base / cabeza

- Base: `main`
- Cabeza: `feat/griid-monetization-plan`
- Commits: `055430a`, `5c682ab`, `d1fa1d0`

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
- Aclara en el modal de créditos que el reproductor es un simulador sin
  proveedor de anuncios conectado.
- No activa vídeo recompensado, no acredita monedas y no toca pagos, retiros ni
  saldos reales.

## Pruebas incluidas en el PR

- `backend/tests/test_adsense_integration.py`:
  - loader exactamente una vez en páginas públicas;
  - cero loader en admin, cuenta, planes y portal;
  - CSP clásica y React con `ep1.adtrafficquality.google`;
  - `ads.txt`;
  - unidad ausente sin ID y unidad en flujo con ID;
  - independencia de las cinco ubicaciones;
  - página de resultado con su slot.
- `backend/tests/test_m86_accounts_credits.py`: aviso de simulador.
- Suites focalizadas ejecutadas en local: AdSense, M76, M83, M85, M86, M70,
  M89, M90, M95, M97 y video feed.
- `npm run build` (TypeScript + Vite): OK.
- `bandit` sobre los archivos backend modificados: 0 hallazgos.
- Evidencia y capturas: `docs/evidence/adsense/`.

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
git push -u origin feat/griid-monetization-plan

# 2) Abrir el PR
gh pr create \
  --repo kevinmarulanda98wowboyz-design/likes999-galaxy \
  --base main \
  --head feat/griid-monetization-plan \
  --title "feat(ads): named AdSense slots, CSP fix, and activation guide" \
  --body-file docs/ADSENSE_ACTIVATION_PR.md

# 3) Tras merge y CI verde, desplegar solo el backend según el flujo del VPS.
#    No usar deployctl a ciegas ni reiniciar otros servicios.
```

No se debe desplegar hasta tener los IDs reales y la cuenta/dominio aprobados;
sin ellos el código es seguro pero no genera ingresos.
