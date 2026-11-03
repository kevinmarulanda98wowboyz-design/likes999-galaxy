"""Capa visual social (M104): Comunidad y Perfil de elite.

El mismo pase de acabado que ``premium_panels``, aplicado a las dos superficies
de comunidad: el feed (``/`` y ``/comunidad``) y el perfil (``/cuenta/perfil``).
Vive en su propio modulo, sin importar nada, para que ``chrome`` lo incruste al
final de la hoja unica sin crear un ciclo.

Reglas que respeta
------------------
* **CSS puro.** Las pestanas se resuelven con ``<input type="radio">`` nativos y
  ``:checked``, o con enlaces reales cuando cambian de ruta. Nada de
  ``role="tab"`` sobre elementos que no lo son: un control real se recorre con
  el teclado y el lector de pantalla lo anuncia.
* **Nada que aparentar.** El perfil no pinta una presencia que no se mide: el
  chip de estado dice "Sesion activa", que es un hecho (hay sesion), no un
  "en linea" inventado. La vitrina solo muestra logros que existen en la base;
  sin logros, lo declara.
* **Nada externo.** Ni fuente, ni imagen, ni ``@import``.

Todo lo que se mueve se apaga con ``prefers-reduced-motion``.
"""

SOCIAL_CSS = r"""
/* ======================================================================
   COMUNIDAD — pestanas de feed con indicador deslizante
   Son enlaces reales (cambian de ruta), asi que el indicador se coloca con
   ``:has()`` sobre la pestana activa, no con JavaScript.
   ====================================================================== */
.ctabs{
  position:relative;display:inline-grid;grid-auto-flow:column;grid-auto-columns:1fr;
  gap:0;padding:4px;margin:2px 0 16px;border-radius:999px;
  border:1px solid var(--gx-line,rgba(230,193,105,.20));
  background:linear-gradient(180deg,rgba(28,29,36,.72),rgba(12,13,17,.82));
  -webkit-backdrop-filter:blur(12px) saturate(150%);
  backdrop-filter:blur(12px) saturate(150%);
  box-shadow:0 16px 40px -30px rgba(0,0,0,.95)}
.ctabs .ctink{
  position:absolute;top:4px;bottom:4px;left:4px;
  width:calc((100% - 8px) / 2);border-radius:999px;pointer-events:none;
  background:linear-gradient(180deg,rgba(230,193,105,.30),rgba(230,193,105,.13));
  border:1px solid rgba(230,193,105,.5);
  box-shadow:0 0 20px -6px rgba(230,193,105,.75),inset 0 1px 0 rgba(255,246,216,.24);
  transition:transform .36s var(--ease,cubic-bezier(.22,.61,.36,1))}
/* La segunda pestana activa mueve el indicador. Se usa ``:last-child`` y no
   ``:nth-child`` porque el indicador ocupa el primer hijo y desplazaria el
   indice. ``:has`` ya se usa en el tema (``.gx-hero:has(...)``), asi que no abre
   ninguna dependencia nueva. */
.ctabs:has(.ctab:last-child.on) .ctink{transform:translateX(100%)}
.ctabs .ctab{
  position:relative;z-index:1;display:inline-flex;align-items:center;gap:8px;
  justify-content:center;padding:9px 18px;border-radius:999px;
  font-size:13px;font-weight:800;letter-spacing:.03em;text-decoration:none;
  color:var(--gx-dim2,#b3a892);white-space:nowrap;
  transition:color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.ctabs .ctab:hover{color:var(--gx-txt,#efe8d8)}
.ctabs .ctab.on{color:#fff3d4}
.ctabs .ctab svg{width:16px;height:16px}
.ctabs .ctab .ctdot{
  width:7px;height:7px;border-radius:50%;background:#4fd1a5;flex:none;
  box-shadow:0 0 8px 1px rgba(79,209,165,.85);
  animation:ctPulse 2.6s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
@keyframes ctPulse{0%,100%{opacity:1}50%{opacity:.35}}

/* --- Feed oficial: tarjetas con filo neon y destellos purpuras --------- */
/* Solo se aplica a las publicaciones de cuentas verificadas. El filo es un
   degradado dorado y el fondo suma un halo purpura en la esquina, para que un
   comunicado de la casa se distinga de un posteo de jugador de un vistazo. */
.gx-post.gx-post-off{
  border-color:rgba(230,193,105,.5);
  background:
    radial-gradient(120% 120% at 100% 0%,rgba(140,100,220,.16),transparent 58%),
    var(--gx-card,rgba(24,25,31,.62));
  box-shadow:0 22px 52px -34px rgba(0,0,0,.98),
    0 0 34px -14px rgba(230,193,105,.4)}
.gx-post.gx-post-off::before{
  content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
  padding:1px;
  background:linear-gradient(135deg,rgba(255,236,158,.75),transparent 42%,
    transparent 58%,rgba(185,140,255,.6));
  -webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);
  -webkit-mask-composite:xor;
  mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);
  mask-composite:exclude}

/* --- Insignia holografica ------------ */
/* Banda de color que se desplaza por dentro del sello. Se anima el
   ``background-position``, que no refluye el layout. */
.gx-official{
  position:relative;overflow:hidden;
  background-image:linear-gradient(100deg,
    rgba(230,193,105,.20),rgba(185,140,255,.34) 38%,
    rgba(124,192,255,.3) 62%,rgba(230,193,105,.2));
  background-size:220% 100%;
  box-shadow:inset 0 1px 0 rgba(255,246,216,.22);
  animation:holoShift 6.5s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
@keyframes holoShift{
  0%{background-position:0% 50%}
  50%{background-position:100% 50%}
  100%{background-position:0% 50%}}

/* --- Barra de interacciones: lineal y completa ------------------------- */
/* La barra ya era una fila; ahora reparte el ancho y separa el grupo de
   acciones del extremo derecho (guardar/compartir) para que no se apelmacen. */
.gx-post .gx-actions{gap:8px}
.gx-post .gx-actions .gx-act,
.gx-post .gx-actions .gx-shareform,
.gx-post .gx-actions .gx-saveform{margin:0}
/* Latido del Me gusta cuando ya esta puesto: refuerza que la accion quedo. */
.gx-like.on svg{animation:gxbeat 2.4s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
@keyframes gxbeat{0%,100%{transform:scale(1)}12%{transform:scale(1.22)}24%{transform:scale(1)}}
.gx-like.gx-busy svg{animation:gxpulse .9s ease-in-out infinite}
/* El contador va en cifras tabulares para que no baile al cambiar de valor. */
.gx-post .gx-count{font-variant-numeric:tabular-nums}

/* ======================================================================
   PERFIL DE ELITE — banner HUD, vitrina de logros y pestanas
   ====================================================================== */

/* --- Banner con patrones HUD ------------ */
/* Rejilla tecnica y esquinas de mira sobre la portada, sin tocar la imagen.
   ``mix-blend-mode:screen`` deja ver la foto por debajo. */
.pfcover .pfhud{
  position:absolute;inset:0;pointer-events:none;z-index:2;
  background-image:
    linear-gradient(rgba(230,193,105,.10) 1px,transparent 1px),
    linear-gradient(90deg,rgba(230,193,105,.10) 1px,transparent 1px);
  background-size:44px 44px,44px 44px;
  mix-blend-mode:screen;
  -webkit-mask:linear-gradient(180deg,rgba(0,0,0,.9),transparent 78%);
  mask:linear-gradient(180deg,rgba(0,0,0,.9),transparent 78%)}
.pfcover .pfhud::before,
.pfcover .pfhud::after{
  content:"";position:absolute;width:26px;height:26px;
  border:2px solid rgba(255,236,158,.75)}
.pfcover .pfhud::before{left:12px;top:12px;border-right:0;border-bottom:0}
.pfcover .pfhud::after{right:12px;top:12px;border-left:0;border-bottom:0}

/* --- Anillo de luz neon del avatar ------------ */
.pfav::after{
  content:"";position:absolute;inset:-4px;border-radius:50%;pointer-events:none;
  background:conic-gradient(from 0deg,rgba(230,193,105,0),#ffeec6 40deg,
    rgba(230,193,105,0) 130deg,rgba(185,140,255,.7) 240deg,rgba(230,193,105,0) 340deg);
  filter:blur(.4px) drop-shadow(0 0 10px rgba(230,193,105,.7));
  -webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 3px),#000 calc(100% - 3px));
  mask:radial-gradient(farthest-side,transparent calc(100% - 3px),#000 calc(100% - 3px));
  animation:pfRing 7s linear infinite}
@property --pfring{syntax:"<angle>";inherits:false;initial-value:0deg}
@keyframes pfRing{to{transform:rotate(360deg)}}

/* --- Chip de sesion ------------ */
/* Dice lo que es cierto: hay una sesion abierta ahora mismo. No es una
   presencia social inventada. */
.pfsession{
  display:inline-flex;align-items:center;gap:7px;margin:10px 0 0;
  padding:5px 12px;border-radius:999px;font-size:11.5px;font-weight:750;
  letter-spacing:.03em;color:#bfe9d6;
  border:1px solid rgba(79,209,165,.42);background:rgba(79,209,165,.1)}
.pfsession .pfsdot{
  width:8px;height:8px;border-radius:50%;background:#4fd1a5;
  box-shadow:0 0 9px 1px rgba(79,209,165,.9);
  animation:ctPulse 2.6s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}

/* --- Vitrina de logros (Trophies Case) ------------ */
.pftrophy{
  display:grid;grid-template-columns:repeat(auto-fill,minmax(112px,1fr));
  gap:12px;margin-top:4px}
.pftc{
  position:relative;display:flex;flex-direction:column;align-items:center;gap:8px;
  padding:15px 10px 13px;border-radius:15px;text-align:center;
  border:1px solid var(--gx-line-soft,rgba(255,255,255,.09));
  background:linear-gradient(180deg,rgba(255,255,255,.05),rgba(10,11,14,.42));
  transition:transform var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
    border-color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
    box-shadow var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.pftc:hover,.pftc:focus-visible{
  transform:translateY(-4px);border-color:rgba(230,193,105,.5);
  box-shadow:0 26px 50px -32px rgba(0,0,0,.98),
    0 0 30px -12px rgba(230,193,105,.55)}
.pftc .pftc-ic{
  display:grid;place-items:center;width:52px;height:52px;border-radius:50%;
  border:1px solid rgba(230,193,105,.45);
  background:linear-gradient(150deg,rgba(255,233,184,.22),rgba(230,193,105,.05));
  box-shadow:inset 0 1px 0 rgba(255,246,216,.26);
  color:var(--gold2,#e6c169)}
.pftc .pftc-ic svg{width:26px;height:26px}
.pftc .pftc-nm{font-size:12px;font-weight:750;line-height:1.3;color:#f2e7cb}
.pftc .pftc-ds{font-size:11px;line-height:1.35;color:var(--gx-dim3,#8a8070)}
/* Variante para las coronas del Salon de la Fama: tono mas rico. */
.pftc.crown{border-color:rgba(230,193,105,.55);
  background:linear-gradient(180deg,rgba(230,193,105,.14),rgba(16,14,10,.5))}
.pftc.crown .pftc-ic{
  background:linear-gradient(150deg,#fff2d2,#e6c169 55%,#c9a34d);
  color:#241a02;border-color:rgba(255,246,216,.7);
  box-shadow:0 12px 26px -14px rgba(230,193,105,.9),
    inset 0 1px 0 rgba(255,255,255,.6)}

/* Tooltip de cristal: aparece al posar el raton o al enfocar la celda. */
.pftc[data-tip]{cursor:help}
.pftc[data-tip]::after{
  content:attr(data-tip);position:absolute;left:50%;bottom:calc(100% + 10px);
  z-index:30;width:max-content;max-width:220px;
  transform:translateX(-50%) translateY(4px);opacity:0;pointer-events:none;
  padding:9px 12px;border-radius:12px;text-align:left;
  font-size:11.5px;line-height:1.45;font-weight:600;color:#f4ecd8;
  background:linear-gradient(180deg,rgba(34,32,26,.97),rgba(14,14,17,.99));
  border:1px solid rgba(230,193,105,.42);
  box-shadow:0 20px 44px -24px rgba(0,0,0,.98),
    inset 0 1px 0 rgba(255,246,216,.16);
  -webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);
  transition:opacity var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
    transform var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.pftc[data-tip]:hover::after,.pftc[data-tip]:focus-visible::after{
  opacity:1;transform:translateX(-50%) translateY(0)}

/* --- Pestanas de contenido del perfil ------------ */
/* Radios nativos ocultos + indicador deslizante, igual que el filtro del
   Historial: se navega con el teclado y no necesita script. */
.pftabs{margin-top:6px}
.pfbar{
  position:relative;display:grid;grid-template-columns:repeat(3,1fr);gap:0;
  padding:4px;border-radius:999px;
  border:1px solid var(--gx-line-soft,rgba(255,255,255,.09));
  background:linear-gradient(180deg,rgba(28,29,36,.66),rgba(12,13,17,.8))}
.pfbar .pfink{
  position:absolute;top:4px;bottom:4px;left:4px;
  width:calc((100% - 8px) / 3);border-radius:999px;
  background:linear-gradient(180deg,rgba(230,193,105,.28),rgba(230,193,105,.12));
  border:1px solid rgba(230,193,105,.45);
  box-shadow:0 0 18px -6px rgba(230,193,105,.6),inset 0 1px 0 rgba(255,246,216,.22);
  transition:transform .34s var(--ease,cubic-bezier(.22,.61,.36,1))}
.pfbar .pftab{
  position:relative;z-index:1;display:grid;place-items:center;cursor:pointer;
  padding:9px 8px;border-radius:999px;font-size:12.5px;font-weight:800;
  color:var(--gx-dim2,#b3a892);
  transition:color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.pfbar .pftab:hover{color:var(--gx-txt,#efe8d8)}
#pft-posts:checked ~ .pfbar .pfink{transform:translateX(0)}
#pft-clips:checked ~ .pfbar .pfink{transform:translateX(100%)}
#pft-act:checked ~ .pfbar .pfink{transform:translateX(200%)}
#pft-posts:checked ~ .pfbar label[for="pft-posts"],
#pft-clips:checked ~ .pfbar label[for="pft-clips"],
#pft-act:checked ~ .pfbar label[for="pft-act"]{color:#fff3d4}
#pft-posts:focus-visible ~ .pfbar label[for="pft-posts"],
#pft-clips:focus-visible ~ .pfbar label[for="pft-clips"],
#pft-act:focus-visible ~ .pfbar label[for="pft-act"]{
  outline:2px solid var(--goldw,#e6c169);outline-offset:2px}
/* Solo se pinta el panel elegido. */
.pfpane{display:none;margin-top:14px;
  animation:pfFade .3s var(--ease,cubic-bezier(.22,.61,.36,1))}
#pft-posts:checked ~ .pfpane[data-pane="posts"],
#pft-clips:checked ~ .pfpane[data-pane="clips"],
#pft-act:checked ~ .pfpane[data-pane="act"]{display:block}
@keyframes pfFade{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}

@media(max-width:560px){
  .ctabs{display:grid;grid-auto-flow:row;grid-auto-columns:auto;width:100%}
  .ctabs .ctink{display:none}
  .ctabs .ctab.on{background:linear-gradient(180deg,rgba(230,193,105,.22),rgba(230,193,105,.09))}
  .pftrophy{grid-template-columns:repeat(auto-fill,minmax(96px,1fr))}
}

@media(prefers-reduced-motion:reduce){
  .ctabs .ctink,.pfbar .pfink{transition:none}
  .ctabs .ctab .ctdot,.pfsession .pfsdot,.gx-official,.pfav::after,
  .gx-like.on svg{animation:none}
  .pftc,.pftc:hover,.pftc:focus-visible{transform:none}
  .pfpane{animation:none}
  .pftc[data-tip]::after{transition:none}
}
"""

__all__ = ["SOCIAL_CSS"]
