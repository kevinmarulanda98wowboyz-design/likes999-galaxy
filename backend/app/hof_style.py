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
.hof-badge{position:relative;flex:0 0 auto;width:96px;height:96px;
 filter:drop-shadow(0 8px 22px rgba(185,140,255,.55))}
.hof-badge-svg{width:100%;height:100%;display:block}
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
.hof-col{border:1px solid var(--line);border-radius:14px;padding:12px;
 background:linear-gradient(180deg,rgba(255,255,255,.02),rgba(0,0,0,.16))}
.hof-col h4{margin:0 0 10px;font-size:13px;display:flex;flex-direction:column;gap:2px}
.hof-sub{font-size:10px;font-weight:600;color:var(--dim2);
 text-transform:uppercase;letter-spacing:.08em}
.hof-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.hof-row{display:flex;align-items:center;gap:9px;padding:7px 8px;border-radius:11px;
 border:1px solid var(--line);background:var(--nav-item)}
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
