# GRIID Design Tokens

La fuente CSS central sigue siendo `src/styles/tokens/tokens.css`. No se crea un segundo `:root` global.

## Evidencia

- Colores, tipografía, spacing, radios y navegación: maestros Stitch `1._inicio`, `2._comunidad`, `3._explorar`, `10._cuenta` y P1-A.
- Header: 64 px, logo 32 px, acciones 44 px, fondo `rgba(14,14,18,.9)`, blur 20 px.
- BottomNav: 64 px + `env(safe-area-inset-bottom)`, cinco destinos, `(+)` 56 px elevado 16 px.
- Superficies: `#131315`, `#0E0E10`, `#1C1B1D`, `#201F21`, `#2A2A2C`, `#353437`, `#39393B`.
- Acentos: `#FFC174`, `#F59E0B`, `#D0BCFF`, `#54DDFC`, `#FFB4AB`.
- Radios: 4, 8, 12, 16, 9999 px.
- Touch target: 48 px.

## Provisional

- `--griid-text-muted: #8e8a93` aparece en P1-A, no en todos los maestros. Pendiente de confirmación.
- Los breakpoints `480/768/1024` son defaults de arquitectura, no valores extraídos de Stitch.
- El fallback de safe area se deja en `0px` porque el HTML maestro usa `env(safe-area-inset-bottom, 0px)`. En Android se debe probar con inset real.
