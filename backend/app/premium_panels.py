"""Capa visual de Paneles (M103): Planes e Historial a nivel AAA.

Que es esto
-----------
El mismo pase de acabado que ``hof_style`` y ``premium_aaa``, pero para las dos
superficies comerciales: la rejilla de membresias (``/planes``) y el registro de
actividad (``/historial``). Vive en su propio modulo, sin importar nada, para
que ``chrome`` lo incruste al final de la hoja unica sin crear un ciclo.

Tres reglas que respeta
-----------------------
* **CSS puro.** ``/planes`` tiene un contrato explicito: no puede llevar ni un
  ``<script>`` (lo fija ``tests/test_m75_plans.py``). Por eso el filtro del
  historial no usa JavaScript: son ``<input type="radio">`` nativos con
  ``:checked`` y selectores de hermano. Se navega con las flechas del teclado
  porque son controles reales, no botones falsos.
* **Nada externo.** Ni fuente, ni imagen, ni ``@import``: la CSP sigue en
  ``default-src 'none'``.
* **Nada que aparentar.** Los tonos de estado (verde/ambar/rojo) solo colorean
  el texto que el backend ya tradujo (``app.history``); la capa no inventa
  estados ni cifras, solo los viste.

Todo lo que se mueve se apaga con ``prefers-reduced-motion``.
"""

