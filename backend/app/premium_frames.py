"""Capa visual de los marcos de avatar (M106): jerarquia geometrica.

El mismo pase de acabado que ``premium_aaa`` y ``premium_social``, aplicado a
los marcos de recompensa. Los tres marcos que se ganan dejan de compartir la
forma circular y evolucionan en geometria, para que el ojo distinga de un
vistazo el rango que lleva cada persona:

* **Semanal** -- hexagono tecnico (cristal estructurado).
* **Mensual** -- octagono biselado (escudo de doble filo brillante).
* **Gran Maestro** -- estrella geometrica facetada con nucleo de oro y purpura.

Como funciona
-------------
El color del aro sigue siendo un dato de la coleccion (``frame_style`` lo pinta
en el ``style`` inline del contenedor, y las pruebas lo fijan). Esta capa **no**
lo repinta: anade una placa geometrica detras del avatar con ``::before`` y
``clip-path``, mas un pulso de luz y una rotacion lenta. El contenedor del
avatar recibe ``data-frame="<clave>"`` desde el servidor; sin ese atributo no
se pinta nada, asi que los marcos planos (Obsidiana, Brasa, Neon) quedan
intactos.

Reglas que respeta
------------------
* **CSS puro.** Sin JavaScript, sin imagen, sin ``@import``. La forma es un
  ``polygon()`` y el brillo, un ``drop-shadow`` que sigue la silueta.
* **Nada que aparentar.** La placa es un adorno del marco que la persona ya
  tiene: no promete ningun estado que la base no haya concedido.
* **Accesibilidad.** Todo lo que se mueve se apaga con
  ``prefers-reduced-motion``: la forma se mantiene, la animacion no.
"""

