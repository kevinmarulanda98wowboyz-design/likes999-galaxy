"""CSS del Salon de la Fama y la guia de marcos (M75).

Vive en su propio modulo, sin importar nada, para que ``chrome`` (la hoja
canonica) lo incruste sin crear un ciclo con ``hall_of_fame_page``.
"""

HOF_CSS = """
/* Salon de la Fama: banner Dark & Gold con acentos purpura. */
.hof{margin:0 0 18px}
.hof-banner{position:relative;display:flex;gap:16px;align-items:center;
 padding:18px;border-radius:18px;overflow:hidden;
 background:
  radial-gradient(120% 140% at 88% -20%,rgba(185,140,255,.30),transparent 60%),
  radial-gradient(120% 160% at 0% 120%,rgba(255,201,77,.22),transparent 55%),
  linear-gradient(150deg,#141018,#0b0c11 55%,#16110c);
 border:1px solid rgba(230,193,105,.34);
 box-shadow:0 22px 46px -30px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,241,177,.10)}
/* Destellos "chuzo" morado: haces de luz que barren el banner y dan la
   sensacion de escenario de evento. Son decorativos y se detienen solos si el
   sistema pide menos movimiento. */
.hof-banner::before{content:"";position:absolute;inset:-40% -10%;pointer-events:none;
 background:
  conic-gradient(from 200deg at 78% 0%,rgba(185,140,255,.22),transparent 22%,
   transparent 78%,rgba(255,201,77,.16));
 filter:blur(26px);opacity:.75;animation:hofSweep 9s ease-in-out infinite}
.hof-banner::after{content:"";position:absolute;left:0;right:0;bottom:0;height:1px;
 background:linear-gradient(90deg,transparent,rgba(255,201,77,.55),transparent)}
@keyframes hofSweep{0%,100%{transform:translateX(-4%) rotate(0deg);opacity:.55}
 50%{transform:translateX(4%) rotate(2deg);opacity:.85}}
@media (prefers-reduced-motion:reduce){.hof-banner::before{animation:none}}
.hof-badge{position:relative;flex:0 0 auto;width:96px;height:96px;
 filter:drop-shadow(0 8px 22px rgba(185,140,255,.55))}
.hof-badge-svg{width:100%;height:100%;display:block}
/* El boton de entrada al videoclip: un aro dorado sobre la corona. */
.hof-cta{position:absolute;right:-4px;bottom:-4px;width:34px;height:34px;
 border-radius:50%;display:grid;place-items:center;cursor:pointer;
 color:#1a1305;background:var(--grad-button,#FFC94D);
 border:1px solid rgba(255,241,177,.75);padding:0;
 box-shadow:0 6px 16px -8px rgba(255,201,77,.95);
 transition:transform .18s ease,filter .18s ease}
.hof-cta:hover{transform:scale(1.1);filter:brightness(1.08)}
.hof-cta:focus-visible{outline:2px solid #FFF1B1;outline-offset:2px}
.hof-cta svg{width:15px;height:15px;display:block}
.hof-spark{position:absolute;width:7px;height:7px;border-radius:50%;
 background:#FFF6D8;box-shadow:0 0 12px 3px rgba(255,246,216,.85);
 animation:hofTwinkle 2.6s ease-in-out infinite}
.hof-spark.a{top:6px;left:52px;animation-delay:.1s}
.hof-spark.b{bottom:14px;right:8px;animation-delay:.9s}
.hof-spark.c{bottom:8px;left:14px;animation-delay:1.6s}
@keyframes hofTwinkle{0%,100%{opacity:.25;transform:scale(.7)}
 50%{opacity:1;transform:scale(1.15)}}
@media (prefers-reduced-motion:reduce){.hof-spark{animation:none;opacity:.8}}
.hof-copy{min-width:0}
.hof-kicker{display:inline-block;font-size:10.5px;letter-spacing:.18em;
 text-transform:uppercase;color:#b98cff;font-weight:800}
.hof-copy h3{margin:2px 0 6px;font-size:20px;
 background:linear-gradient(92deg,#FFF1B1,#FFC94D 40%,#E6C169);
 -webkit-background-clip:text;background-clip:text;color:transparent}
.hof-copy p{margin:0;font-size:12.5px;color:var(--dim);line-height:1.5}
.hof-pills{display:flex;flex-wrap:wrap;gap:6px;margin-top:9px}
.hof-pill{font-size:10px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;
 padding:3px 9px;border-radius:999px;color:#ffd98a;
 background:rgba(230,193,105,.10);border:1px solid rgba(230,193,105,.32)}
.hof-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:14px}
@media (max-width:820px){.hof-grid{grid-template-columns:1fr}}
/* Cada columna es una placa de cristal: el fondo translucido deja pasar el halo
   del banner, el desenfoque lo difumina y el borde interior claro simula el
   canto. Antes era un degradado opaco que se leia plano junto al banner. */
.hof-col{position:relative;overflow:hidden;border:1px solid var(--line);
 border-radius:16px;padding:13px;
 background:linear-gradient(180deg,rgba(30,28,22,.72),rgba(10,11,14,.86));
 backdrop-filter:blur(12px) saturate(1.15);
 -webkit-backdrop-filter:blur(12px) saturate(1.15);
 box-shadow:var(--sh-in,inset 0 1px 0 rgba(255,255,255,.05)),
   0 18px 40px -30px rgba(0,0,0,.9)}
.hof-col::before{content:"";position:absolute;inset:0 0 auto;height:2px;
 background:linear-gradient(90deg,transparent,rgba(230,193,105,.5),transparent);
 pointer-events:none}
.hof-col h4{margin:0 0 10px;font-size:13px;display:flex;flex-direction:column;gap:2px}
.hof-sub{font-size:10px;font-weight:600;color:var(--dim2);
 text-transform:uppercase;letter-spacing:.08em}
.hof-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
/* La fila tambien es cristal: fondo translucido con desenfoque para que la
   columna y sus puestos se lean como una sola pieza de vidrio, no como cajas
   opacas apiladas. */
.hof-row{display:flex;align-items:center;gap:9px;padding:7px 8px;border-radius:12px;
 border:1px solid rgba(255,255,255,.06);
 background:linear-gradient(180deg,rgba(255,255,255,.045),rgba(255,255,255,.012));
 backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}
.hof-row.p1{border-color:rgba(255,201,77,.5);
 box-shadow:0 0 0 1px rgba(255,201,77,.18),0 10px 22px -18px rgba(255,201,77,.8)}
.hof-pos{flex:0 0 auto;width:22px;height:22px;border-radius:50%;display:grid;
 place-items:center;font-size:11px;font-weight:900;color:#1a1305;
 background:var(--medal,#8E9BB3);box-shadow:0 0 10px -2px var(--medal,#8E9BB3)}
.hof-av{display:inline-grid;place-items:center;border-radius:50%;flex:0 0 auto}
.hof-who{min-width:0;display:flex;flex-direction:column}
.hof-name{font-size:12.5px;font-weight:800;overflow:hidden;text-overflow:ellipsis;
 white-space:nowrap}
.hof-meta{font-size:10.5px;color:var(--dim)}
.hof-empty{font-size:11.5px;color:var(--dim2);line-height:1.5;padding:6px 2px}

/* --- Podio cinematografico (categoria principal) ------------------------ */
/* El trono del puesto 1 se eleva en el centro absoluto; los puestos 2 y 3 lo
   flanquean con pedestales mas bajos. La elevacion sale de la altura del
   pedestal, no de un margen: la base del podio queda siempre alineada. */
.hof-hero{position:relative;overflow:hidden;margin-top:16px;padding:20px 16px 16px;
 border-radius:20px;
 background:
  radial-gradient(120% 120% at 50% -20%,rgba(185,140,255,.20),transparent 58%),
  radial-gradient(120% 130% at 50% 120%,rgba(255,201,77,.14),transparent 60%),
  linear-gradient(168deg,rgba(26,24,32,.72),rgba(9,10,13,.88));
 border:1px solid rgba(230,193,105,.26);
 backdrop-filter:blur(18px) saturate(130%);
 -webkit-backdrop-filter:blur(18px) saturate(130%);
 box-shadow:0 30px 66px -34px rgba(0,0,0,.98),
  inset 0 1px 0 rgba(255,255,255,.06)}
.hof-hero::before{content:"";position:absolute;inset:0;z-index:0;pointer-events:none;
 background-image:
  linear-gradient(rgba(230,193,105,.05) 1px,transparent 1px),
  linear-gradient(90deg,rgba(230,193,105,.05) 1px,transparent 1px);
 background-size:26px 26px;
 -webkit-mask-image:radial-gradient(120% 80% at 50% 0%,#000 24%,transparent 76%);
 mask-image:radial-gradient(120% 80% at 50% 0%,#000 24%,transparent 76%)}
.hof-hero-head{position:relative;z-index:1;text-align:center;margin-bottom:6px}
.hof-hero-head h4{margin:2px 0 0;font-size:15px;color:#f6e6bd}
.hof-pod{position:relative;z-index:1;list-style:none;margin:14px 0 6px;padding:0;
 display:flex;align-items:flex-end;justify-content:center;gap:14px;
 min-height:200px}
.hof-seat{position:relative;display:flex;flex-direction:column;align-items:center;
 gap:6px;width:min(30%,150px);
 animation:hofRise .55s var(--ease,cubic-bezier(.22,.61,.36,1)) both;
 animation-delay:calc(var(--i,0) * 110ms)}
.hof-seat.s1{order:2}
.hof-seat.s2{order:1}
.hof-seat.s3{order:3}
/* Levitacion en loop: cada asiento flota a su ritmo, con desfase por puesto,
   para que el podio respire sin sincronizarse en un unico gesto. */
.hof-seat:not(.vacant){animation:hofRise .55s var(--ease,cubic-bezier(.22,.61,.36,1)) both,
  hofLevitate 5.2s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite;
 animation-delay:calc(var(--i,0) * 110ms),calc(var(--i,0) * 700ms)}
@keyframes hofLevitate{0%,100%{transform:translateY(0)}
 50%{transform:translateY(-6px)}}
.hof-crown{position:absolute;top:-16px;left:50%;transform:translateX(-50%);
 width:26px;height:26px;display:grid;place-items:center;z-index:2;
 color:var(--elite,#FFD700);
 filter:drop-shadow(0 0 10px rgba(255,215,0,.75));
 animation:hofCrownPulse 3s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
.hof-crown svg{width:22px;height:22px}
.hof-crown.off{color:var(--dim2);filter:none;animation:none}
@keyframes hofCrownPulse{0%,100%{filter:drop-shadow(0 0 8px rgba(255,215,0,.55));
 transform:translateX(-50%) translateY(0)}
 50%{filter:drop-shadow(0 0 16px rgba(255,215,0,.95));
 transform:translateX(-50%) translateY(-3px)}}
.hof-seat-name{font-size:12.5px;font-weight:800;color:var(--ink);text-align:center;
 max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hof-seat-score{font-size:11px;color:var(--dim);font-variant-numeric:tabular-nums}
.hof-seat-score b{color:var(--goldw);font-weight:800}
.hof-seat-rank{font-size:10px;letter-spacing:.06em;text-transform:uppercase;
 color:var(--dim2)}
.hof-seat.s1 .hof-seat-name{color:#fff1b1}
.hof-seat.s1 .hof-seat-score b{color:#FFD98A}
/* Pedestal: la peana escalonada. La altura crea la jerarquia visual del podio. */
.hof-pedestal{width:100%;display:grid;place-items:center;border-radius:12px 12px 8px 8px;
 border:1px solid rgba(255,255,255,.07);
 background:linear-gradient(180deg,rgba(255,255,255,.07),rgba(0,0,0,.34));
 box-shadow:inset 0 1px 0 rgba(255,255,255,.10),
  0 16px 30px -22px rgba(0,0,0,.95)}
.hof-pedestal span{font-family:var(--fcond);font-size:26px;font-weight:800;
 color:rgba(255,255,255,.14);letter-spacing:.04em}
.hof-seat.tall .hof-pedestal{height:76px;
 border-color:rgba(255,201,77,.42);
 background:linear-gradient(180deg,rgba(255,201,77,.16),rgba(0,0,0,.36))}
.hof-seat.tall .hof-pedestal span{color:rgba(255,201,77,.34)}
.hof-seat.mid .hof-pedestal{height:52px}
.hof-seat.low .hof-pedestal{height:34px}
/* Vitrina: puesto libre que exhibe el marco del escalon, sin coronar a nadie. */
.hof-vitrine{position:relative;display:block;width:68px;height:68px;
 background:linear-gradient(160deg,rgba(255,255,255,.05),rgba(0,0,0,.3));
 opacity:.9}
.hof-seat.vacant .hof-pedestal span{color:rgba(255,255,255,.09)}
.hof-pod-note{margin:12px 2px 0;font-size:11.5px;color:var(--dim);line-height:1.55;
 text-align:center}
.hof-pod-note strong{color:var(--goldw)}
/* Hover reactivo: el asiento se acerca y su peana enciende el canto. */
.hof-seat:not(.vacant):hover{z-index:3}
.hof-seat:not(.vacant):hover .hof-pedestal{
 border-color:rgba(230,193,105,.6);
 box-shadow:inset 0 1px 0 rgba(255,255,255,.14),
  0 20px 38px -20px rgba(230,193,105,.7)}
@media (prefers-reduced-motion:reduce){
 .hof-seat,.hof-seat:not(.vacant){animation:none}
 .hof-crown{animation:none}
}
/* En pantallas estrechas el podio se comprime: los asientos se acercan y la
   peana del trono baja para que las tres piezas quepan sin desbordar. La
   jerarquia se mantiene (el 1 sigue siendo el mas alto). */
@media (max-width:520px){
 .hof-pod{gap:8px;min-height:170px}
 .hof-seat{width:min(31%,120px);gap:4px}
 .hof-seat-name{font-size:11px}
 .hof-seat-score{font-size:10px}
 .hof-seat.tall .hof-pedestal{height:58px}
 .hof-seat.mid .hof-pedestal{height:40px}
 .hof-seat.low .hof-pedestal{height:26px}
 .hof-pedestal span{font-size:20px}
 .hof-vitrine{width:56px;height:56px}
}
/* Aparicion escalonada de las filas del podio y elevacion 3D al pasar el raton.
   El retardo se calcula por posicion con ``--i`` desde el servidor, asi que la
   cascada es la misma en cada carga y no depende de JavaScript. */
.hof-row{animation:hofRise .5s var(--ease,cubic-bezier(.22,.61,.36,1)) both;
 animation-delay:calc(var(--i,0) * 90ms);
 transition:transform var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
  box-shadow var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
  border-color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.hof-row:hover{transform:translateY(-3px);
 box-shadow:0 14px 26px -18px rgba(255,201,77,.85);
 border-color:rgba(230,193,105,.55)}
.hof-row.p1{background:
 linear-gradient(120deg,rgba(255,201,77,.16),transparent 62%),
 linear-gradient(180deg,rgba(255,255,255,.06),rgba(255,255,255,.015))}
@keyframes hofRise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){
 .hof-row{animation:none}
 .hof-row:hover{transform:none}
}

/* ------------
   Videoclip de presentacion (M75): overlay a pantalla completa con velo
   obsidiana, desenfoque y el bucle cinematico enmarcado en un HUD de oro neon.
   Se abre con el boton de la corona y se cierra con la X o con Escape. No usa
   una imagen ni un reproductor de terceros: el video es un fichero propio
   (media-src 'self'), asi que la CSP se queda en default-src 'none'.
   ------------ */
.hof-ov{position:fixed;inset:0;z-index:1200;display:none;
 align-items:center;justify-content:center;padding:22px;
 background:radial-gradient(120% 120% at 50% 0%,rgba(30,18,52,.72),rgba(6,7,10,.92));
 -webkit-backdrop-filter:blur(20px);backdrop-filter:blur(20px)}
.hof-ov.on{display:flex;animation:hofFade .28s ease both}
@keyframes hofFade{from{opacity:0}to{opacity:1}}
/* Particulas de luz flotantes: puntos dorados y morados que suben despacio.
   Son puro CSS (sin JS) y se detienen con ``prefers-reduced-motion``. */
.hof-ov-particles{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.hof-ov-particles i{position:absolute;bottom:-12px;width:4px;height:4px;border-radius:50%;
 background:#FFE7A8;box-shadow:0 0 10px 3px rgba(255,231,168,.7);
 animation:hofFloat 12s linear infinite}
.hof-ov-particles i:nth-child(2n){background:#C6A6FF;
 box-shadow:0 0 10px 3px rgba(198,166,255,.7);width:3px;height:3px}
.hof-ov-particles i:nth-child(1){left:8%;animation-delay:0s}
.hof-ov-particles i:nth-child(2){left:22%;animation-delay:2.2s}
.hof-ov-particles i:nth-child(3){left:38%;animation-delay:4.4s}
.hof-ov-particles i:nth-child(4){left:55%;animation-delay:1.1s}
.hof-ov-particles i:nth-child(5){left:70%;animation-delay:3.3s}
.hof-ov-particles i:nth-child(6){left:84%;animation-delay:5.5s}
.hof-ov-particles i:nth-child(7){left:92%;animation-delay:6.6s}
.hof-ov-particles i:nth-child(8){left:14%;animation-delay:7.7s}
@keyframes hofFloat{0%{transform:translateY(0);opacity:0}
 12%{opacity:.9}88%{opacity:.9}100%{transform:translateY(-104vh);opacity:0}}
@media (prefers-reduced-motion:reduce){.hof-ov-particles{display:none}}
.hof-ov-close{position:absolute;top:18px;right:18px;width:42px;height:42px;
 border-radius:50%;display:grid;place-items:center;cursor:pointer;padding:0;
 color:#FFF1B1;background:rgba(20,16,24,.6);
 border:1px solid rgba(230,193,105,.6);
 box-shadow:0 0 18px -4px rgba(255,201,77,.8);
 transition:transform .18s ease,box-shadow .18s ease,color .18s ease}
.hof-ov-close:hover{transform:scale(1.08) rotate(90deg);color:#fff;
 box-shadow:0 0 26px 0 rgba(255,201,77,.95)}
.hof-ov-close:focus-visible{outline:2px solid #FFF1B1;outline-offset:3px}
.hof-ov-close svg{width:18px;height:18px;display:block}
.hof-ov-frame{position:relative;width:min(960px,94vw);border-radius:20px;
 padding:12px;background:linear-gradient(160deg,#181322,#0a0b0f 60%,#1a1410);
 border:1px solid rgba(230,193,105,.45);
 box-shadow:0 40px 90px -40px rgba(0,0,0,1),
  0 0 0 1px rgba(185,140,255,.28),inset 0 1px 0 rgba(255,241,177,.12)}
/* Esquinas HUD: cuatro marcas de oro neon, como la retícula de un visor. */
.hof-ov-frame::before,.hof-ov-frame::after{content:"";position:absolute;width:26px;height:26px;
 border:2px solid var(--goldw,#e6c169);pointer-events:none}
.hof-ov-frame::before{top:-2px;left:-2px;border-right:0;border-bottom:0;
 border-top-left-radius:8px}
.hof-ov-frame::after{bottom:-2px;right:-2px;border-left:0;border-top:0;
 border-bottom-right-radius:8px}
.hof-ov-video{width:100%;border-radius:12px;display:block;background:#000;
 aspect-ratio:16/9;object-fit:cover}
/* Subtitulos cinematicos: texto que aparece sobre el video por tiempos, sin
   pistas de audio inventadas. Solo se anuncia lo que la pieza muestra. */
.hof-ov-sub{position:absolute;left:24px;right:24px;bottom:78px;margin:0 auto;
 max-width:640px;text-align:center;pointer-events:none;
 font-size:15px;font-weight:800;letter-spacing:.02em;color:#fff;
 text-shadow:0 2px 14px rgba(0,0,0,.95),0 0 22px rgba(255,201,77,.55);
 opacity:0;animation:hofSub 12s ease-in-out infinite}
.hof-ov-sub b{color:#FFD98A}
@keyframes hofSub{0%,4%{opacity:0;transform:translateY(8px)}
 10%,26%{opacity:1;transform:none}32%,100%{opacity:0;transform:translateY(-6px)}}
@media (prefers-reduced-motion:reduce){.hof-ov-sub{animation:none;opacity:1;transform:none}}
.hof-ov-note{margin:10px 2px 0;font-size:11px;color:var(--dim2);line-height:1.5}
.hof-ov-note a{color:var(--gold2)}

/* Guia "Como funciona GRIID" y muestras de marco. */
.fguide{margin:0 0 18px}
.fguide h3{margin:0 0 4px}
.fguide-steps{list-style:none;margin:10px 0 16px;padding:0;display:grid;
 grid-template-columns:repeat(3,1fr);gap:10px}
@media (max-width:820px){.fguide-steps{grid-template-columns:1fr}}
.fguide-step{display:flex;gap:10px;padding:11px;border-radius:13px;
 border:1px solid var(--line);background:var(--nav-item)}
.fguide-num{flex:0 0 auto;width:24px;height:24px;border-radius:8px;display:grid;
 place-items:center;font-size:12px;font-weight:900;color:#231703;
 background:var(--grad-button)}
.fguide-step strong{font-size:12.5px}
.fguide-step p{margin:3px 0 0;font-size:11.5px;color:var(--dim);line-height:1.5}
.fguide-h{margin:4px 0 10px;font-size:13px;color:var(--gold2)}
.fguide-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
@media (max-width:820px){.fguide-grid{grid-template-columns:1fr}}
.fguide-item{margin:0;display:flex;flex-direction:column;align-items:center;gap:9px;
 padding:14px 10px;border-radius:15px;border:1px solid var(--line);
 background:linear-gradient(180deg,rgba(185,140,255,.05),rgba(0,0,0,.2))}
.fguide-ring{width:84px;height:84px;border-radius:50%;display:grid;place-items:center}
.fguide-face{width:56px;height:56px;border-radius:50%;
 background:radial-gradient(circle at 50% 32%,#2a2418,#0d0b08 72%)}
.fguide-item figcaption{text-align:center;display:flex;flex-direction:column;gap:3px}
.fguide-item figcaption strong{font-size:12.5px}
.fguide-item figcaption span{font-size:11px;color:var(--dim);line-height:1.45}
.fguide-item.granmaestro .fguide-ring{animation:hofPulse 3.4s ease-in-out infinite}
@keyframes hofPulse{0%,100%{filter:drop-shadow(0 0 8px rgba(185,140,255,.55))}
 50%{filter:drop-shadow(0 0 20px rgba(185,140,255,.95))}}
@media (prefers-reduced-motion:reduce){.fguide-item.granmaestro .fguide-ring{animation:none}}
/* Banner oficial de la casa (Dark & Gold con acento purpura). No es un slot de
   patrocinio: es la tarjeta de presentacion de GRIID. */
.official-banner{display:flex;align-items:center;gap:14px;margin:0 0 18px;
 padding:14px 16px;border-radius:16px;overflow:hidden;
 background:
  radial-gradient(130% 160% at 100% -30%,rgba(185,140,255,.28),transparent 58%),
  radial-gradient(120% 170% at 0% 130%,rgba(255,201,77,.20),transparent 55%),
  linear-gradient(140deg,#16110c,#0b0c11 60%,#141018);
 border:1px solid rgba(230,193,105,.34);
 box-shadow:0 20px 44px -30px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,241,177,.10)}
.ob-crest{flex:0 0 auto;filter:drop-shadow(0 6px 16px rgba(255,201,77,.45))}
.ob-copy{min-width:0;display:flex;flex-direction:column;gap:2px}
.ob-kicker{font-size:10px;letter-spacing:.18em;text-transform:uppercase;
 color:#b98cff;font-weight:800}
.ob-title{font-size:14.5px;font-weight:800;
 background:linear-gradient(92deg,#FFF1B1,#FFC94D 45%,#E6C169);
 -webkit-background-clip:text;background-clip:text;color:transparent}
.ob-text{font-size:12px;color:var(--dim);line-height:1.45}
.ob-cta{margin-left:auto;flex:0 0 auto;font-size:12px;font-weight:800;
 padding:8px 14px;border-radius:999px;color:#231703;text-decoration:none;
 background:var(--grad-button);border:1px solid rgba(255,241,177,.5);
 box-shadow:0 8px 20px -12px rgba(255,201,77,.9)}
.ob-cta:hover{text-decoration:none;filter:brightness(1.06)}
@media (max-width:640px){
 .official-banner{flex-wrap:wrap}
 .ob-cta{margin-left:0;width:100%;text-align:center}
}

"""

__all__ = ["HOF_CSS"]