PANELS_CSS = r"""
/* ======================================================================
   PLANES — tarjetas VIP flotantes
   La tarjeta ya era de cristal; lo que faltaba era la insignia flotante, la
   elevacion en 3D al pasar el raton y el resplandor del boton. El cristal y
   los tokens salen del tema, no de valores nuevos sueltos.
   ====================================================================== */

/* Insignia que flota sobre la tarjeta destacada. Se separa del filo con un
   halo, para que no parezca pegada al borde. */
.viprow .vipflag{
  position:absolute;top:-12px;left:50%;z-index:3;
  display:inline-flex;align-items:center;gap:6px;
  padding:5px 14px;border-radius:999px;
  font-size:10px;font-weight:800;letter-spacing:.15em;text-transform:uppercase;
  color:#241a02;white-space:nowrap;
  background:linear-gradient(180deg,#fff2d2,#e6c169 55%,#c9a34d);
  border:1px solid rgba(255,246,216,.72);
  box-shadow:0 12px 26px -12px rgba(230,193,105,.9),
    0 0 0 1px rgba(36,26,2,.32),inset 0 1px 0 rgba(255,255,255,.6);
  animation:vipFloat 4.6s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
@keyframes vipFloat{
  0%,100%{transform:translateX(-50%) translateY(0)}
  50%{transform:translateX(-50%) translateY(-3px)}}
/* La de Elite (plan mas caro) sube a un tono mas frio para no confundirse con
   la de "Mas popular": dos insignias iguales en la misma rejilla no informan. */
.viprow.hot .vipflag{
  color:#1b1030;
  background:linear-gradient(180deg,#e8d8ff,#b98cff 55%,#7c4fd0);
  border-color:rgba(232,216,255,.7);
  box-shadow:0 12px 26px -12px rgba(185,140,255,.9),
    0 0 0 1px rgba(27,16,48,.35),inset 0 1px 0 rgba(255,255,255,.55)}

/* Elevacion 3D. Se mueve con la curva comun del sitio (``--ease``) y sube mas
   en la tarjeta destacada: la jerarquia se nota al tocar, no solo al leer. */
.viprow{
  transition:transform var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
    box-shadow var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
    border-color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.viprow:hover{transform:translateY(-6px) scale(1.012);
  border-color:rgba(230,193,105,.55);
  box-shadow:0 42px 82px -40px rgba(0,0,0,.98),
    0 0 42px -12px rgba(230,193,105,.42),var(--sh-in,inset 0 1px 0 rgba(255,255,255,.055))}
.viprow.hot:hover{transform:translateY(-8px) scale(1.022);
  border-color:rgba(230,193,105,.92);
  box-shadow:0 48px 92px -40px rgba(0,0,0,.98),
    0 0 64px -10px rgba(230,193,105,.6),var(--sh-in,inset 0 1px 0 rgba(255,255,255,.055))}

/* El boton de contratacion enciende el neon y deja pasar un reflejo al pasar
   el raton. Solo ``transform`` y ``opacity``: no refluye el layout. */
.viprow .prbuy .btn:not(.off){
  position:relative;overflow:hidden;
  background:linear-gradient(92deg,#fff0cc,#e6c169 46%,#c9a34d);
  color:#241a02;font-weight:800;
  box-shadow:0 14px 32px -16px rgba(230,193,105,.85)}
.viprow .prbuy .btn:not(.off)::after{
  content:"";position:absolute;inset:0;pointer-events:none;
  background:linear-gradient(110deg,transparent 32%,rgba(255,255,255,.6),transparent 68%);
  transform:translateX(-130%);
  transition:transform .62s var(--ease,cubic-bezier(.22,.61,.36,1))}
.viprow .prbuy .btn:not(.off):hover{filter:brightness(1.06);
  box-shadow:0 18px 40px -14px rgba(230,193,105,.95),
    0 0 26px -6px rgba(230,193,105,.7)}
.viprow .prbuy .btn:not(.off):hover::after{transform:translateX(130%)}
.viprow .prbuy .btn:not(.off):active{transform:translateY(1px) scale(.99)}
/* El boton inerte mantiene su aspecto apagado: no debe parecer pulsable. */
.viprow .prbuy .btn.off{opacity:.82}

/* Aire arriba y entre tarjetas: la insignia sobresale 12px del borde. */
.viprows{padding-top:14px}
@media(max-width:820px){.viprows{gap:24px}}

/* ======================================================================
   HISTORIAL — panel de terminal y filtro sin JavaScript
   ====================================================================== */

/* El filtro son tres radios nativos ocultos a la vista pero presentes para el
   teclado y el lector de pantalla: la etiqueta es el boton, el radio es el
   estado. Nada de ``role="tab"`` sobre elementos que no lo son. */
.hfilter{margin-top:16px}
.hfbar{
  position:relative;display:grid;grid-template-columns:repeat(3,1fr);
  gap:0;padding:4px;border-radius:999px;
  border:1px solid var(--gx-line,rgba(230,193,105,.20));
  background:linear-gradient(180deg,rgba(28,29,36,.72),rgba(12,13,17,.82));
  -webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px)}
/* El numero de pestanas varia con la actividad de la cuenta: la barra y el
   indicador se dimensionan segun ``data-cols``, no con un tercio fijo que
   dejaria el indicador descuadrado cuando solo hay una o dos secciones. */
.hfilter[data-cols="1"] .hfbar{grid-template-columns:1fr}
.hfilter[data-cols="2"] .hfbar{grid-template-columns:repeat(2,1fr)}
.hfbar .hfink{
  position:absolute;top:4px;bottom:4px;left:4px;
  width:calc((100% - 8px) / 3);border-radius:999px;
  background:linear-gradient(180deg,rgba(230,193,105,.28),rgba(230,193,105,.12));
  border:1px solid rgba(230,193,105,.45);
  box-shadow:0 0 18px -6px rgba(230,193,105,.6),inset 0 1px 0 rgba(255,246,216,.22);
  transition:transform .34s var(--ease,cubic-bezier(.22,.61,.36,1))}
.hfilter[data-cols="1"] .hfink{width:calc(100% - 8px)}
.hfilter[data-cols="2"] .hfink{width:calc((100% - 8px) / 2)}
.hfbar .hftab{
  position:relative;z-index:1;display:grid;place-items:center;
  padding:9px 8px;border-radius:999px;cursor:pointer;
  font-size:12.5px;font-weight:800;letter-spacing:.04em;color:var(--gx-dim2,#b3a892);
  transition:color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.hfbar .hftab:hover{color:var(--gx-txt,#efe8d8)}
/* El radio marcado mueve el indicador y enciende su etiqueta. El orden importa:
   los radios van antes de la barra para poder alcanzarla con ``~``. */
#hflt-all:checked ~ .hfbar .hfink{transform:translateX(0)}
#hflt-req:checked ~ .hfbar .hfink{transform:translateX(100%)}
#hflt-crd:checked ~ .hfbar .hfink{transform:translateX(200%)}
/* Con solo dos pestanas, la segunda ocupa el segundo hueco (100%), no el
   tercero: sin esto, "Solicitudes" o "Creditos" desplazarian el indicador a un
   hueco vacio. */
.hfilter[data-cols="2"] #hflt-req:checked ~ .hfbar .hfink,
.hfilter[data-cols="2"] #hflt-crd:checked ~ .hfbar .hfink{transform:translateX(100%)}
/* Con una sola pestana el indicador no se mueve de su sitio. */
.hfilter[data-cols="1"] #hflt-req:checked ~ .hfbar .hfink,
.hfilter[data-cols="1"] #hflt-crd:checked ~ .hfbar .hfink{transform:translateX(0)}
#hflt-all:checked ~ .hfbar label[for="hflt-all"],
#hflt-req:checked ~ .hfbar label[for="hflt-req"],
#hflt-crd:checked ~ .hfbar label[for="hflt-crd"]{color:#fff3d4}
/* Foco visible sobre la etiqueta cuando el radio que la controla tiene el foco:
   el radio esta oculto, asi que el aro debe pintarse en la etiqueta. */
#hflt-all:focus-visible ~ .hfbar label[for="hflt-all"],
#hflt-req:focus-visible ~ .hfbar label[for="hflt-req"],
#hflt-crd:focus-visible ~ .hfbar label[for="hflt-crd"]{
  outline:2px solid var(--goldw,#e6c169);outline-offset:2px}
/* Cada filtro esconde el panel que no le toca. */
#hflt-req:checked ~ .hpanel[data-kind="crd"],
#hflt-crd:checked ~ .hpanel[data-kind="req"]{display:none}

/* Panel con estetica de terminal: barra de titulo con tres luces, tipografia
   tecnica y un barrido de linias muy tenue. Todo decorativo y sin puntero. */
.hpanel{
  position:relative;overflow:hidden;margin-top:16px;padding:0 20px 18px;
  background:var(--gx-card,rgba(24,25,31,.62));
  border:1px solid var(--gx-line-soft,rgba(255,255,255,.09));
  border-radius:var(--gx-r,16px)}
.hpanel::after{
  content:"";position:absolute;inset:0;pointer-events:none;opacity:.5;
  background-image:repeating-linear-gradient(0deg,
    rgba(255,255,255,.022) 0 1px,transparent 1px 3px)}
.hpanel .hterm-bar{
  position:relative;z-index:1;display:flex;align-items:center;gap:8px;
  margin:0 -20px 12px;padding:10px 16px;
  border-bottom:1px solid var(--gx-line-soft,rgba(255,255,255,.09));
  background:linear-gradient(180deg,rgba(255,255,255,.045),transparent);
  font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
  font-size:11px;letter-spacing:.06em;color:var(--gx-dim3,#8a8070)}
.hpanel .hterm-bar i{
  width:9px;height:9px;border-radius:50%;flex:none;
  background:rgba(255,255,255,.14)}
.hpanel .hterm-bar i:first-child{background:rgba(224,122,139,.75)}
.hpanel .hterm-bar i:nth-child(2){background:rgba(255,209,102,.75)}
.hpanel .hterm-bar i:nth-child(3){background:rgba(79,209,165,.75)}
.hpanel .hterm-bar .hterm-path{margin-left:6px;color:var(--gx-dim2,#b3a892)}
.hpanel h2{position:relative;z-index:1}

/* Insignia de estado con punto que late. El color sale del tono que ya trae la
   fila; el punto no aporta informacion nueva, solo la hace visible de un
   vistazo. Un estado incierto nunca se pinta como exito. */
.plit .pla{display:inline-flex;align-items:center;gap:7px}
.plit .pla .hdot{
  width:7px;height:7px;border-radius:50%;flex:none;
  background:currentColor;box-shadow:0 0 8px 1px currentColor;
  animation:hdotBlink 2.4s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
@keyframes hdotBlink{0%,100%{opacity:1}50%{opacity:.32}}
/* Tonos que faltaban: la fila ya declaraba ``info``/``bad``/``dim`` pero solo
   ``ok`` y ``warn`` tenian color, asi que media tabla salia del color por
   defecto y dos estados distintos se veian iguales. */
.plit .pla.ok{color:#4fd1a5}
.plit .pla.warn{color:#ffd166}
.plit .pla.info{color:#7cc0ff}
.plit .pla.bad{color:#e07a8b}
.plit .pla.dim{color:var(--gx-dim3,#8a8070)}
.plit .pla.dim .hdot{animation:none;opacity:.6}
/* La fila del terminal respira un poco mas y la fecha se alinea a la derecha. */
.hpanel .plit{padding:10px 0}

@media(prefers-reduced-motion:reduce){
  .viprow .vipflag,.plit .pla .hdot{animation:none}
  .hfbar .hfink{transition:none}
  .viprow,.viprow:hover,.viprow.hot:hover{transform:none}
  .viprow .prbuy .btn:not(.off)::after{display:none}
}
"""

__all__ = ["PANELS_CSS"]