FRAMES_CSS = r"""
/* ------------
   Formas. Cada clave de marco de recompensa declara su silueta una sola vez en
   ``--fr-shape``; la placa, la muestra del selector y la vista previa de la
   guia consumen esa variable, de modo que las tres no puedan divergir.
   ------------ */
[data-frame="semanal"]{
  --fr-shape:polygon(50% 0%,100% 25%,100% 75%,50% 100%,0% 75%,0% 25%);
  --fr-glow:rgba(199,211,227,.62);
  --fr-plate:conic-gradient(from 210deg,#f4f7fb,#9aa8bb,#e8eef6,#7f8da0,#f4f7fb)}
[data-frame="mensual"]{
  --fr-shape:polygon(29% 0%,71% 0%,100% 29%,100% 71%,71% 100%,29% 100%,0% 71%,0% 29%);
  --fr-glow:rgba(230,193,105,.68);
  --fr-plate:conic-gradient(from 150deg,#FFD98A,#0E8A6A,#4FD1A5,#E6C169,#FFD98A)}
[data-frame="granmaestro"]{
  --fr-shape:polygon(50% 0%,59.2% 27.8%,85.4% 14.6%,72.2% 40.8%,100% 50%,
    72.2% 59.2%,85.4% 85.4%,59.2% 72.2%,50% 100%,40.8% 72.2%,14.6% 85.4%,
    27.8% 59.2%,0% 50%,27.8% 40.8%,14.6% 14.6%,40.8% 27.8%);
  --fr-glow:rgba(185,140,255,.9);
  --fr-plate:conic-gradient(from 120deg,#FFD98A,#B98CFF,#6C4BD6,#FFC94D,#B98CFF)}

/* La placa geometrica vive detras del avatar. El contenedor se convierte en su
   propio contexto de apilado para que la placa no se escape a la tarjeta que lo
   contiene, y el avatar (el ``svg`` o las iniciales) sube por encima. */
.gx-av[data-frame],.gx-cav[data-frame],.hof-av[data-frame],.dcard-av[data-frame],
.pfav[data-frame]{position:relative}
.gx-av[data-frame]::before,.gx-cav[data-frame]::before,.hof-av[data-frame]::before,
.dcard-av[data-frame]::before,.pfav[data-frame]::before{
  content:"";position:absolute;inset:-5px;z-index:0;pointer-events:none;
  clip-path:var(--fr-shape);background:var(--fr-plate);
  filter:drop-shadow(0 0 10px var(--fr-glow));
  animation:frPulse 3.6s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
.gx-av[data-frame]>.avsvg,.gx-av[data-frame]>[class$="-ini"],
.gx-cav[data-frame]>.avsvg,.gx-cav[data-frame]>[class$="-ini"],
.hof-av[data-frame]>.avsvg,.hof-av[data-frame]>[class$="-ini"],
.dcard-av[data-frame]>.avsvg,.dcard-av[data-frame]>[class$="-ini"],
.pfav[data-frame]>.avsvg{position:relative;z-index:1}
/* El directorio recortaba el avatar con ``overflow:hidden``; la placa tiene que
   salir del contenedor, y el avatar ya viene recortado en circulo por el propio
   SVG, asi que no hace falta el recorte de la caja. */
.dcard-av[data-frame]{overflow:visible}

/* El Gran Maestro gira despacio: la estrella facetada detras de un avatar
   circular lee como un nucleo cibernetico en marcha, no como un giro brusco. */
[data-frame="granmaestro"]::before{animation:frPulse 3.2s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite,
  frSpin 18s linear infinite}

/* Muestra del selector de marcos y vista previa de la guia: aqui la silueta se
   aplica al propio elemento, porque no hay avatar que tapar el centro. */
.avfrm[data-frame]{clip-path:var(--fr-shape)}
.fguide-ring[data-frame]{clip-path:var(--fr-shape);
  background:var(--fr-plate);
  filter:drop-shadow(0 0 12px var(--fr-glow));
  animation:frPulse 3.6s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
.fguide-item[data-frame="granmaestro"] .fguide-ring{
  animation:frPulse 3.2s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite,
    frSpin 18s linear infinite}

/* Los PNG premium normalizan su hueco interior al 50% del lienzo: el arte se
   superpone al avatar al doble de su tamano, nunca se recorta ni se deforma. */
body[data-noir] [data-frame^="v2-premium-"]::after{inset:-50%}
.avfrm[data-frame^="v2-premium-"]{clip-path:none;background:var(--frame-art) center/contain no-repeat}
.avfrm[data-frame^="v2-premium-"] .avfrm-in{display:none}

@keyframes frPulse{0%,100%{opacity:.82}50%{opacity:1}}
@keyframes frSpin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}

/* Hover reactivo: al posar el raton sobre la tarjeta que contiene el avatar, el
   marco se enciende. Es un realce, no un cambio de estado. */
.gx-post:hover .gx-av[data-frame]::before,
.dcard:hover .dcard-av[data-frame]::before,
.hof-row:hover .hof-av[data-frame]::before{
  filter:drop-shadow(0 0 16px var(--fr-glow));opacity:1}

/* ------------
   Tarjeta "Pase Epico semanal" (Inicio). Sustituye al ``.appcard`` generico:
   fondo obsidiana con cristal profundo, cabecera HUD con retícula, trono del
   lider con avatar en marco geometrico y corona flotante, y metricas en
   pastillas de cristal. Todo se apaga con ``prefers-reduced-motion``.
   ------------ */
.wkpass{position:relative;overflow:hidden;border-radius:var(--r-xl,26px);
  padding:18px 16px 16px;isolation:isolate;
  background:linear-gradient(168deg,rgba(30,28,22,.92),rgba(10,11,14,.96) 62%);
  border:1px solid rgba(230,193,105,.22);
  box-shadow:var(--sh-2,0 30px 70px -34px rgba(0,0,0,.98)),
    var(--sh-in,inset 0 1px 0 rgba(255,255,255,.055)),
    0 0 0 1px rgba(255,255,255,.02)}
.wkpass::before{content:"";position:absolute;inset:0;z-index:-1;pointer-events:none;
  background-image:
    linear-gradient(rgba(230,193,105,.05) 1px,transparent 1px),
    linear-gradient(90deg,rgba(230,193,105,.05) 1px,transparent 1px);
  background-size:24px 24px;
  -webkit-mask-image:radial-gradient(120% 90% at 50% 0%,#000 26%,transparent 76%);
  mask-image:radial-gradient(120% 90% at 50% 0%,#000 26%,transparent 76%)}
.wkpass::after{content:"";position:absolute;top:-70px;right:-60px;width:200px;height:200px;
  z-index:-1;pointer-events:none;border-radius:50%;
  background:radial-gradient(circle,rgba(230,193,105,.20),transparent 66%)}
.wkpass-hud{position:relative;margin-bottom:14px}
.wkpass-kicker{display:inline-block;margin-bottom:6px;font-family:var(--fcond);
  font-size:11px;font-weight:700;letter-spacing:.22em;text-transform:uppercase;
  color:var(--goldw)}
.wkpass-hud h2{margin:0;font-family:var(--fcond);font-size:26px;line-height:1;
  color:var(--ink);letter-spacing:.01em}
.wkpass-headline{margin:6px 0 0;font-size:13px;color:var(--dim)}
.wkpass-lead{margin:0 0 14px;font-size:13.5px;line-height:1.55;color:var(--dim)}
.wkpass-throne{position:relative;display:flex;flex-direction:column;align-items:center;
  gap:4px;padding:18px 12px 16px;margin-bottom:14px;border-radius:20px;
  background:linear-gradient(180deg,rgba(230,193,105,.10),rgba(12,13,17,.5));
  border:1px solid rgba(230,193,105,.24);
  backdrop-filter:blur(14px) saturate(1.2);-webkit-backdrop-filter:blur(14px) saturate(1.2)}
.wkpass-throne::after{content:"";position:absolute;inset:auto 22% 0;height:1px;
  background:linear-gradient(90deg,transparent,rgba(230,193,105,.5),transparent)}
.wkpass-crown{display:grid;place-items:center;width:30px;height:30px;
  color:var(--elite,#FFD700);filter:drop-shadow(0 0 10px rgba(255,215,0,.6));
  animation:frPulse 3s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
.wkpass-crown svg{width:22px;height:22px}
.wkpass-av{position:relative;display:grid;place-items:center;width:72px;height:72px}
.wkpass-av .avsvg{width:72px;height:72px}
.wkpass-av.off{color:var(--dim2);border-radius:50%;
  border:1px dashed rgba(230,193,105,.3)}
.wkpass-av.off svg{width:30px;height:30px}
.wkpass-crown.off{color:var(--dim2);filter:none;animation:none}
.wkpass-name{margin:6px 0 0;font-family:var(--fcond);font-size:20px;color:var(--ink)}
.wkpass-likes{margin:0;font-size:12.5px;color:var(--dim)}
.wkpass-likes b{color:var(--goldw);font-weight:800}
.wkpass-metrics{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px}
.wkpass-metric{display:flex;flex-direction:column;gap:5px;padding:12px 13px;
  border-radius:15px;background:rgba(20,21,26,.72);
  border:1px solid var(--line);backdrop-filter:blur(10px);
  -webkit-backdrop-filter:blur(10px)}
.wkpass-metric .k{font-size:11px;letter-spacing:.09em;text-transform:uppercase;
  color:var(--dim2)}
.wkpass-metric .v{font-family:var(--fcond);font-size:26px;font-weight:800;
  color:var(--ink);font-variant-numeric:tabular-nums}
.wkpass-metric .v.gold{color:var(--goldw)}
.wkpass-when{margin:0 0 12px;font-size:12.5px;color:var(--dim)}
.wkpass-when b{color:var(--goldw)}
.wkpass-cta{display:flex;align-items:center;justify-content:center;gap:8px;
  width:100%;padding:13px 16px;border-radius:14px;font-weight:800;font-size:14.5px;
  color:#231703;text-decoration:none;
  background:var(--grad-button,linear-gradient(180deg,#f6e0a6,#e6c169 48%,#c9a34d));
  box-shadow:0 10px 26px -14px rgba(230,193,105,.7);
  transition:transform var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
    box-shadow var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.wkpass-cta:hover{transform:translateY(-2px);
  box-shadow:0 16px 34px -14px rgba(230,193,105,.85)}
.wkpass-cta:active{transform:translateY(0)}

@media (prefers-reduced-motion:reduce){
  .wkpass-crown{animation:none}
  .wkpass-cta{transition:none}
  .wkpass-cta:hover{transform:none}
}

@media (prefers-reduced-motion:reduce){
  .gx-av[data-frame]::before,.gx-cav[data-frame]::before,.hof-av[data-frame]::before,
  .dcard-av[data-frame]::before,.pfav[data-frame]::before,
  .fguide-ring[data-frame],.fguide-item[data-frame="granmaestro"] .fguide-ring{
    animation:none;opacity:1}
}
"""

__all__ = ["FRAMES_CSS"]
