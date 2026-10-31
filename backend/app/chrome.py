"""Single source of truth for the public web interface's visual identity.

Why this module exists
----------------------
The project grew three palettes and two page "chrome" systems (header, footer,
test bar): the premium/cyberpunk skin on ``/galaxy`` and ``/vendedores``, an
older amber skin on the landing, portal and privacy pages, and a near-duplicate
dark-gold skin on ``/consulta`` and ``/planes``. Because the premium footer
links to ``/portal``, a visitor could walk from the new design into the old one
in a single click and reasonably read it as "the app shows two designs". That
inconsistency is what this module removes.

Everything visual is declared once, here:

* ``PREMIUM_STYLE`` -- the canonical stylesheet, including a small bridge that
  keeps the admin markup (``.card``, ``.row``, ``.pager`` ...) looking native
  on the premium palette.
* ``EMBLEM``, ``FAVICON`` -- the shared chrome fragments.
* ``head()``, ``header()``, ``footer()`` -- the shell every page builds on.

Modules that used to carry their own copy import from here instead, so a change
to the identity is a change in one file.
"""

from __future__ import annotations

from .banners import DEVELOPER, social_bar_html
from .html import build_meta, esc


PREMIUM_STYLE = r"""
@font-face{font-family:'Barlow Condensed';font-style:italic;font-weight:700;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-700-italic.woff2) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-style:italic;font-weight:800;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-800-italic.woff2) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-style:normal;font-weight:600;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-600-normal.woff2) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-style:normal;font-weight:700;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-700-normal.woff2) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-style:normal;font-weight:800;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-800-normal.woff2) format('woff2')}
@font-face{font-family:'Inter';font-style:normal;font-weight:400;font-display:swap;src:url(/static/design/fonts/Inter-400-normal.woff2) format('woff2')}
@font-face{font-family:'Inter';font-style:normal;font-weight:600;font-display:swap;src:url(/static/design/fonts/Inter-600-normal.woff2) format('woff2')}
@font-face{font-family:'Inter';font-style:normal;font-weight:700;font-display:swap;src:url(/static/design/fonts/Inter-700-normal.woff2) format('woff2')}
@font-face{font-family:'Inter';font-style:normal;font-weight:800;font-display:swap;src:url(/static/design/fonts/Inter-800-normal.woff2) format('woff2')}
:root{
 --bg:#0a0b0e;--bg2:#101114;--panel:rgba(22,22,26,.66);--panel2:rgba(28,28,33,.72);
 --line:#26262c;--line2:#33333b;--gold:#c9a34d;--gold2:#e6c169;--gold3:#8a6f2f;
 --goldw:#e6c169;
 --vio:#b08a3c;--vio2:#dcb96a;--cyan:#d8b45e;
 --neon:#e6c169;--neon2:#f0d79b;
 --txt:#e9e6df;--dim:#a49e91;--dim2:#7a7469;
 --ok:#e6c169;--warn:#e8a33d;--bad:#e07a8b;--info:#7aa9e8;
 --r:18px;--r-sm:12px;--sh:0 22px 55px -28px rgba(0,0,0,.6);
 /* Tokens del armazon y de la consola. Antes vivian en el :root propio de la
    consola; al compartir una sola hoja hay que declararlos aqui o cada var()
    que los use queda invalida (botones sin degradado, tarjetas sin fondo). */
 --nav:#0b0e11;--nav-item:#12161a;--card:#0f1215;--card2:#151a1e;
 --page:#0a0b0d;--ink:#f5f7f9;--primary:#e6c169;--primary2:#f0d79b;
 --primary3:#f6e6bd;--accent:#f0d79b;
 --grad-button:linear-gradient(180deg,#f6e0a6 0%,#e6c169 48%,#c9a34d 100%);
 --grad-warm:linear-gradient(135deg,#2a2418 0%,#0a0b0d 45%,#17120a 100%);
 --grad-dark:linear-gradient(180deg,#171a1d 0%,#0a0b0e 48%,#08090c 100%);
 --grad-feat:linear-gradient(145deg,#231d10 0%,#0b0b0a 48%,#241a0a 100%);
 --glow:0 0 12px rgba(230,193,105,.38);
 --tabh:56px;
 --fbody:'Inter','Roboto',system-ui,-apple-system,"Segoe UI",Arial,sans-serif;
 --fcond:'Barlow Condensed','Roboto Condensed','Arial Narrow',system-ui,sans-serif;
}
*{box-sizing:border-box}
/* Nada de zoom ni de "arrastrar para guardar" sobre las imagenes: el armazon y
   los dibujos son decorativos, y en movil un gesto de pinza sobre ellos
   descolocaba la pagina. El texto sigue siendo seleccionable. */
img,svg{-webkit-user-drag:none;user-drag:none;-webkit-touch-callout:none}
img{pointer-events:none}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
/* iOS ignora ``user-scalable=no`` desde la version 10: el doble toque seguia
   ampliando la pagina. ``manipulation`` desactiva ese zoom de doble toque y
   deja intactos el desplazamiento y el pellizco del propio navegador. */
html,body{touch-action:manipulation}
html,body{margin:0;padding:0}
/* Un <svg> inline sin width/height cae al tamano por defecto del elemento
   reemplazado (300x150) y desborda su caja. 1em como base y cada contenedor
   lo ajusta; asi ningun icono deforma su tarjeta. */
svg{width:1em;height:1em;flex:0 0 auto}
img{display:block;max-width:100%}
body{
 background:
  radial-gradient(1100px 620px at 82% -12%,rgba(201,163,77,.10),transparent 60%),
  radial-gradient(900px 520px at -8% 6%,rgba(230,193,105,.06),transparent 55%),
  radial-gradient(760px 420px at 50% 108%,rgba(230,193,105,.06),transparent 60%),
  linear-gradient(180deg,var(--bg),var(--bg2));
 background-attachment:fixed;color:var(--txt);min-height:100vh;
 font:15px/1.55 var(--fbody);
 -webkit-text-size-adjust:100%
}
a{color:var(--gold2);text-decoration:none}
a:hover{text-decoration:underline}
/* ---- header ---- */
header.top{position:sticky;top:0;z-index:30;backdrop-filter:blur(12px);
 background:linear-gradient(180deg,rgba(6,7,13,.92),rgba(6,7,13,.72));
 border-bottom:1px solid var(--line)}
.top .inner{max-width:1160px;margin:0 auto;padding:11px 16px;display:flex;
 align-items:center;gap:14px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:11px;min-width:0;
 -webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
.brand img,.brand svg{-webkit-user-drag:none;user-drag:none;pointer-events:none}
.emblem{width:42px;height:42px;flex:0 0 auto;
 filter:drop-shadow(0 6px 14px rgba(0,0,0,.45))}
.brand .bt{display:flex;flex-direction:column;line-height:1.1;min-width:0}
.brand .nm{font-weight:800;letter-spacing:.7px;font-size:18px;white-space:nowrap;
 background:linear-gradient(92deg,var(--gold2),var(--gold) 45%,var(--vio2));
 -webkit-background-clip:text;background-clip:text;color:transparent}
.brand .sb{font-size:11px;letter-spacing:2.4px;text-transform:uppercase;color:var(--dim2)}
nav.menu{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}
nav.menu a{padding:8px 13px;border-radius:11px;border:1px solid transparent;
 color:var(--dim);font-size:13px;font-weight:600;white-space:nowrap}
nav.menu a:hover{color:var(--txt);background:rgba(255,255,255,.04)}
nav.menu a.on{color:var(--gold2);border-color:var(--line2);background:rgba(230,193,105,.08)}
nav.menu a.soon{opacity:.45;cursor:not-allowed}
.pill{display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border-radius:999px;
 border:1px solid var(--line2);background:rgba(255,255,255,.03);font-size:12px;color:var(--dim)}
.pill .dot{width:7px;height:7px;border-radius:50%;background:var(--dim2)}
.pill.ok .dot{background:var(--ok)}
.pill.warn .dot{background:var(--warn)}
.wrap{max-width:1160px;margin:0 auto;padding:18px 16px 40px}
/* Tarjetas de beneficios del canal mayorista (``/vendedores``). Mismo borde
   dorado tenue y mismo radio que el resto de tarjetas de la web. */
.pitchgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));
 gap:12px;margin:18px 0 6px}
.pitchcard{padding:16px;border-radius:16px;border:1px solid var(--line);
 background:linear-gradient(180deg,rgba(28,28,33,.55),rgba(18,18,22,.62))}
.pitchcard h3{margin:10px 0 6px;font-size:15px;font-weight:800;color:var(--gold2)}
.pitchcard p{margin:0;font-size:12.5px;line-height:1.55;color:var(--dim)}
.pitchcard code{font-size:11.5px;color:var(--gold2)}
.pitchic{display:inline-grid;place-items:center;width:38px;height:38px;border-radius:11px;
 border:1px solid rgba(230,193,105,.4);background:rgba(230,193,105,.10)}
.pitchic svg{width:19px;height:19px;color:var(--gold2)}
/* ---- tarjetas con icono e imagen (landing, portal, herramientas) ---- */
/* Rejilla de beneficios: icono dorado en su insignia, titulo y texto. Mismo
   borde tenue y radio que el resto de tarjetas de la web. */
.icgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));
 gap:12px;margin:16px 0 4px}
.icard{padding:16px;border-radius:16px;border:1px solid var(--line);
 background:linear-gradient(180deg,rgba(28,28,33,.55),rgba(18,18,22,.62));
 transition:border-color .18s ease,box-shadow .18s ease}
.icard:hover{border-color:var(--gold3);box-shadow:var(--gold-glow)}
.icard h3{margin:11px 0 6px;font-size:14.5px;font-weight:800;color:var(--gold2)}
.icard p{margin:0;font-size:12.5px;line-height:1.55;color:var(--dim)}
/* Insignia del icono: cuadro dorado con trazo, nunca un emoji. */
.icbadge{display:inline-grid;place-items:center;width:40px;height:40px;border-radius:12px;
 border:1px solid rgba(230,193,105,.42);background:rgba(230,193,105,.10);color:var(--gold2)}
.icbadge svg{width:20px;height:20px}
/* Marco de render: recorta la imagen a una caja fija sin deformarla
   (``object-fit:cover``) y centra el sujeto. ``aspect-ratio`` reserva el alto
   antes de que cargue la imagen, asi la rejilla no salta. */
.rframe{position:relative;width:100%;aspect-ratio:4/3;border-radius:16px;overflow:hidden;
 border:1px solid var(--line2);background:radial-gradient(circle at 50% 38%,#1c2331,#0b0d12);
 display:grid;place-items:center}
.rframe img{width:100%;height:100%;object-fit:cover;object-position:center;display:block}
.rframe.sq{aspect-ratio:1/1}
.rframe .rveil{position:absolute;inset:0;pointer-events:none;
 background:linear-gradient(180deg,rgba(10,11,14,.05) 40%,rgba(10,11,14,.72) 100%)}
.rframe .rtag{position:absolute;left:12px;bottom:12px;z-index:2}
/* Escaparate: render a un lado y copy al otro, alineados al centro. */
.showcase{display:grid;grid-template-columns:minmax(0,300px) 1fr;gap:22px;
 align-items:center;margin:16px 0;padding:18px;border-radius:18px;
 border:1px solid var(--line);background:linear-gradient(145deg,rgba(230,193,105,.06),rgba(10,11,14,.9) 60%)}
.showcase h2{margin:0 0 8px;font-size:19px;font-weight:800;color:var(--gold2)}
.showcase p{margin:0;color:var(--dim);font-size:13.5px;line-height:1.6}
@media(max-width:640px){.showcase{grid-template-columns:1fr;gap:16px}
 .showcase .rframe{max-width:300px;margin:0 auto}}
/* ---- hero ---- */
.hero{text-align:center;padding:30px 8px 12px;position:relative}
.kicker{display:inline-block;font-size:11px;letter-spacing:3px;text-transform:uppercase;
 color:var(--vio2);border:1px solid var(--line2);border-radius:999px;padding:6px 14px;
 background:rgba(201,163,77,.08);margin-bottom:16px}
.title{font-size:clamp(34px,7vw,60px);line-height:1.02;margin:0 0 12px;font-weight:900;
 letter-spacing:-1.2px}
.title em{font-style:normal;
 background:linear-gradient(92deg,var(--gold2),var(--gold) 40%,var(--vio2));
 -webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--dim);max-width:640px;margin:0 auto 22px;font-size:16px}
.searchbar{display:flex;gap:10px;max-width:660px;margin:0 auto;flex-wrap:wrap}
.field{position:relative;flex:1 1 260px;min-width:0}
.field .ic{position:absolute;left:14px;top:50%;transform:translateY(-50%);width:20px;height:20px}
.field input{width:100%;padding:16px 16px 16px 44px;border-radius:14px;
 border:1px solid var(--line2);background:rgba(6,8,14,.85);color:var(--txt);font-size:16px;
 transition:border-color .18s,box-shadow .18s}
.field input:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 3px rgba(230,193,105,.12)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:9px;
 padding:16px 22px;border-radius:14px;border:none;cursor:pointer;font-weight:800;font-size:15px;
 background:linear-gradient(92deg,var(--gold2),var(--gold));color:#1a1408;
 box-shadow:0 10px 26px rgba(230,193,105,.22);white-space:nowrap}
.btn:hover{filter:brightness(1.05)}
.btn.sec{background:transparent;color:var(--txt);border:1px solid var(--line2);box-shadow:none}
.btn.vio{background:linear-gradient(92deg,var(--vio2),var(--vio));color:#1a1408;box-shadow:0 10px 26px rgba(201,163,77,.24)}
.btn:disabled{opacity:.5;cursor:not-allowed}
.autoreg{display:flex;align-items:center;gap:9px;justify-content:center;margin:16px auto 0;
 color:var(--dim);font-size:13px;max-width:640px;flex-wrap:wrap}
.tag{font-size:10px;letter-spacing:1.6px;text-transform:uppercase;color:var(--gold2);
 border:1px solid var(--gold3);border-radius:999px;padding:3px 9px;background:rgba(230,193,105,.08)}
.hint{text-align:center;color:var(--dim2);font-size:13px;margin:14px 0 0}
.hint strong{color:var(--gold2);cursor:pointer}
/* ---- banners ---- */
.banner{border-radius:var(--r-sm);padding:13px 16px;margin:16px 0;font-size:13.5px;
 border-left:3px solid var(--info);background:rgba(122,169,232,.08);color:var(--txt)}
.banner.warn{border-left-color:var(--warn);background:rgba(224,181,103,.09)}
.banner.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
.banner.ok{border-left-color:var(--ok);background:rgba(230,193,105,.09)}
/* ---- panels / cards ---- */
.panel{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);
 padding:18px;margin-bottom:16px;backdrop-filter:blur(8px);box-shadow:var(--sh)}
.galhead{display:flex;align-items:center;gap:11px;justify-content:space-between;
 margin-bottom:12px;flex-wrap:wrap}
.galhead h2{font-size:16px;margin:0;letter-spacing:.3px}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700}
.badge.ok,.confirmada{background:rgba(230,193,105,.16);color:var(--ok)}
.badge.warn,.ambigua,.declarada{background:rgba(224,181,103,.16);color:var(--warn)}
.badge.bad,.desconocida{background:rgba(224,122,139,.16);color:var(--bad)}
.badge.info{background:rgba(122,169,232,.16);color:var(--info)}
/* ---- recibo de envio (/cuenta) ---- */
.payline{display:flex;justify-content:space-between;gap:12px;padding:9px 0;
 border-bottom:1px solid var(--line);font-size:13px}
.payline:last-of-type{border-bottom:0}
.payline span{color:var(--dim)}
.payline b{color:var(--gold2);font-variant-numeric:tabular-nums;
 font-weight:800;word-break:break-all;text-align:right}
.honest{margin-top:12px;font-size:11.5px;color:var(--dim2);line-height:1.55;
 border-left:2px solid var(--gold3);padding-left:10px}
.card.receipt{border-color:var(--gold3);box-shadow:0 0 0 1px rgba(230,193,105,.10),
 0 14px 34px rgba(0,0,0,.34);background:linear-gradient(180deg,
 rgba(230,193,105,.05),rgba(255,255,255,0) 60%),var(--panel)}
/* ---- profile ---- */
.pcard{display:grid;grid-template-columns:auto 1fr;gap:20px;align-items:center}
@media(max-width:640px){.pcard{grid-template-columns:1fr}}
.avatar{width:96px;height:96px;border-radius:20px;object-fit:cover;
 border:1px solid var(--line2);background:rgba(6,8,14,.7)}
.avatar.ph{display:flex;align-items:center;justify-content:center;color:var(--dim2);font-size:11px;text-align:center}
.pname{font-size:24px;margin:0 0 4px;font-weight:800;letter-spacing:-.4px}
.uidrow{display:flex;align-items:center;gap:10px;margin:4px 0 8px;flex-wrap:wrap}
.uid{font-family:ui-monospace,Menlo,Consolas,monospace;color:var(--dim);font-size:13px}
.badges{display:flex;flex-wrap:wrap;gap:7px;margin-top:2px}
.btn.sm{padding:8px 12px;font-size:12px;border-radius:10px;box-shadow:none}
/* ---- gauges ---- */
.gauges{display:grid;grid-template-columns:repeat(auto-fit,minmax(148px,1fr));gap:12px;margin-top:18px}
.gauge{display:flex;align-items:center;gap:13px;background:var(--panel2);border:1px solid var(--line);
 border-radius:var(--r-sm);padding:12px}
.ring{--p:0;width:54px;height:54px;border-radius:50%;flex:0 0 auto;
 background:conic-gradient(var(--gold) calc(var(--p)*1%),rgba(255,255,255,.06) 0);
 display:grid;place-items:center;position:relative}
.ring::after{content:"";position:absolute;inset:6px;border-radius:50%;background:#141821}
.ring b{position:relative;font-size:12px;color:var(--gold2)}
.gauge .k{font-size:11px;text-transform:uppercase;letter-spacing:.6px;color:var(--dim2)}
.gauge .v{font-size:15px;font-weight:700}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin-top:16px}
.stat{background:var(--panel2);border:1px solid var(--line);border-radius:var(--r-sm);padding:12px}
.stat .k{font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:var(--dim2)}
.stat .v{font-size:19px;font-weight:800;color:var(--gold2);margin-top:3px}
.stat .v.na{color:var(--dim2);font-size:14px;font-weight:600}
/* ---- centro galaxy (M76 dashboard) ---- */
.gxcard{position:relative;overflow:hidden;border-radius:var(--r);padding:16px;
 border:1px solid var(--line2);margin:0 0 16px;
 background:linear-gradient(120deg,rgba(201,163,77,.09),rgba(230,193,105,.05) 55%,rgba(230,193,105,.06));
 box-shadow:var(--sh)}
.gxcard .gxhead{display:flex;align-items:center;gap:12px;padding-bottom:13px}
.gxcard .gxhead .gxav{display:grid;place-items:center;width:44px;height:44px;border-radius:50%;
 background:rgba(5,6,11,.55);border:1px solid var(--line2);flex:0 0 auto}
.gxcard .gxhead .gxt{font-size:17px;font-weight:800;letter-spacing:.2px}
.gxcard .gxhead .gxs{font-size:12px;color:var(--dim)}
.gxstats{display:grid;grid-template-columns:repeat(3,1fr);border-radius:var(--r-sm);
 border:1px solid rgba(255,255,255,.14);background:rgba(5,6,11,.42);overflow:hidden}
.gxstat{display:flex;flex-direction:column;align-items:center;gap:2px;padding:10px 4px;
 text-align:center}
.gxstat+.gxstat{border-left:1px solid rgba(255,255,255,.14)}
.gxstat .k{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.5px}
.gxstat .v{font-size:17px;font-weight:800}
.gxstat .v.neon{color:var(--neon2)}
.gxstat .v.gold{color:var(--goldw)}
.gxgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:13px 0 0}
.gxlink{display:flex;align-items:center;gap:11px;padding:11px 13px;border-radius:var(--r-sm);
 border:1px solid var(--line2);background:rgba(255,255,255,.03);color:var(--txt);
 transition:border-color .18s,background .18s,transform .18s}
.gxlink:hover{text-decoration:none;border-color:rgba(230,193,105,.5);
 background:rgba(230,193,105,.06);transform:translateY(-1px)}
.gxlink .gxi{display:grid;place-items:center;width:36px;height:36px;border-radius:50%;
 border:1px solid var(--line2);flex:0 0 auto}
.gxlink .gxlt{display:block;font-size:13.5px;font-weight:700}
.gxlink .gxls{display:block;font-size:11px;color:var(--dim2)}
/* ---- equipment boxes ---- */
.chips{display:flex;gap:7px;flex-wrap:wrap;margin-bottom:14px}
.chip{padding:7px 13px;border-radius:999px;border:1px solid var(--line2);
 background:rgba(255,255,255,.03);color:var(--dim);font-size:12px;font-weight:600;cursor:pointer}
.chip.on{color:var(--gold2);border-color:var(--gold3);background:rgba(230,193,105,.1)}
.items{display:grid;grid-template-columns:repeat(auto-fill,minmax(126px,1fr));gap:12px}
.item{background:var(--panel2);border:1px solid var(--line);border-radius:var(--r-sm);
 padding:10px;cursor:pointer;transition:transform .16s,border-color .16s,box-shadow .16s;
 position:relative;overflow:hidden}
.item:hover{transform:translateY(-4px);border-color:var(--line2);box-shadow:0 14px 30px rgba(0,0,0,.5)}
.item .thumb{aspect-ratio:1/1;border-radius:10px;background:rgba(6,8,14,.7);
 display:grid;place-items:center;overflow:hidden;border:1px solid var(--line)}
.item .thumb img{width:100%;height:100%;object-fit:contain}
.item .thumb .ph{color:var(--dim2);font-size:10px;text-align:center;padding:6px}
.item .nm{font-size:12.5px;margin:8px 0 3px;font-weight:700;line-height:1.25;
 overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.item .sl{font-size:10.5px;text-transform:uppercase;letter-spacing:.5px;color:var(--dim2)}
.item .rar{position:absolute;top:8px;left:8px;font-size:9.5px;font-weight:800;
 padding:2px 7px;border-radius:999px;letter-spacing:.4px}
.rar.BLUE{background:rgba(122,169,232,.9);color:#0d1420}
.rar.PURPLE{background:rgba(179,192,234,.9);color:#141a2c}
.rar.GOLD,.rar.RED{background:linear-gradient(92deg,var(--goldw),#c9a94f);color:#1a1408}
.rar.ORANGE{background:rgba(226,168,120,.9);color:#241a10}
.rar.GRAY,.rar.DEFAULT{background:rgba(154,164,189,.85);color:#141821}
/* ---- modal ---- */
.modal{position:fixed;inset:0;background:rgba(3,4,8,.78);backdrop-filter:blur(6px);
 display:none;align-items:center;justify-content:center;padding:18px;z-index:60}
.modal.on{display:flex}
.modal .box{background:var(--panel2);border:1px solid var(--line2);border-radius:var(--r);
 max-width:440px;width:100%;padding:20px;box-shadow:var(--sh)}
.kv{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;font-size:13px;margin-top:10px}
.kv .k{color:var(--dim2)}.kv .v{text-align:right;word-break:break-word}
/* ---- loader ---- */
.load{display:none;flex-direction:column;align-items:center;gap:14px;padding:34px}
.load.on{display:flex}
.spin{width:44px;height:44px;border-radius:50%;border:3px solid rgba(255,255,255,.1);
 border-top-color:var(--gold);animation:sp 1s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.skel{height:12px;border-radius:8px;width:100%;max-width:420px;
 background:linear-gradient(90deg,rgba(255,255,255,.05),rgba(255,255,255,.12),rgba(255,255,255,.05));
 background-size:200% 100%;animation:sk 1.3s ease-in-out infinite}
@keyframes sk{0%{background-position:200% 0}100%{background-position:-200% 0}}
.empty{text-align:center;color:var(--dim);padding:30px 12px}
.empty h3{margin:0 0 8px;color:var(--txt)}
/* ---- forms (likes / vendor) ---- */
label{display:block;font-size:13px;color:var(--dim);margin:12px 0 5px}
/* 16px es el minimo de los campos, no una preferencia estetica: iOS hace zoom
   a toda la pagina cuando se enfoca un campo por debajo de esa medida. */
input,select,textarea{font:inherit;font-size:16px;width:100%;padding:13px 14px;border-radius:11px;
 border:1px solid var(--line2);background:rgba(6,8,14,.85);color:var(--txt)}
input:focus,select:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 3px rgba(230,193,105,.12)}
.check{display:flex;gap:10px;align-items:flex-start;margin-top:14px;font-size:13px;color:var(--dim)}
.check input{width:auto;min-width:22px;height:22px;padding:0;margin-top:2px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:560px){.grid2{grid-template-columns:1fr}}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--dim2);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.5px}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace;word-break:break-all}
.token{background:rgba(6,8,14,.8);border:1px dashed var(--gold);border-radius:11px;padding:13px;font-size:13px}
.note{border-left:3px solid var(--gold);background:rgba(230,193,105,.08);padding:11px 14px;
 border-radius:8px;font-size:13px;margin-bottom:12px}
.note.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
.note.ok{border-left-color:var(--ok);background:rgba(230,193,105,.09)}
.dim{color:var(--dim)}.dim2{color:var(--dim2)}
.small{font-size:12.5px}
.sq{border-left:3px solid var(--vio)}
footer.foot{border-top:1px solid var(--line);margin-top:14px;padding:12px 16px;
 color:var(--dim2);font-size:12px}
.footin{max-width:1160px;margin:0 auto;display:flex;flex-direction:column;gap:6px;
 text-align:center;align-items:center}
.footrow{display:flex;align-items:center;justify-content:center;gap:6px 14px;flex-wrap:wrap}
.footbrand{font-weight:800;font-size:12.5px;letter-spacing:.6px;color:var(--gold2);
 white-space:nowrap}
.footbrand b{color:var(--txt)}
.footlegal{justify-content:space-between;gap:10px;color:var(--dim2)}
.footnote{margin:0;color:var(--dim2);font-size:11.5px;line-height:1.4}
.footcopy{margin:0;color:#5B6068;font-size:11px;line-height:1.4}
/* Enlaces del pie: texto plano subrayado, nunca botones. El pie es una linea
   de servicio de dos renglones como maximo. */
.social{display:inline-flex;flex-wrap:wrap;gap:12px;margin:0}
.social a{color:var(--dim);font-size:12px;font-weight:600;text-decoration:underline;
 text-underline-offset:3px;text-decoration-color:rgba(230,193,105,.40);
 white-space:nowrap}
.social a:hover{color:var(--gold2);text-decoration-color:var(--gold2)}
.social a svg{display:none}
/* Chip del desarrollador: texto subrayado, sin caja ni relleno. */
.devtt{display:inline-flex;align-items:center;gap:6px;
 color:var(--dim);font-weight:700;font-size:12px;text-decoration:underline;
 text-underline-offset:3px;text-decoration-color:rgba(230,193,105,.45);
 white-space:nowrap}
.devtt:hover{color:var(--gold2);text-decoration-color:var(--gold2)}
.devtt svg{width:14px;height:14px;flex:0 0 auto;color:var(--gold2)}
.devtt .devt{font-variant-numeric:tabular-nums}
.devk{font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim2)}
@media(max-width:560px){
 /* En movil, marca + dev arriba y los enlaces debajo: dos filas, sin apilar
    cada enlace en su propio renglon. */
 .footrow{gap:8px 14px}
 .footbrand{flex:1 1 100%}
 .social{margin-left:0;gap:12px}
}
.sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;
 clip:rect(0 0 0 0);white-space:nowrap;border:0}
/* M72 — discreet sponsor slots. In normal flow only: no fixed position, no
   overlay, no z-index. They read as a quiet card, never a pop-up. */
.slot{position:relative;background:linear-gradient(180deg,rgba(28,28,33,.55),rgba(20,20,24,.60));
 border:1px dashed var(--line2);border-radius:var(--r-sm);padding:16px 18px;margin:18px 0;
 display:grid;gap:6px}
.slot .slabel{position:absolute;top:-9px;left:14px;background:var(--bg2);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:9.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
.slot .stitle{display:flex;align-items:center;gap:8px;margin:2px 0 0;font-weight:800;
 font-size:14px;color:var(--gold2)}
.slot .stitle svg{color:var(--gold);flex:0 0 auto}
.slot .stext{margin:0;color:var(--dim);font-size:12.5px}
.slot .scta{margin:6px 0 0}
.slot .scta a{color:var(--gold);font-weight:700;font-size:12.5px;text-decoration:none}
.slot .scta a:hover{text-decoration:underline}
/* Footer social bar: texto subrayado, no botones ni cajas. */
.social{display:inline-flex;flex-wrap:wrap;gap:12px;margin:0}
.social a{display:inline-flex;align-items:center;gap:6px;color:var(--dim);
 font-size:12px;font-weight:600;text-decoration:underline;text-underline-offset:3px;
 text-decoration-color:rgba(230,193,105,.40);white-space:nowrap}
.social a:hover{color:var(--gold2);text-decoration-color:var(--gold2)}
.social a svg{display:none}
/* M72 — premium card polish. Slightly stronger depth and a text-shadow on the
   name so it stays legible over a bright avatar. */
.pcard{position:relative}
.pname{text-shadow:0 2px 14px rgba(0,0,0,.55)}
.avatar{box-shadow:0 0 0 1px rgba(230,193,105,.20),0 14px 30px -18px rgba(0,0,0,.6)}
.item{transition:transform .14s,border-color .14s,box-shadow .14s;cursor:pointer}
.item:hover{transform:translateY(-3px);border-color:var(--line2);
 box-shadow:0 12px 26px rgba(0,0,0,.45)}
.item:focus-visible{outline:2px solid var(--vio2);outline-offset:2px}
@media(max-width:640px){.slot{padding:14px 14px}}

/* -------------------- */
/* M75 — refinamiento visual. Bordes neon sutiles, tipografia nitida y una  */
/* composicion mas calmada. Solo CSS: no anade recursos ni scripts.          */
/* -------------------- */
/* Header mas compacto y minimalista. */
.top .inner{padding:9px 16px;gap:12px}
.emblem{width:38px;height:38px}
.brand .nm{font-size:17px}
.brand .sb{font-size:10px;letter-spacing:2.1px}
nav.menu a{padding:7px 12px;font-size:12.5px}
header.top{box-shadow:0 1px 0 rgba(255,255,255,.05),0 14px 34px -26px rgba(0,0,0,.85)}
nav.menu a{transition:color .15s,background .15s,border-color .15s}

.brand .nm{text-shadow:none}
/* Hero mas ajustado: menos aire, mas foco. */
.hero{padding:24px 8px 8px}
/* Tarjeta de perfil: borde neon sutil y profundidad premium. */
.pcard{padding:20px;border-radius:var(--r);border:1px solid var(--line2);
 background:linear-gradient(180deg,rgba(28,28,33,.58),rgba(20,20,24,.64));
 box-shadow:var(--sh)}
.pname{letter-spacing:-.4px}
.avatar{box-shadow:0 0 0 1px rgba(230,193,105,.22),0 14px 30px -18px rgba(0,0,0,.6)}
/* Paneles y metricas: borde definido, brillo contenido. */
.panel{box-shadow:var(--sh)}
.stat,.gauge{border-color:var(--line2);box-shadow:none}
.stat .v{text-shadow:none}
.gauge .ring{box-shadow:0 10px 24px -18px rgba(0,0,0,.7)}
/* Inventario: borde neon al pasar el cursor. */
.item:hover{border-color:var(--line2);
 box-shadow:0 18px 34px -22px rgba(0,0,0,.75)}
/* Modales: borde neon y entrada suave. */
.modal .box{border-color:var(--line2);box-shadow:var(--sh)}
.modal.on .box{animation:pop .16s ease-out}
@keyframes pop{from{transform:translateY(6px) scale(.985);opacity:.6}to{transform:none;opacity:1}}
/* Botones y foco: brillo contenido. */
.btn{transition:transform .16s ease,box-shadow .16s ease,filter .16s ease;
 box-shadow:0 14px 30px -18px rgba(0,0,0,.7)}
.btn:hover{transform:translateY(-1px)}
.btn.vio{box-shadow:0 14px 30px -18px rgba(0,0,0,.7)}
.field input:focus{box-shadow:0 0 0 3px rgba(230,193,105,.14)}
/* Slots de patrocinio: mas discretos aun, sin ganar protagonismo. */
.slot:hover{border-color:var(--line2)}
h2,.galhead h2{letter-spacing:.2px}
/* M76 — Adsterra unit: same normal-flow contract as the house slots. Only
   rendered when the operator opts in; otherwise the markup is absent entirely. */
.adslot{position:relative;background:linear-gradient(180deg,rgba(28,28,33,.55),rgba(20,20,24,.60));
 border:1px dashed var(--line2);border-radius:var(--r-sm);padding:16px 18px;margin:18px 0;
 display:grid;gap:6px;min-height:60px}
.adslot .slabel{position:absolute;top:-9px;left:14px;background:var(--bg2);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:9.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
/* M76 — result / status screen. A calm, high-contrast log: one row per fact,
   each with its icon, and a prominent status flag. */
.resultcard{position:relative;border:1px solid var(--line2);border-radius:var(--r);
 padding:24px 22px;background:linear-gradient(180deg,rgba(28,28,33,.58),rgba(20,20,24,.64));
 box-shadow:var(--sh)}
.rflag{display:inline-block;font-size:11px;letter-spacing:1.6px;text-transform:uppercase;
 font-weight:800;padding:5px 12px;border-radius:999px;margin-bottom:12px}
.rflag.ok{color:#1a1408;background:linear-gradient(92deg,var(--gold2),var(--gold))}
.rflag.warn{color:#1a1408;background:linear-gradient(92deg,var(--gold2),var(--gold))}
.rhead{font-size:26px;margin:0 0 14px;letter-spacing:-.4px;font-weight:800}
.rows{display:grid;gap:10px;margin:16px 0 6px}
.rrow{display:grid;grid-template-columns:34px 1fr auto;align-items:center;gap:12px;
 background:var(--panel2);border:1px solid var(--line2);border-radius:var(--r-sm);
 padding:13px 15px}
.ric{display:grid;place-items:center;width:34px;height:34px;border-radius:50%;
 border:1px solid var(--line2);background:rgba(230,193,105,.06);color:var(--gold2)}
.ric svg{width:17px;height:17px}
.rlabel{font-size:12px;letter-spacing:1.2px;text-transform:uppercase;color:var(--dim2);
 font-weight:700}
.rval{font-size:20px;font-weight:800;color:var(--gold2);font-family:ui-monospace,Menlo,Consolas,monospace}
.rval.na{color:var(--dim2);font-size:14px;font-family:inherit}
/* M85 — banda antes/despues. Solo se dibuja con dos contadores medidos; el
   resto del tiempo dice por que no hay numero en vez de fabricar un delta. */
.rdelta{display:flex;align-items:center;justify-content:center;gap:14px;flex-wrap:wrap;
 margin:14px 0 4px;padding:16px 18px;border:1px solid var(--line2);border-radius:var(--r);
 background:linear-gradient(135deg,rgba(230,193,105,.10),rgba(230,193,105,.02));
 box-shadow:inset 0 0 0 1px rgba(230,193,105,.06)}
.rdslot{display:flex;flex-direction:column;align-items:center;gap:2px;min-width:88px}
.rdk{font-size:10.5px;letter-spacing:1.4px;text-transform:uppercase;color:var(--dim2);
 font-weight:700}
.rdv{font-size:26px;font-weight:800;color:var(--txt);
 font-family:ui-monospace,Menlo,Consolas,monospace}
.rdarrow{color:var(--gold2);font-size:20px;opacity:.8}
.rdbadge{font-size:15px;font-weight:800;padding:4px 13px;border-radius:999px;
 font-family:ui-monospace,Menlo,Consolas,monospace;letter-spacing:.4px}
.rdbadge.up{color:#1a1408;background:linear-gradient(92deg,var(--gold2),var(--gold));
 box-shadow:0 0 16px rgba(240,215,155,.35)}
.rdbadge.down{color:#1a0808;background:linear-gradient(92deg,#e69a9a,#c96a6a)}
.rdbadge.flat{color:#1a1408;background:linear-gradient(92deg,var(--gold2),var(--gold))}
.rdelta.na{display:block;background:rgba(255,255,255,.02);border-style:dashed}
.rdna{margin:0;color:var(--dim2);font-size:12.5px;text-align:center;line-height:1.5}
.rdna b{color:var(--txt)}
.meta{display:flex;flex-wrap:wrap;gap:8px 18px;margin-top:16px;padding-top:14px;
 border-top:1px solid var(--line);font-size:12.5px;color:var(--dim2)}
.meta b{color:var(--txt);font-weight:600}
/* M76 — glassmorphism: cristal esmerilado en paneles y tarjetas, como la
   referencia. Solo se intensifica el desenfoque ya presente; no se anade
   ningun recurso, script ni fuente externa. */
.panel,.resultcard,.pcard,.stat,.gauge,.slot,.adslot{
 -webkit-backdrop-filter:blur(14px) saturate(140%);
 backdrop-filter:blur(14px) saturate(140%)}
header.top{-webkit-backdrop-filter:blur(14px) saturate(140%);
 backdrop-filter:blur(14px) saturate(140%)}
/* Acento neon cian en los bordes activos y el foco, junto al dorado. */
nav.menu a.on{border-color:rgba(230,193,105,.45);
 background:linear-gradient(180deg,rgba(230,193,105,.10),rgba(230,193,105,.06))}
.field input:focus{border-color:var(--neon);box-shadow:0 0 0 3px rgba(230,193,105,.12)}
.chip.on{color:var(--neon2);border-color:rgba(230,193,105,.5);
 background:rgba(230,193,105,.10)}
@media(prefers-reduced-motion:reduce){
 .modal.on .box{animation:none}
 .item{transition:none}
}
/* -------------------- */
/* Bridge: markup shared with the admin panel.                        */
/* The admin pages are built from generic classes (.card, .row, .grid, */
/* .pager) that predate this stylesheet. They are defined here so the  */
/* panel looks native on the premium palette instead of carrying a     */
/* second, older theme of its own.                                    */
/* -------------------- */
/* Base elements the admin markup relies on but the premium shell declares
   only for its own components. Sized to match the premium scale. */
h1{font-size:20px;margin:0 0 10px}
h3{font-size:15px;margin:0 0 8px}
p{margin:0 0 10px}
ul{margin:0 0 10px;padding-left:20px}
li{margin:2px 0}
button{font:inherit;width:100%;padding:11px 12px;border-radius:9px;
border:1px solid var(--line);background:var(--gold);color:#1a1408;font-weight:700;
cursor:pointer;margin-top:12px}
button.ghost{background:transparent;color:var(--txt);border:1px solid var(--line)}
button.danger{background:var(--bad);color:#1a0f12}
button:disabled{opacity:.5;cursor:not-allowed}
.right{text-align:right}
/* WCAG 2.5.8: interactive targets should be at least 24x24 CSS pixels. */
header a,.card>a{display:inline-block;min-height:24px;line-height:24px}
input[type=checkbox]{width:24px;height:24px;min-width:24px;padding:0;
flex:0 0 auto;margin-top:1px}
.card,.panel{background:var(--panel);border:1px solid var(--line);
border-radius:var(--r-sm);padding:16px;margin-bottom:14px}
/* ---- Alas de color: fondo difuminado de las cajas sin imagen ----
   Cada caja lleva un halo radial tenue detras de su contenido. El halo se pinta
   con ``z-index:-1`` y ``isolation:isolate``: queda por encima del fondo de la
   tarjeta pero por debajo del texto, asi que nunca tapa nada. El degradado se
   desvanece antes del borde, de modo que no hace falta recortar la caja (y no
   se cortan los desplegables que viven dentro de algunas tarjetas).
   El tono se elige con ``--wing``; si una caja no dice nada, hereda el dorado. */
.card,.panel,.gxcard,.pcard,.plan,.appcard,.acard,.pact,.pstat,.apicard,.receipt{
 position:relative;isolation:isolate}
.card::before,.panel::before,.gxcard::before,.pcard::before,.plan::before,
.appcard::before,.acard::before,.pact::before,.pstat::before,.apicard::before{
 content:"";position:absolute;inset:0;z-index:-1;border-radius:inherit;
 pointer-events:none;background:var(--wing,none)}
.card.receipt::before,.card.receipt::after{content:none}
/* Tonos disponibles. Son deliberadamente suaves: el halo acompaña a la caja, no
   compite con el texto ni con el boton. */
.wing-gold{--wing:radial-gradient(120% 130% at 12% 0%,rgba(230,193,105,.16),transparent 62%),
 radial-gradient(100% 120% at 100% 100%,rgba(230,193,105,.07),transparent 60%)}
.wing-warm{--wing:radial-gradient(120% 130% at 88% 0%,rgba(232,163,61,.14),transparent 62%),
 radial-gradient(110% 120% at 0% 100%,rgba(201,163,77,.07),transparent 60%)}
.wing-neon{--wing:radial-gradient(120% 130% at 50% 0%,rgba(240,215,155,.15),transparent 64%),
 radial-gradient(100% 120% at 10% 100%,rgba(230,193,105,.06),transparent 60%)}
.wing-cyan{--wing:radial-gradient(120% 130% at 85% 5%,rgba(122,169,232,.14),transparent 62%),
 radial-gradient(110% 120% at 0% 100%,rgba(122,169,232,.06),transparent 60%)}
.wing-violet{--wing:radial-gradient(120% 130% at 15% 0%,rgba(176,138,60,.15),transparent 62%),
 radial-gradient(110% 120% at 100% 100%,rgba(200,150,220,.07),transparent 60%)}
.wing-rose{--wing:radial-gradient(120% 130% at 90% 0%,rgba(224,122,139,.13),transparent 62%),
 radial-gradient(110% 120% at 0% 100%,rgba(224,122,139,.05),transparent 60%)}
.wing-emerald{--wing:radial-gradient(120% 130% at 10% 0%,rgba(110,196,164,.13),transparent 62%),
 radial-gradient(110% 120% at 100% 100%,rgba(110,196,164,.05),transparent 60%)}
.wing-slate{--wing:radial-gradient(120% 130% at 50% 0%,rgba(150,170,200,.12),transparent 64%),
 radial-gradient(110% 120% at 100% 100%,rgba(150,170,200,.05),transparent 60%)}
/* Sin clase: las cajas de una misma columna rotan de tono para que la pagina no
   se vea monocroma. El rotado es por posicion, asi que no hay que tocar las
   plantillas una a una. */
.wrap>.card,.wrap>.panel,.wrap-app>.card,.wrap-app>.panel{
 --wing:radial-gradient(120% 130% at 12% 0%,rgba(230,193,105,.14),transparent 62%),
  radial-gradient(110% 120% at 100% 100%,rgba(230,193,105,.05),transparent 60%)}
.wrap>*:nth-child(5n+2).card,.wrap>*:nth-child(5n+2).panel,
.wrap-app>*:nth-child(5n+2).card,.wrap-app>*:nth-child(5n+2).panel{
 --wing:radial-gradient(120% 130% at 85% 5%,rgba(122,169,232,.13),transparent 62%),
  radial-gradient(110% 120% at 0% 100%,rgba(122,169,232,.05),transparent 60%)}
.wrap>*:nth-child(5n+3).card,.wrap>*:nth-child(5n+3).panel,
.wrap-app>*:nth-child(5n+3).card,.wrap-app>*:nth-child(5n+3).panel{
 --wing:radial-gradient(120% 130% at 12% 0%,rgba(110,196,164,.12),transparent 62%),
  radial-gradient(110% 120% at 100% 100%,rgba(110,196,164,.05),transparent 60%)}
.wrap>*:nth-child(5n+4).card,.wrap>*:nth-child(5n+4).panel,
.wrap-app>*:nth-child(5n+4).card,.wrap-app>*:nth-child(5n+4).panel{
 --wing:radial-gradient(120% 130% at 88% 0%,rgba(232,163,61,.12),transparent 62%),
  radial-gradient(110% 120% at 0% 100%,rgba(201,163,77,.05),transparent 60%)}
.wrap>*:nth-child(5n+5).card,.wrap>*:nth-child(5n+5).panel,
.wrap-app>*:nth-child(5n+5).card,.wrap-app>*:nth-child(5n+5).panel{
 --wing:radial-gradient(120% 130% at 15% 0%,rgba(200,150,220,.11),transparent 62%),
  radial-gradient(110% 120% at 100% 100%,rgba(200,150,220,.05),transparent 60%)}
/* La consola ya rotula sus propias cajas: ahi el halo solo añade textura. */
body[data-shell="app"] .appcard::before{opacity:.75}
body[data-shell="app"] .gxcard::before{opacity:.6}
/* Los botones anchos de una caja sin imagen tambien llevan su halo, para que el
   pie de la tarjeta no quede plano. */
.card .btn.sec{position:relative;isolation:isolate}
.card .btn.sec::before{content:"";position:absolute;inset:0;z-index:-1;border-radius:inherit;
 pointer-events:none;background:var(--wing,radial-gradient(120% 160% at 50% 0%,
 rgba(230,193,105,.10),transparent 70%))}
/* Banda grafica que abre la primera caja de una pagina del menu. La mascara
   radial desvanece los cuatro bordes del dibujo sobre el fondo de la tarjeta,
   de modo que la imagen no termina en un corte recto. */
.banner{position:relative;margin:-16px -16px 14px;border-radius:var(--r-sm) var(--r-sm) 0 0;
 overflow:hidden;background:
  radial-gradient(120% 90% at 50% 0%,rgba(230,193,105,.14),transparent 70%),
  linear-gradient(180deg,#161a1f,#0c0e11);border-bottom:1px solid var(--line)}
.banner svg{display:block;width:100%;height:132px;
 -webkit-mask-image:radial-gradient(125% 125% at 50% 45%,#000 52%,transparent 100%);
 mask-image:radial-gradient(125% 125% at 50% 45%,#000 52%,transparent 100%)}
@media(max-width:560px){.banner svg{height:112px}}
/* La consola tiene su propio relleno de tarjeta (``.appcard``), distinto del
   ``.card``/``.panel`` de las paginas publicas, asi que la banda se pega a sus
   bordes con su propio margen negativo. */
body[data-shell="app"] .appcard .banner{margin:-14px -14px 12px}
body[data-shell="app"] .appcard .banner svg{height:118px}
/* ---- Mi perfil (M88) ---- */
.phero{display:flex;align-items:center;gap:15px;padding:16px;border-radius:var(--r);
 border:1px solid var(--line2);background:var(--grad-warm);
 box-shadow:0 3px 10px rgba(0,0,0,.5)}
.pav{position:relative;flex:0 0 auto;line-height:0;border-radius:22px;
 box-shadow:0 0 0 1px rgba(230,193,105,.35),0 6px 18px -8px rgba(0,0,0,.9)}
.pav .avsvg{display:block;border-radius:22px}
.pwho{min-width:0}
.pkick{font-size:10.5px;letter-spacing:.16em;text-transform:uppercase;color:var(--dim2);
 font-weight:800}
.ptitle{margin:2px 0 3px;font-family:var(--fcond);font-size:30px;line-height:1;
 font-weight:800;letter-spacing:.5px}
.psub{margin:0;font-size:12.5px;color:var(--dim)}
.pstats{display:grid;grid-template-columns:repeat(3,1fr);gap:9px;margin-top:12px}
.pstat{display:flex;flex-direction:column;align-items:center;gap:3px;padding:12px 6px;
 border-radius:var(--r-sm);border:1px solid var(--line);background:var(--nav-item);
 text-align:center;min-width:0}
.pstat .pk{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--dim2);
 font-weight:700}
.pstat .pv{font-size:17px;font-weight:800;font-family:var(--fcond);letter-spacing:.4px}
.pstat .pv.gold{color:var(--gold2)}
.pstat .pv.neon{color:var(--neon)}
.pcard{margin-top:12px;padding:15px;border-radius:var(--r);border:1px solid var(--line);
 background:var(--card2)}
.pcard .phead{display:flex;align-items:center;justify-content:space-between;gap:10px;
 margin-bottom:9px}
.pcard .phead h2{margin:0;font-size:14.5px;font-weight:800;letter-spacing:.2px}
.ptag{font-size:10.5px;font-weight:700;padding:4px 9px;border-radius:999px;
 color:var(--gold2);border:1px solid rgba(230,193,105,.4);background:rgba(230,193,105,.09);
 white-space:nowrap}
.pdim{margin:0 0 10px;font-size:12px;color:var(--dim)}
.ptag.free{color:var(--ok);border-color:rgba(79,209,165,.4);background:rgba(79,209,165,.10)}
.pbar{height:8px;border-radius:999px;overflow:hidden;background:rgba(5,8,11,.6);
 border:1px solid var(--line)}
.pbar>span{display:block;height:100%;border-radius:999px;
 background:linear-gradient(90deg,var(--gold2),#ffd777);
 box-shadow:0 0 10px -2px var(--gold2)}
.ptiers{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.ptier{display:flex;flex-direction:column;gap:2px;padding:10px 9px;border-radius:var(--r-sm);
 border:1px solid var(--line);background:var(--nav-item);text-decoration:none;
 color:var(--dim);transition:border-color .18s,transform .18s}
.ptier:hover{border-color:var(--gold2);transform:translateY(-1px);text-decoration:none}
.ptier b{font-size:12.5px;color:var(--txt)}
.ptier span{font-size:15px;font-weight:800;font-family:var(--fcond);color:var(--gold2)}
.ptier i{font-style:normal;font-size:10.5px;color:var(--dim2)}
@media(max-width:420px){.ptiers{grid-template-columns:1fr}}
.ptable{display:flex;flex-direction:column}
.prow{display:flex;align-items:center;justify-content:space-between;gap:12px;
 padding:9px 0;border-top:1px solid var(--line);font-size:13px}
.prow:first-child{border-top:0}
.prow .pk{color:var(--dim);flex:0 0 auto}
.prow .pval{font-weight:700;text-align:right;overflow:hidden;text-overflow:ellipsis;
 white-space:nowrap;min-width:0}
/* Coleccion de avatares: cada celda es un formulario POST, no un boton JS. */
.avg{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.avcell{margin:0}
.avcell button{display:flex;flex-direction:column;align-items:center;gap:7px;width:100%;
 padding:11px 6px;border-radius:14px;cursor:pointer;color:var(--dim);
 border:1px solid var(--line);background:var(--nav-item);
 transition:border-color .18s,transform .18s,box-shadow .18s,color .18s}
.avcell button:hover{transform:translateY(-2px);color:var(--txt)}
.avcell .avsvg{border-radius:20px;transition:filter .2s}
.avcell button:hover .avsvg{filter:drop-shadow(0 0 9px rgba(255,255,255,.28))}
.avcell .avnm{font-size:11.5px;font-weight:700;letter-spacing:.2px}
.avcell.on button{border-color:var(--gold2);color:var(--gold2);
 box-shadow:0 0 0 1px rgba(230,193,105,.35),0 6px 16px -10px var(--gold2)}
.avcell.on .avsvg{filter:drop-shadow(0 0 8px rgba(230,193,105,.55))}
@media(max-width:420px){.avg{grid-template-columns:repeat(2,1fr)}}
.pacts{display:grid;grid-template-columns:repeat(2,1fr);gap:9px}
.pact{display:flex;align-items:center;gap:10px;padding:12px;border-radius:var(--r-sm);
 border:1px solid var(--line);background:var(--nav-item);color:var(--txt);
 font-size:12.5px;font-weight:700;text-decoration:none;
 transition:border-color .18s,background .18s,transform .18s}
.pact:hover{border-color:var(--gold2);background:rgba(230,193,105,.08);
 text-decoration:none;transform:translateY(-1px)}
.pact .pic{display:grid;place-items:center;width:32px;height:32px;border-radius:10px;
 flex:0 0 auto;color:var(--gold2);background:rgba(230,193,105,.09);
 border:1px solid rgba(230,193,105,.28)}
.pact .pic svg{width:17px;height:17px}
.plist{list-style:none;margin:0;padding:0}
.plit{display:flex;align-items:center;justify-content:space-between;gap:12px;
 padding:9px 0;border-top:1px solid var(--line);font-size:12.5px}
.plit:first-child{border-top:0}
.plit.empty{color:var(--dim);display:block;line-height:1.5}
.plit .plr{color:var(--dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.plit .pla{font-weight:800;font-family:var(--fcond);font-size:14px;letter-spacing:.4px}
.plit .pla.ok{color:var(--ok)}
.plit .pla.warn{color:#ffd166}
.plink{font-size:11.5px;font-weight:700;color:var(--gold2);text-decoration:none}
.pbtn{display:inline-flex;align-items:center;justify-content:center;gap:9px;width:100%;
 padding:13px;border-radius:var(--r-sm);cursor:pointer;font:inherit;font-size:13.5px;
 font-weight:800;border:1px solid var(--line2);background:var(--nav-item);color:var(--txt);
 transition:border-color .18s,background .18s,color .18s}
.pbtn svg{width:17px;height:17px}
.pbtn.danger{color:#ff9aa8;border-color:rgba(255,107,138,.4)}
.pbtn.danger:hover{background:rgba(255,107,138,.12);border-color:#ff6b8a}
.pcard.pout{margin-bottom:6px}
/* Sombreado difuminado delgado y colorido en los iconos del armazon. Cada
   superficie define su tono; el halo es tenue a proposito para no ensuciar. */
.gxi svg,.pic svg,.mnav .drawer a svg,.pact .pic svg{
 filter:drop-shadow(0 0 4px color-mix(in srgb,currentColor 55%,transparent))}
.mnav .drawer a{transition:background .15s,border-color .15s,color .15s,box-shadow .2s}
.mnav .drawer a:hover{box-shadow:0 0 14px -6px var(--gold2),inset 0 1px 0 rgba(255,255,255,.06)}
/* Entrada suave al cambiar de pagina o de pantalla. ``prefers-reduced-motion``
   la desactiva: la accesibilidad manda sobre la decoracion. */
@keyframes pagein{from{opacity:0;transform:translateY(9px)}to{opacity:1;transform:none}}
@keyframes screenin{from{opacity:0;transform:translateY(7px) scale(.995)}to{opacity:1;transform:none}}
.wrap,.wrap-app,.hero,.screen.active{animation:pagein .42s cubic-bezier(.22,.61,.36,1) both}
.screen.active{animation-name:screenin}
.appcard,.panel,.card,.gxcard,.pcard,.pstat,.plan,.pact,.gxlink,.avcell{
 animation:cardin .5s cubic-bezier(.22,.61,.36,1) both}
@keyframes cardin{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.appcard:nth-child(2),.pstat:nth-child(2),.gxlink:nth-child(2),.avcell:nth-child(2),
.pact:nth-child(2),.plan:nth-child(2){animation-delay:.05s}
.appcard:nth-child(3),.pstat:nth-child(3),.gxlink:nth-child(3),.avcell:nth-child(3),
.pact:nth-child(3),.plan:nth-child(3){animation-delay:.1s}
.appcard:nth-child(4),.gxlink:nth-child(4),.avcell:nth-child(4),.pact:nth-child(4),
.plan:nth-child(4){animation-delay:.15s}
.gxlink:nth-child(5),.avcell:nth-child(5){animation-delay:.2s}
.avcell:nth-child(6){animation-delay:.25s}
a,button,input,select,textarea{transition:color .16s,border-color .16s,background-color .16s}
@media (prefers-reduced-motion:reduce){
 .wrap,.wrap-app,.hero,.screen.active,.appcard,.panel,.card,.gxcard,.pcard,.pstat,
 .plan,.pact,.gxlink,.avcell{animation:none}
 a,button,input,select,textarea{transition:none}
}
/* ---- Acceso y alta (M88): una sola tarjeta, con el borde vivo y el formulario
   como protagonista. Los campos llevan icono y el foco dibuja un halo tenue; el
   resto de la pagina queda deliberadamente en silencio. ---- */
.authwrap{max-width:470px;margin:0 auto;padding:22px 16px 44px}
.authcard{position:relative;overflow:hidden;padding:24px 20px 22px;border-radius:22px;
 border:1px solid var(--line2);background:var(--card2);
 box-shadow:0 22px 50px -30px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,255,255,.04)}
.authcard::before{content:"";position:absolute;inset:-1px -1px auto;height:2px;
 background:linear-gradient(90deg,transparent,var(--gold2),transparent);opacity:.85}
.authcard::after{content:"";position:absolute;top:-70px;right:-60px;width:190px;height:190px;
 border-radius:50%;pointer-events:none;
 background:radial-gradient(circle,rgba(230,193,105,.16),transparent 68%)}
.authhead{position:relative;text-align:center;margin-bottom:18px}
.authemblem{display:grid;place-items:center;width:56px;height:56px;margin:0 auto 12px;
 border-radius:18px;color:var(--gold2);
 border:1px solid rgba(230,193,105,.34);background:rgba(230,193,105,.08);
 box-shadow:0 0 24px -8px var(--gold2)}
.authemblem svg{width:27px;height:27px}
.authhead h1{margin:0 0 6px;font-family:var(--fcond);font-size:33px;line-height:1;
 font-weight:800;letter-spacing:.5px}
.authhead p{margin:0;font-size:13px;color:var(--dim);line-height:1.5}
.authform .afield{margin-top:13px}
.authform label{display:block;margin-bottom:6px;font-size:11.5px;font-weight:700;
 letter-spacing:.08em;text-transform:uppercase;color:var(--dim2)}
.ainput{position:relative;display:flex;align-items:center}
.ainput>svg{position:absolute;left:13px;width:18px;height:18px;color:var(--dim2);
 pointer-events:none;transition:color .18s}
.ainput input{width:100%;padding:14px 46px 14px 41px;font-size:16px;border-radius:13px;
 color:var(--txt);border:1px solid var(--line2);background:rgba(6,9,12,.75)}
.ainput input::placeholder{color:var(--dim2)}
.ainput input:focus{outline:none;border-color:var(--gold2);
 box-shadow:0 0 0 3px rgba(230,193,105,.13),0 0 20px -10px var(--gold2)}
.ainput:focus-within>svg{color:var(--gold2)}
.apeek{position:absolute;right:6px;display:grid;place-items:center;width:36px;height:36px;
 padding:0;cursor:pointer;border-radius:10px;color:var(--dim2);border:1px solid transparent;
 background:transparent;transition:color .18s,background .18s}
.apeek:hover{color:var(--gold2);background:rgba(230,193,105,.09)}
.apeek svg{width:18px;height:18px}
.apeek .off{display:none}
.apeek.on .on{display:none}
.apeek.on .off{display:block}
.arow{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:12px;
 font-size:12.5px;color:var(--dim)}
.arow a{color:var(--gold2);font-weight:700}
.acheck{display:flex;align-items:flex-start;gap:9px;margin-top:14px;font-size:12.5px;
 color:var(--dim);cursor:pointer;line-height:1.45}
.acheck input{flex:0 0 auto;width:17px;height:17px;margin-top:1px;accent-color:#e6c169}
.abtn{display:flex;align-items:center;justify-content:center;gap:9px;width:100%;
 margin-top:16px;padding:15px;border:0;border-radius:14px;cursor:pointer;font:inherit;
 font-size:14.5px;font-weight:800;letter-spacing:.3px;color:#17120a;
 background:linear-gradient(92deg,var(--gold2),#ffd777);
 box-shadow:0 14px 30px -16px rgba(230,193,105,.75)}
.abtn:hover{filter:brightness(1.05);transform:translateY(-1px)}
.abtn svg{width:18px;height:18px}
.afoot{margin:14px 0 0;text-align:center;font-size:12.5px;color:var(--dim)}
.afoot a{color:var(--gold2);font-weight:700}
.atrust{display:flex;align-items:center;justify-content:center;gap:7px;margin-top:14px;
 padding-top:13px;border-top:1px solid var(--line);font-size:11.5px;color:var(--dim2)}
.atrust svg{width:15px;height:15px;color:var(--gold2)}
.aside{max-width:470px;margin:0 auto}
.aside .acard{display:flex;align-items:center;gap:11px;margin-top:11px;padding:13px 14px;
 border-radius:var(--r-sm);border:1px solid var(--line);background:var(--card2)}
.aside .acard .ai{display:grid;place-items:center;width:34px;height:34px;flex:0 0 auto;
 border-radius:11px;color:var(--gold2);background:rgba(230,193,105,.08);
 border:1px solid rgba(230,193,105,.26)}
.aside .acard .ai svg{width:17px;height:17px}
.aside .acard b{display:block;font-size:13px}
.aside .acard span{font-size:12px;color:var(--dim)}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.row>*{flex:1 1 auto;min-width:0}
.row input,.row select,.row button,.row form{max-width:100%}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
/* Rejilla de tarjetas grandes (planes, herramientas). Columnas mas anchas y
   menos altas que la version anterior: el precio y las ventajas se leen de un
   vistazo sin que la tarjeta crezca en una lista larga. */
.grid-cards{grid-template-columns:repeat(auto-fit,minmax(260px,1fr));
 justify-content:center;gap:16px;align-items:start;max-width:1000px;margin:0 auto}
.grid-cards>.card{display:flex;flex-direction:column;margin-bottom:0;height:auto}
.grid-cards>.card>a.btn,.grid-cards>.card>span.btn{margin-top:auto}
.grid-cards>.card>a.btn:first-of-type,.grid-cards>.card>span.btn:first-of-type{margin-top:16px}
.pager{display:flex;gap:8px;align-items:center;justify-content:space-between;margin-top:12px}
.pager a,.pager span{padding:8px 12px;border:1px solid var(--line);border-radius:8px;
text-decoration:none;color:var(--txt)}
.danger{background:var(--bad);color:#1a0f12}
.ghost{background:transparent;color:var(--txt);border:1px solid var(--line)}
/* Request lifecycle states, used by the admin request table. */
.recibida,.en_cola{background:rgba(122,169,232,.16);color:var(--info)}
.enviada_por_proveedor{background:rgba(201,163,77,.18);color:var(--vio2)}
.incierta,.no_disponible,.paused{background:rgba(224,181,103,.16);color:var(--warn)}
.rechazada,.error{background:rgba(224,122,139,.16);color:var(--bad)}
.active{background:rgba(230,193,105,.16);color:var(--ok)}
.deleted{background:rgba(154,164,189,.16);color:var(--dim)}

/* ---- page components ported from the retired per-page stylesheets ---- */
.brand .nm i{color:var(--gold);font-style:normal}
.brand .nm u{color:var(--gold2);text-decoration:none}
.dot{width:8px;height:8px;border-radius:50%;background:var(--warn); box-shadow:none}
.hero::before{content:"";position:absolute;inset:0;pointer-events:none; background: radial-gradient(520px 200px at 15% 0%,rgba(230,193,105,.13),transparent 70%), radial-gradient(400px 180px at 100% 100%,rgba(122,169,232,.08),transparent 70%)}
.hero>*{position:relative}
h1.title{font-size:clamp(25px,6.2vw,40px);margin:0 0 8px;letter-spacing:.6px; font-weight:800;line-height:1.05}
h1.title em{font-style:normal;background:linear-gradient(90deg,var(--gold2),var(--gold)); -webkit-background-clip:text;background-clip:text;color:transparent}
.btn:active{transform:translateY(0)}
.btn.sec:hover{border-color:var(--gold);color:var(--gold2)}
.autoreg .tag{border:1px solid var(--line2);background:var(--panel);border-radius:999px; padding:4px 10px;font-weight:600}
.panel.sq{border-radius:6px}
.panel h2{font-size:15px;margin:0 0 12px;letter-spacing:.4px}
.pcard .cover{height:96px;background: linear-gradient(120deg,rgba(230,193,105,.22),transparent 60%), linear-gradient(300deg,rgba(122,169,232,.16),transparent 60%),#131316; border-bottom:1px solid var(--line)}
.pcard .body{padding:0 18px 18px;margin-top:-46px}
.prow{display:flex;gap:16px;align-items:flex-end;flex-wrap:wrap}
.pid{min-width:0;flex:1 1 220px;padding-bottom:4px}
.badge.gold{border-color:#8a7442;color:var(--goldw);background:rgba(230,193,105,.08)}
.tile{border:1px solid var(--line);border-radius:15px;background:linear-gradient(180deg,#1a1408,#131316); padding:11px;cursor:pointer;text-align:left;color:var(--txt);display:flex;flex-direction:column; gap:9px;transition:transform .12s ease,border-color .12s ease;font:inherit}
.tile:hover{transform:translateY(-2px);border-color:var(--gold3)}
.tile:active{transform:translateY(0)}
.tile .frame{position:relative;width:100%;aspect-ratio:1/1;border-radius:11px; background:radial-gradient(circle at 50% 40%,#1c2331,#131316);border:1px solid var(--line); display:flex;align-items:center;justify-content:center;overflow:hidden}
.tile .frame img{width:100%;height:100%;object-fit:contain;display:block; opacity:0;transition:opacity .35s ease}
.tile .frame img.on{opacity:1}
.tile .frame .noimg{color:var(--dim2);font-size:10.5px;text-align:center;padding:8px;line-height:1.35}
.tile .tname{font-size:13px;font-weight:700;line-height:1.3;margin:0; display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden; min-height:2.6em}
.tile .tmeta{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.tile .slot{font-size:10px;letter-spacing:.6px;text-transform:uppercase;color:var(--dim2); font-weight:700}
.r-PURPLE .frame{border-color:#9b8ce0}
.r-BLUE .frame{border-color:#7aa9e8}
.r-GREEN .frame{border-color:var(--gold2)}
.r-GOLD .frame{border-color:var(--goldw)}
.r-RED .frame{border-color:#e07a8b}
.r-ORANGE .frame{border-color:#e2a878}
.empty svg{width:52px;height:52px;opacity:.5;margin-bottom:12px}
.modal .big{width:100%;aspect-ratio:1/1;border-radius:15px;background:#131316; border:1px solid var(--line);display:flex;align-items:center;justify-content:center; overflow:hidden;margin-bottom:14px}
.modal .big img{width:100%;height:100%;object-fit:contain}
.modal h3{margin:0 0 4px;font-size:18px}
.top{position:sticky;top:0;z-index:20;backdrop-filter:blur(10px); background:rgba(14,17,22,.82);border-bottom:1px solid var(--line)}
.notice{max-width:820px;margin:20px auto 0;padding:14px 16px;border-radius:14px; border:1px solid var(--line2);background:linear-gradient(180deg,rgba(224,181,103,.07), rgba(224,181,103,.02));display:flex;gap:10px;align-items:flex-start;text-align:left}
.notice .ic{color:var(--warn);flex:none;margin-top:2px}
.notice strong{color:var(--warn)}
.card.rec{border-color:var(--gold);box-shadow:var(--sh)}
.card h2{margin:4px 0 2px;font-family:var(--fcond);font-size:22px;font-weight:800;
 letter-spacing:.4px}
.price{display:flex;align-items:baseline;gap:6px;margin:8px 0 2px}
.price b{font-family:var(--fcond);font-size:44px;letter-spacing:-.5px;
 color:var(--gold2);font-weight:800;line-height:1}
.price span{color:var(--dim);font-size:13.5px}
ul.feat{list-style:none;padding:0;margin:12px 0 16px;display:grid;gap:7px}
ul.feat li{display:flex;gap:9px;align-items:flex-start;font-size:13.5px;color:var(--txt);
 line-height:1.35}
ul.feat li .k{display:block;color:var(--dim2);font-size:11.5px;margin-top:2px}
ul.feat li .tick{color:var(--ok);flex:none;margin-top:2px}
.btn.off{border:1px dashed var(--line2);background:rgba(255,255,255,.02); color:var(--dim);cursor:not-allowed}
.btn.off:hover{filter:none}
.btnnote{font-size:11.5px;color:var(--dim2);text-align:center;margin-top:9px}
td.n{color:var(--gold2);font-weight:700}
.faq{display:grid;gap:10px}
.faq details{border:1px solid var(--line);border-radius:12px;padding:12px 14px; background:rgba(255,255,255,.015)}
.faq summary{cursor:pointer;font-weight:600;color:var(--txt)}
.faq p{color:var(--dim);margin:10px 0 0;font-size:13.5px}
/* M85 — tarjetas de herramientas propias. Mismo contrato que las de /planes:
   una tarjeta sin binario publicado no ofrece descarga, solo su estado. */
.card.tool{display:flex;flex-direction:column;gap:2px}
.card.tool .thead{display:flex;align-items:center;gap:9px}
.card.tool .tlic{color:var(--gold2);flex:none}
.card.tool h2{margin:0;font-size:18px}
.card.tool .tmeta{margin:10px 0 14px}
.card.tool .btn,.card.tool .btn.off{margin-top:auto;width:100%}
ul.chan{list-style:none;padding:0;margin:12px 0 0;display:grid;gap:8px}
ul.chan li{font-size:13.5px;color:var(--dim)}
ul.chan li a{color:var(--gold2)}
/* M85 — bloques de ejemplo copiables del panel de vendedores. */
pre.code{margin:6px 0 14px;padding:13px 14px;border-radius:12px;overflow-x:auto;
 border:1px solid var(--line);background:rgba(6,8,14,.72);
 font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12.5px;line-height:1.55;
 color:var(--txt)}
pre.code code{white-space:pre}
.panel code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12.5px;
 color:var(--gold2);background:rgba(230,193,105,.08);padding:1px 5px;border-radius:5px}


/* --- M86: moneda de creditos, pestañas de codigo y temporizador ---------- */
.coin{display:inline-flex;align-items:center;gap:7px;background:rgba(230,193,105,.10);
 border:1px solid var(--gold3);border-radius:999px;padding:5px 12px;font-weight:800;
 font-size:12.5px;color:var(--gold2);transition:box-shadow .18s ease,border-color .18s ease}
.coin:hover{box-shadow:var(--gold-glow);border-color:var(--gold2)}
.coin .cicon{font-size:14px;line-height:1}
.coin .cnum{font-variant-numeric:tabular-nums}

/* Brillo dorado suave al pasar el cursor. Deliberadamente contenido: es un
   realce, no un neón que compita con el texto. */
:root{--gold-glow:0 0 0 1px rgba(230,193,105,.35),0 6px 22px rgba(230,193,105,.22)}
.btn:hover{box-shadow:var(--gold-glow)}
.card:hover,.apicard:hover{border-color:var(--gold3);box-shadow:var(--gold-glow)}

/* Tarjeta destacada del laboratorio de APKs (/herramientas). El brillo es un
   realce suave, no un neón: se nota al pasar el cursor y no compite con el texto. */
.lab{position:relative;overflow:hidden;margin:16px 0;padding:22px 20px;
 border:1px solid var(--gold3);border-radius:18px;
 background:linear-gradient(145deg,rgba(230,193,105,.10) 0%,rgba(10,11,14,.9) 55%,
 rgba(230,193,105,.05) 100%);transition:box-shadow .22s ease,border-color .22s ease}
.lab:hover{border-color:var(--gold2);box-shadow:var(--gold-glow)}
.labglow{position:absolute;inset:-40% -10% auto auto;width:220px;height:220px;
 border-radius:50%;background:radial-gradient(circle,rgba(230,193,105,.30),transparent 70%);
 pointer-events:none}
.labhead{position:relative;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.labhead h2{margin:0;font-size:19px;font-weight:800;letter-spacing:.2px;color:var(--gold2)}
.labic{display:inline-flex;align-items:center;justify-content:center;color:var(--gold2)}
.labtxt{position:relative;margin:12px 0 0;color:var(--dim);font-size:13.5px;line-height:1.6}
.labcta{position:relative;margin:12px 0 0;font-size:13.5px;font-weight:700;color:var(--gold2)}

/* Modal (overlay). Comparte forma con el de la consola, pero vive aqui para
   que las paginas que usan PREMIUM_STYLE no dependan del tema de la consola. */
.ov{position:fixed;inset:0;z-index:100;display:none;place-items:center;padding:16px;
 background:rgba(4,6,9,.72);backdrop-filter:blur(2px)}
.ov.on{display:grid}
.ov .card{width:100%;max-width:430px;background:linear-gradient(180deg,#171A1D,#090D10);
 border:1px solid var(--line2);border-radius:16px;padding:18px}

/* Pestañas de codigo (cURL / Python / Node) */
.codetabs{display:flex;gap:6px;margin:12px 0 0;flex-wrap:wrap;align-items:center}
.codetabs button{background:transparent;border:1px solid var(--line);color:var(--dim);
 border-radius:999px;padding:5px 13px;font-size:12px;font-weight:700;cursor:pointer}
.codetabs button[aria-selected="true"]{color:var(--gold2);border-color:var(--gold3);
 background:rgba(230,193,105,.10)}
.codetabs .copy{margin-left:auto;border-color:var(--gold3);color:var(--gold2)}
.codepanes pre{display:none}
.codepanes pre.on{display:block}

/* Temporizador del cooldown, con barra de progreso dorada */
.timer{margin-top:12px}
.timer .trow{display:flex;justify-content:space-between;font-size:12px;color:var(--dim);
 margin-bottom:6px}
.timer .tval{color:var(--gold2);font-weight:800;font-variant-numeric:tabular-nums}
.bar{height:8px;border-radius:999px;background:rgba(255,255,255,.07);overflow:hidden;
 border:1px solid var(--line)}
.bar i{display:block;height:100%;border-radius:999px;
 background:linear-gradient(92deg,var(--gold2),var(--gold));transition:width .9s linear}

/* Reproductor de anuncio recompensado (/cuenta). Es un marco simulado: la
   "escena" es un placeholder honesto, no un video real, y la barra usa el
   mismo dorado que el temporizador de cooldown. */
.adplay{margin-top:14px}
.adframe{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;
 height:120px;border-radius:14px;border:1px solid var(--gold3);
 background:radial-gradient(circle at 50% 40%,rgba(230,193,105,.16),rgba(10,11,14,.9) 70%);
 color:var(--gold2);font-weight:700}
.adplay.done .adframe{border-color:var(--gold2);color:var(--gold2)}
.adframe svg{width:34px;height:34px}
.adlabel{font-size:12.5px;letter-spacing:.4px;text-transform:uppercase;color:var(--dim)}
.adrow{display:flex;justify-content:space-between;font-size:12px;color:var(--dim);
 margin:10px 0 6px}
.adrow .tval{color:var(--gold2);font-weight:800;font-variant-numeric:tabular-nums}

"""

SHELL_CSS = r"""
/* ---- Armazon unico de la aplicacion -------------------------------------
   Una sola barra superior para TODAS las superficies: marca, navegacion
   primaria, saldo y un menu desplegable con los accesos secundarios. La
   navegacion primaria va en linea; el desplegable (un <details>, sin JS) solo
   lleva destinos que no estan en la barra, para no duplicar. Al ser HTML+CSS
   puro funciona bajo la CSP deny-by-default de cualquier pagina. */
.appbar{position:sticky;top:0;z-index:60;background:rgba(8,10,12,.94);
 -webkit-backdrop-filter:blur(14px) saturate(140%);
 backdrop-filter:blur(14px) saturate(140%);border-bottom:1px solid var(--line);
 box-shadow:0 1px 0 rgba(255,255,255,.05),0 14px 34px -26px rgba(0,0,0,.85)}
.appbar .inner{position:relative;max-width:1160px;margin:0 auto;display:flex;
 align-items:center;gap:12px;padding:9px 16px;flex-wrap:wrap}
/* Mantener pulsada la marca no debe seleccionar texto ni abrir el menu del
   sistema (callout): la barra es un armazon, no contenido que se copie. */
.appbar,.appbar a,.appbar button{-webkit-user-select:none;user-select:none;
 -webkit-touch-callout:none;-webkit-user-drag:none}
.bmark{display:flex;align-items:center;gap:10px;min-width:0;flex:1 1 auto;
 text-decoration:none;overflow:hidden}
.bmark img{pointer-events:none}
.bmark:hover{text-decoration:none}
.bmark img{width:36px;height:36px;object-fit:contain;flex:0 0 auto}
.bmark .bt{display:flex;flex-direction:column;line-height:1;min-width:0;
 overflow:hidden}
.bname{font-weight:800;letter-spacing:.5px;font-size:16px;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis;max-width:100%;
 background:linear-gradient(92deg,var(--gold2),var(--gold) 45%,var(--vio2));
 -webkit-background-clip:text;background-clip:text;color:transparent}
.bname i{font-style:normal;-webkit-text-fill-color:var(--gold2);color:var(--gold2)}
.bsub{font-size:9.5px;letter-spacing:.3em;text-transform:uppercase;
 color:var(--dim2);margin-top:3px}
.appbar nav.menu{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}
.appbar nav.menu a{padding:8px 13px;border-radius:11px;border:1px solid transparent;
 color:var(--dim);font-size:13px;font-weight:600;white-space:nowrap;
 text-decoration:none;transition:color .15s,background .15s,border-color .15s}
.appbar nav.menu a:hover{color:var(--txt);background:rgba(255,255,255,.04);
 text-decoration:none}
.appbar nav.menu a.on{color:var(--gold2);border-color:rgba(230,193,105,.45);
 background:linear-gradient(180deg,rgba(230,193,105,.10),rgba(230,193,105,.06))}
/* CTA de acceso/registro en la barra. Solo se pinta sin sesion, para que la
   entrada al alta sea visible y no viva unicamente en el desplegable. */
.appbar .cta{display:inline-flex;align-items:center;gap:6px;flex:0 0 auto;
 padding:7px 12px;border-radius:10px;font-size:12px;font-weight:700;
 color:#231703;background:var(--grad-button);white-space:nowrap;text-decoration:none;
 border:1px solid rgba(255,241,177,.5);box-shadow:0 0 10px rgba(230,193,105,.22)}
.appbar .cta:hover{filter:brightness(1.07);text-decoration:none}
/* Accesos de las paginas secundarias (portal, privacidad, planes, cuenta).
   Antes eran <a> sin estilo dentro de la barra: heredaban el azul y el
   subrayado del navegador y se veian como de otra web. */
.appbar .hback{display:inline-flex;align-items:center;gap:5px;flex:0 0 auto;
 padding:7px 11px;border-radius:10px;border:1px solid var(--line);
 background:var(--nav-item);color:var(--txt);font-size:12px;font-weight:700;
 white-space:nowrap;text-decoration:none;transition:border-color .15s,color .15s}
.appbar .hback:hover{border-color:var(--gold2);color:var(--gold2);text-decoration:none}
.appbar .hback svg{width:15px;height:15px}
.appbar .hsub{color:var(--dim);font-size:12px;white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis;max-width:22ch}
.appbar .hlinks{display:inline-flex;gap:14px;flex:0 0 auto}
.appbar .hlinks a{color:var(--dim);font-size:12px;font-weight:600;
 text-decoration:none;white-space:nowrap}
.appbar .hlinks a:hover{color:var(--gold2);text-decoration:none}
@media(max-width:860px){.appbar .hsub{display:none}}
@media(max-width:640px){.appbar .hlinks{display:none}}
/* Desplegable de accesos secundarios. Panel estatico: al abrirse ocupa su
   propia fila a todo lo ancho y empuja el contenido hacia abajo, en lugar de
   flotar sobre la pagina. */
.mnav{position:relative;flex:0 0 auto;order:-1}
.mnav>summary{list-style:none;width:40px;height:40px;display:grid;place-items:center;
 border:1px solid var(--line);border-radius:12px;background:var(--nav-item);
 color:var(--txt);cursor:pointer;transition:border-color .15s,color .15s}
.mnav>summary::-webkit-details-marker{display:none}
.mnav>summary:hover{border-color:var(--gold2)}
.mnav>summary svg{width:20px;height:20px;transition:transform .25s ease}
.mnav[open]>summary{border-color:var(--gold2);color:var(--gold2)}
.mnav[open]>summary svg{transform:rotate(90deg)}
.mnav .drawer{flex:1 0 100%;width:100%;box-sizing:border-box;
 display:grid;grid-template-columns:repeat(4,1fr);gap:8px;
 margin:10px 0 2px;padding:14px;background:var(--card2);
 border:1px solid var(--line);border-radius:18px;
 box-shadow:0 20px 44px -30px #000;
 animation:draweropen .28s ease both}
@keyframes draweropen{from{opacity:0;transform:translateY(-8px)}
 to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.mnav .drawer{animation:none}}
.mnav .drawer .dh{grid-column:1/-1;padding:0 4px 6px;font-size:10.5px;
 letter-spacing:.14em;text-transform:uppercase;color:var(--dim2);font-weight:800}
.mnav .drawer a{display:flex;align-items:center;gap:9px;padding:11px 13px;
 border-radius:13px;color:var(--txt);font-size:12.5px;font-weight:600;line-height:1.25;
 text-decoration:none;background:var(--nav-item);
 border:1px solid var(--line);transition:background .15s,border-color .15s,color .15s}
.mnav .drawer a:hover{background:rgba(230,193,105,.10);border-color:var(--gold2);
 color:var(--txt);text-decoration:none}
.mnav .drawer a svg{width:17px;height:17px;color:var(--gold2);flex:0 0 auto}
.mnav .drawer a span{min-width:0}
.mnav .drawer .dsep{display:none}
@media(max-width:640px){
 .mnav .drawer{grid-template-columns:1fr 1fr;padding:12px}
}
@media(max-width:400px){
 .mnav .drawer{grid-template-columns:1fr;padding:10px}
}
.appbar .live{display:inline-flex;align-items:center;gap:6px;font-size:10px;
 font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--dim);
 border:1px solid var(--line);background:var(--nav-item);padding:6px 10px;
 border-radius:999px;white-space:nowrap;flex:0 0 auto}
.appbar .live .dot{width:6px;height:6px;border-radius:50%;background:var(--dim2)}
.appbar .live.on{color:var(--gold2);border-color:rgba(230,193,105,.45)}
.appbar .live.on .dot{background:var(--gold2);box-shadow:0 0 8px var(--gold2);
 animation:pulse 1.8s ease-in-out infinite}
.appbar .live.warn{color:#ffd166;border-color:rgba(255,209,102,.4)}
.appbar .live.warn .dot{background:#ffd166}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
@media (prefers-reduced-motion:reduce){.appbar .live.on .dot{animation:none}}
@media(max-width:640px){
 .appbar nav.menu{display:none}
 .appbar .inner{gap:8px;padding:8px 12px}
 .bname{font-size:15px}
 .bsub{letter-spacing:.22em}
 .appbar .live{font-size:9.5px;padding:5px 8px}
 .appbar .cta{padding:6px 9px;font-size:11px}
 .bmark{gap:8px}
 .bmark img{width:32px;height:32px}
}
@media(max-width:400px){
 /* Un solo renglon incluso en movil: el boton de acceso se acorta y la
    insignia de estado se reduce, pero nada baja a una segunda fila. */
 .appbar .live{padding:4px 7px;font-size:9px}
 .appbar .live .dot{width:5px;height:5px}
 .appbar .cta{padding:6px 8px;font-size:10.5px}
 .bname{font-size:14px}
 .bmark img{width:30px;height:30px}
 .mnav>summary{width:36px;height:36px}
}
@media(max-width:340px){
 /* Ultimo recurso: se oculta el texto del CTA dejando solo el icono de acceso
    implicito, para conservar el renglon unico. */
 .appbar .live{display:none}
}
"""

#: La hoja unica del sitio: el estilo premium mas el armazon compartido.
PREMIUM_STYLE = PREMIUM_STYLE + SHELL_CSS


EMBLEM = (
    '<svg class="emblem" viewBox="0 0 64 64" role="img" aria-label="LIKES999 GALAXY">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#f0d79b"/><stop offset=".55" stop-color="#e6c169"/>'
    '<stop offset="1" stop-color="#b08a3c"/></linearGradient></defs>'
    '<path d="M32 3l25 14.5v29L32 61 7 46.5v-29z" fill="none" stroke="url(#g)" '
    'stroke-width="2.5"/>'
    '<path d="M32 14l4.6 10.4L47 26l-7.6 7.3 1.8 10.7L32 39.4 22.8 44l1.8-10.7L17 26l10.4-1.6z" '
    'fill="url(#g)"/>'
    '<circle cx="32" cy="32" r="2.6" fill="#131316"/></svg>'
)

#: Self-contained favicon: a gold shield on the dark theme, as an SVG data URI.
#: Inline so the page makes no request for it and nothing extra needs deploying.
FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Crect width='64' height='64' rx='14' fill='%230a0b0e'/%3E"
    "%3Cpath d='M32 8l19 11v22L32 56 13 41V19z' fill='none' stroke='%23e6c169' "
    "stroke-width='3'/%3E%3Cpath d='M32 20l3.4 7.6L43 29l-5.6 5.4 1.3 7.9L32 38.6l-6.7 3.7 "
    "1.3-7.9L21 29l7.6-1.4z' fill='%23e6c169'/%3E%3C/svg%3E"
)


#: Renders locales del tema. Se sirven desde el propio despliegue (montado en
#: ``/static/design``), asi que ninguna pagina necesita un host externo y la CSP
#: sigue cerrada. El nombre es el del archivo sin extension.
DESIGN_ASSETS = "/static/design"

#: Trazos de los iconos del armazon compartido, en el mismo 24x24 sin relleno.
_ICONS: dict[str, str] = {
    "bolt": "M13 2 4 14h6l-1 8 9-12h-6l1-8Z",
    "crown": "M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8Z",
    "chart": "M4 20V9m5 11V4m5 16v-7m5 7V7",
    "heart": "M12 20s-7.5-4.6-7.5-9.4A4.1 4.1 0 0 1 12 8a4.1 4.1 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20Z",
    "shield": "M12 3l7.5 3v5.5c0 4.3-3 8.2-7.5 9.5-4.5-1.3-7.5-5.2-7.5-9.5V6L12 3Z",
    "clock": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7.5V12l3 2",
    "user": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0",
    "search": "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm6.5-1.5L22 22",
    "gift": "M4 11h16v10H4V11Zm0-4h16v4H4V7Zm8 0v14M8 7a2.5 2.5 0 1 1 4-2c1.5-1.5 4-1 4 .8 0 1.4-1.6 1.2-4 1.2",
    "check": "M4 12.5l5 5L20 6.5",
    "shieldstar": "M12 3l7.5 3v5.5c0 4.3-3 8.2-7.5 9.5-4.5-1.3-7.5-5.2-7.5-9.5V6L12 3Zm0 5l1.4 2.8 3.1.4-2.2 2.2.5 3.1-2.8-1.5-2.8 1.5.5-3.1-2.2-2.2 3.1-.4L12 8Z",
    "back": "M15 6l-6 6 6 6",
    "cart": "M4 5h2l2.2 10.5h9.6L20 8H7M9.5 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2Zm8 0a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z",
    "logout": "M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h9",
    "spark": "M12 3v4m0 10v4M3 12h4m10 0h4M6.3 6.3l2.8 2.8m5.8 5.8l2.8 2.8m0-11.4l-2.8 2.8m-5.8 5.8l-2.8 2.8",
    "eye": "M12 5.5c5 0 8.7 4.3 9.8 6.5-1.1 2.2-4.8 6.5-9.8 6.5S3.3 14.2 2.2 12C3.3 9.8 7 5.5 12 5.5Zm0 2a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9Z",
    "lock": "M6 10V8a6 6 0 0 1 12 0v2M5 10h14v10H5V10Zm7 4v3",
    "mail": "M3 6h18v12H3V6Zm0 0l9 7 9-7",
    "eyeoff": "M4 4l16 16M10.6 6.1A8.8 8.8 0 0 1 12 6c5 0 8.7 4 9.8 6a13 13 0 0 1-3.4 4.1M6.6 7.9A13.4 13.4 0 0 0 2.2 12C3.3 14 7 18 12 18c1.3 0 2.5-.2 3.6-.6M9.9 9.9a3 3 0 0 0 4.2 4.2",
}


def icon(name: str, *, cls: str = "") -> str:
    """Un icono inline del armazon, sin relleno: hereda el color del contenedor.

    Devuelve cadena vacia si el nombre no existe, para no dibujar una caja
    rota donde falte el trazo.
    """
    d = _ICONS.get(name, "")
    if not d:
        return ""
    c = f' class="{cls}"' if cls else ""
    return (
        f'<svg{c} viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true"><path d="{d}"/></svg>'
    )


#: Composiciones de la banda grafica que abre cada pagina del menu. Cada una es
#: un motivo abstracto (rejilla, radar, escudo) dibujado en SVG: la CSP es
#: ``default-src 'none'``, asi que una imagen de fichero externa no cargaria, y
#: un SVG en linea escala sin deformarse en cualquier ancho de tarjeta.
_BANNER_ART: dict[str, str] = {
    "consulta": (
        '<circle cx="118" cy="62" r="34" fill="none" stroke="#E6C169" stroke-opacity=".55" stroke-width="1.6"/>'
        '<circle cx="118" cy="62" r="22" fill="none" stroke="#E6C169" stroke-opacity=".35" stroke-width="1.4"/>'
        '<path d="M118 24v12M118 88v12M80 62h12M144 62h12" stroke="#E6C169" stroke-width="1.6" stroke-linecap="round" stroke-opacity=".7"/>'
        '<circle cx="118" cy="62" r="5" fill="#FFC94D"/>'
        '<path d="M18 20h56M18 32h38M18 104h48M18 92h30" stroke="#5FB0FF" stroke-width="2.4" stroke-linecap="round" stroke-opacity=".5"/>'
        '<rect x="168" y="26" width="96" height="72" rx="12" fill="none" stroke="#4FD1A5" stroke-opacity=".45" stroke-width="1.6"/>'
        '<path d="M180 78l16-18 12 12 14-20 16 26" fill="none" stroke="#4FD1A5" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "portal": (
        '<path d="M14 96c26-40 52-40 78 0s52 40 78 0" fill="none" stroke="#E6C169" stroke-width="2" stroke-opacity=".5"/>'
        '<circle cx="92" cy="44" r="20" fill="none" stroke="#5FB0FF" stroke-opacity=".6" stroke-width="1.8"/>'
        '<circle cx="152" cy="44" r="20" fill="none" stroke="#FF6B8A" stroke-opacity=".6" stroke-width="1.8"/>'
        '<circle cx="122" cy="86" r="20" fill="none" stroke="#4FD1A5" stroke-opacity=".6" stroke-width="1.8"/>'
        '<path d="M104 56l12 20M140 56l-12 20M92 64v6M152 64v6" stroke="#E6C169" stroke-width="1.6" stroke-opacity=".7"/>'
        '<circle cx="92" cy="44" r="6" fill="#5FB0FF"/><circle cx="152" cy="44" r="6" fill="#FF6B8A"/>'
        '<circle cx="122" cy="86" r="6" fill="#4FD1A5"/>'
    ),
    "cuenta": (
        '<rect x="34" y="30" width="176" height="68" rx="14" fill="none" stroke="#E6C169" stroke-opacity=".55" stroke-width="1.8"/>'
        '<rect x="34" y="30" width="176" height="22" rx="11" fill="#E6C169" fill-opacity=".18"/>'
        '<circle cx="52" cy="41" r="3.4" fill="#FF6B8A"/><circle cx="64" cy="41" r="3.4" fill="#FFC94D"/>'
        '<circle cx="76" cy="41" r="3.4" fill="#4FD1A5"/>'
        '<path d="M52 74h44M52 84h26" stroke="#5FB0FF" stroke-width="2.4" stroke-linecap="round" stroke-opacity=".6"/>'
        '<circle cx="182" cy="76" r="18" fill="#FFC94D" fill-opacity=".16" stroke="#FFC94D" stroke-opacity=".7" stroke-width="1.8"/>'
        '<path d="M182 66v20M172 76h20" stroke="#FFC94D" stroke-width="2" stroke-linecap="round"/>'
    ),
    "tienda": (
        '<path d="M40 52h160l-14 54H54L40 52Z" fill="none" stroke="#4FD1A5" stroke-opacity=".6" stroke-width="1.8"/>'
        '<path d="M40 52c0-14 12-22 24-22s24 8 24 22M152 52c0-14 12-22 24-22s24 8 24 22" fill="none" stroke="#E6C169" stroke-width="1.8" stroke-opacity=".7"/>'
        '<path d="M96 78h48M104 92h32" stroke="#5FB0FF" stroke-width="2.4" stroke-linecap="round" stroke-opacity=".6"/>'
        '<circle cx="72" cy="70" r="4" fill="#FF6B8A"/><circle cx="168" cy="70" r="4" fill="#FFC94D"/>'
    ),
    "privacidad": (
        '<path d="M120 18l46 18v34c0 28-20 52-46 60-26-8-46-32-46-60V36l46-18Z" fill="#E6C169" fill-opacity=".12" stroke="#E6C169" stroke-opacity=".7" stroke-width="2"/>'
        '<path d="M120 44v30M120 92h.01" stroke="#FFC94D" stroke-width="3.4" stroke-linecap="round"/>'
        '<path d="M30 34h34M30 48h22M176 96h34M188 110h22" stroke="#5FB0FF" stroke-width="2.2" stroke-linecap="round" stroke-opacity=".5"/>'
        '<circle cx="62" cy="96" r="14" fill="none" stroke="#4FD1A5" stroke-opacity=".5" stroke-width="1.6"/>'
        '<circle cx="180" cy="34" r="14" fill="none" stroke="#FF6B8A" stroke-opacity=".5" stroke-width="1.6"/>'
    ),
    "herramientas": (
        '<rect x="34" y="36" width="172" height="60" rx="12" fill="none" stroke="#5FB0FF" stroke-opacity=".55" stroke-width="1.8"/>'
        '<path d="M34 56h172" stroke="#5FB0FF" stroke-opacity=".4" stroke-width="1.6"/>'
        '<path d="M62 74l14-14 12 12 18-22 14 18 16-12" fill="none" stroke="#4FD1A5" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="52" cy="46" r="3.4" fill="#FF6B8A"/><circle cx="64" cy="46" r="3.4" fill="#FFC94D"/>'
        '<path d="M120 108v14M92 122h56" stroke="#E6C169" stroke-width="2.4" stroke-linecap="round" stroke-opacity=".7"/>'
    ),
    "planes": (
        '<path d="M62 84l26 18 32-46 32 46 26-18-14 34H76L62 84Z" fill="#E6C169" fill-opacity=".16" stroke="#E6C169" stroke-opacity=".7" stroke-width="2"/>'
        '<circle cx="88" cy="102" r="4" fill="#FFC94D"/><circle cx="120" cy="102" r="4" fill="#FFC94D"/>'
        '<circle cx="152" cy="102" r="4" fill="#FFC94D"/>'
        '<path d="M120 30l6 12 13 2-9.5 9 2.3 13-11.8-6.2L108.2 66l2.3-13-9.5-9 13-2 6-12Z" fill="#FFC94D" fill-opacity=".85"/>'
        '<path d="M22 40h34M22 54h20M186 96h32M196 110h22" stroke="#5FB0FF" stroke-width="2.2" stroke-linecap="round" stroke-opacity=".45"/>'
    ),
    "inicio": (
        '<circle cx="120" cy="70" r="40" fill="none" stroke="#E6C169" stroke-opacity=".5" stroke-width="1.8"/>'
        '<ellipse cx="120" cy="70" rx="40" ry="16" fill="none" stroke="#E6C169" stroke-opacity=".35" stroke-width="1.4"/>'
        '<path d="M120 30v80" stroke="#E6C169" stroke-opacity=".35" stroke-width="1.4"/>'
        '<path d="M120 52l9 8 13 2-9.5 9 2.3 13L120 96l-14.8-7.8L107.5 71 98 62l13-2 9-8Z" fill="#FFC94D"/>'
        '<circle cx="44" cy="40" r="10" fill="none" stroke="#5FB0FF" stroke-opacity=".55" stroke-width="1.8"/>'
        '<circle cx="196" cy="100" r="10" fill="none" stroke="#4FD1A5" stroke-opacity=".55" stroke-width="1.8"/>'
        '<circle cx="196" cy="40" r="6" fill="#FF6B8A" fill-opacity=".75"/>'
        '<circle cx="44" cy="102" r="6" fill="#FFC94D" fill-opacity=".75"/>'
    ),
}


def banner_art(kind: str, *, label: str = "") -> str:
    """Banda grafica premium que abre la primera caja de una pagina del menu.

    Es decorativa: ``aria-hidden`` por defecto para no anunciar un dibujo sin
    texto, y se omite del todo si ``kind`` no tiene composicion, en lugar de
    pintar un hueco vacio.
    """
    art = _BANNER_ART.get(kind, "")
    if not art:
        return ""
    aria = f' role="img" aria-label="{esc(label)}"' if label else ' aria-hidden="true"'
    return (
        f'<div class="banner"{aria}>'
        '<svg viewBox="0 0 240 140" preserveAspectRatio="xMidYMid slice">'
        f"{art}</svg></div>"
    )


def badge(name: str) -> str:
    """Insignia cuadrada dorada con el icono dentro (tarjetas de beneficios)."""
    return f'<span class="icbadge" aria-hidden="true">{icon(name)}</span>'


def asset(name: str) -> str:
    """Ruta de un render local del tema, sin host externo ni extension."""
    return f"{DESIGN_ASSETS}/{name}.webp"


def render(name: str, *, alt: str, cls: str = "rframe", tag: str = "") -> str:
    """Render en un marco que lo recorta sin deformarlo.

    ``object-fit:cover`` sobre un ``aspect-ratio`` fijo: la imagen llena la caja
    centrada, sin estirarse, y la rejilla no salta al cargar. El ``alt`` es
    obligatorio porque estas imagenes transmiten informacion, no son adorno.
    """
    label = f'<span class="tag rtag">{esc(tag)}</span>' if tag else ""
    return (
        f'<div class="{cls}"><img src="{asset(name)}" alt="{esc(alt)}" '
        f'loading="lazy" decoding="async"><span class="rveil"></span>{label}</div>'
    )


def head(title: str, *, body_attrs: str = "", description: str = "") -> str:
    # Sharing metadata without an absolute URL: og:url/og:image would need a
    # public base URL the deployment has not declared, so only the URL-free tags
    # are emitted. A relative or guessed host in a preview card would be a lie.
    desc = (
        f'<meta name="description" content="{esc(description)}">'
        f'<meta property="og:title" content="{esc(title)}">'
        f'<meta property="og:description" content="{esc(description)}">'
        '<meta property="og:type" content="website">'
        if description
        else ""
    )
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,minimum-scale=1,user-scalable=no,viewport-fit=cover">'
        '<meta name="color-scheme" content="dark">'
        '<meta name="theme-color" content="#0a0b0e">'
        # Self-contained favicon: an inline SVG data URI. No request, no file to
        # deploy, and it removes the "/favicon.ico 404" noise on every page load.
        f'<link rel="icon" href="{FAVICON}">'
        f"{desc}"
        # Build marker, shared with every other page so "is this deploy current?"
        # is one grep away and cannot drift between surfaces.
        + build_meta()
        + f"<title>{esc(title)}</title><style>{PREMIUM_STYLE}</style></head>"
        f"<body{body_attrs}>"
    )


#: Accesos secundarios del desplegable. Deliberadamente NO incluye ningun
#: destino que ya este en la barra superior (Inicio, Perfiles, Planes,
#: Herramientas): el menu no repite la navegacion, la amplia.
_MENU_SECONDARY: tuple[tuple[str, str, str], ...] = (
    ("user", "Mi perfil", "/cuenta/perfil"),
    ("crown", "Mi cuenta y creditos", "/cuenta"),
    ("cart", "Tienda / API Keys", "/vendedores"),
    ("chart", "Consulta publica de UID", "/consulta"),
    ("help", "Como funciona", "/portal"),
    ("shield", "Privacidad y terminos", "/privacidad"),
)

#: Iconos del desplegable, en el mismo trazo de 24x24 que el resto del tema.
_MNAV_ICONS: dict[str, str] = {
    "user": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0",
    "crown": "M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8Z",
    "cart": "M4 5h2l2.2 10.5h9.6L20 8H7M9.5 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2Zm8 0a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z",
    "chart": "M4 20V9m5 11V4m5 16v-7m5 7V7",
    "help": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.6 9.2a2.5 2.5 0 1 1 3.6 2.2c-.8.5-1.2 1-1.2 1.9M12 17h.01",
    "shield": "M12 3l7 3v5.5c0 4.3-3 8-7 9.5-4-1.5-7-5.2-7-9.5V6l7-3Z",
}


def _mnav_icon(name: str) -> str:
    d = _MNAV_ICONS.get(name, "")
    if not d:
        return ""
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f'<path d="{d}"/></svg>'
    )


def drawer(*, active: str = "") -> str:
    """Desplegable de accesos secundarios, sin JS (un ``<details>``).

    Solo contiene lo que no esta en la barra superior. Al ser HTML+CSS puro
    funciona bajo la CSP deny-by-default de cualquier pagina, incluida la
    consola, que antes necesitaba su propio script para el menu lateral.
    """
    items = "".join(
        f'<a href="{esc(href)}">{_mnav_icon(icon)}<span>{esc(label)}</span></a>'
        for icon, label, href in _MENU_SECONDARY
    )
    return (
        '<details class="mnav" id="mnav">'
        '<summary aria-label="Mas opciones" title="Mas opciones">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        'stroke-linecap="round" aria-hidden="true">'
        '<path d="M3.5 6.5h17M3.5 12h17M3.5 17.5h17"/></svg></summary>'
        '<div class="drawer" role="menu">'
        '<p class="dh">Mas opciones</p>'
        + items
        + "</div></details>"
    )


def header(
    *,
    active: str,
    right: str = "",
    credits: int | None = None,
    live: str = "",
    menu: bool = True,
) -> str:
    """La barra superior unica de toda la plataforma.

    Una sola pieza para todas las superficies: marca, navegacion primaria,
    indicador de estado (``live``), saldo dorado (``credits``) y el desplegable
    de accesos secundarios. ``credits=None`` no pinta saldo: mostrar "0" a
    quien no ha entrado seria inventar un importe.

    ``menu=False`` omite los enlaces primarios. Lo usa la consola: alli la
    navegacion es su barra inferior, y repetir los mismos destinos arriba
    dejaria dos barras de navegacion diciendo lo mismo.
    """
    def nav(href: str, label: str, key: str) -> str:
        cls = "on" if key == active else ""
        return f'<a class="{cls}" href="{href}">{esc(label)}</a>'

    links = (
        nav("/galaxy", "Inicio", "inicio")
        + nav("/galaxy#perfiles", "Perfiles", "perfiles")
        + nav("/planes", "Planes", "planes")
        + nav("/herramientas", "Herramientas", "herramientas")
    )

    nav_html = (
        '<nav class="menu" aria-label="Navegacion principal">' + links + "</nav>"
        if menu
        else ""
    )
    return (
        '<header class="appbar"><div class="inner">'
        + drawer(active=active)
        + '<a class="bmark" href="/galaxy">' + EMBLEM
        + '<span class="bt"><span class="bname">LIKES <i>999</i></span>'
        '<span class="bsub">GALAXY</span></span></a>'
        + nav_html
        + live
        + (coin_html(credits, href="/cuenta") if credits is not None else "")
        + right
        + "</div></header>"
    )


def coin_html(balance: int, *, href: str = "", label: str = "Creditos") -> str:
    """Moneda dorada con el saldo de creditos.

    Es un enlace cuando se pasa ``href``, para que la moneda sea la via de
    entrada al modal de creditos en lugar de un adorno inerte. El numero se
    escapa y se marca ``tabular-nums`` para que no "baile" al cambiar.
    """
    inner = (
        '<span class="cicon" aria-hidden="true">'
        '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" '
        'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
        'stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/>'
        '<path d="M12 7.5v9M14.4 9.6c-.6-.9-1.6-1.3-2.7-1.1-1.2.2-1.9 1-1.7 2'
        '.2.2 1 1 1.4 2.2 1.6 1.3.2 2.2.7 2.3 1.8.1 1.2-.7 2-2 2.2-1.2.2-2.2-.2-2.8-1.1"/>'
        "</svg></span>"
        f'<span class="cnum">{int(balance)}</span>'
        f'<span class="dim2 small">{esc(label)}</span>'
    )
    attrs = f' href="{esc(href)}"' if href else ""
    tag = "a" if href else "span"
    return f'<{tag} class="coin"{attrs}>{inner}</{tag}>'


def code_tabs(tabs: dict[str, str], *, tab_id: str = "api") -> str:
    """Pestañas de codigo con boton de copiar, sin dependencias.

    ``tabs`` mapea etiqueta -> codigo. La primera pestaña queda activa. El
    cambio de pestaña y el copiado los maneja el script que acompaña a este
    bloque (ver :func:`code_tabs_script`), autorizado por el nonce de la CSP.
    """
    if not tabs:
        return ""
    labels = list(tabs.keys())
    buttons = ""
    panes = ""
    for index, label in enumerate(labels):
        slug = f"{tab_id}-{index}"
        selected = "true" if index == 0 else "false"
        buttons += (
            f'<button type="button" role="tab" id="tab-{slug}" '
            f'aria-controls="pane-{slug}" aria-selected="{selected}">{esc(label)}</button>'
        )
        cls = "code on" if index == 0 else "code"
        panes += (
            f'<pre class="{cls}" id="pane-{slug}" role="tabpanel" '
            f'aria-labelledby="tab-{slug}"><code>{esc(tabs[label])}</code></pre>'
        )
    return (
        f'<div class="codetabs" role="tablist" data-tabs="{esc(tab_id)}">'
        + buttons
        + '<button type="button" class="copy" data-copy="'
        + esc(tab_id)
        + '">Copiar</button></div>'
        + f'<div class="codepanes">{panes}</div>'
    )


def code_tabs_script() -> str:
    """JS de las pestañas y el copiado. Se inyecta dentro de un ``<script>``.

    Sin estado en el servidor: alterna clases y usa ``navigator.clipboard`` con
    un respaldo silencioso. Si el portapapeles no esta disponible no se muestra
    un error tecnico, simplemente el texto sigue seleccionable a mano.
    """
    return (
        "(function(){"
        "document.querySelectorAll('.codetabs').forEach(function(bar){"
        "var id=bar.getAttribute('data-tabs');"
        "bar.querySelectorAll('[role=tab]').forEach(function(btn){"
        "btn.addEventListener('click',function(){"
        "bar.querySelectorAll('[role=tab]').forEach(function(b){"
        "b.setAttribute('aria-selected', b===btn ? 'true':'false');});"
        "var slug=btn.id.replace('tab-','');"
        "var panes=bar.parentNode.querySelectorAll('.codepanes pre');"
        "panes.forEach(function(p){p.classList.toggle('on', p.id==='pane-'+slug);});"
        "});});"
        "var cp=bar.querySelector('.copy');"
        "if(cp){cp.addEventListener('click',function(){"
        "var pane=bar.parentNode.querySelector('.codepanes pre.on code');"
        "if(!pane)return;"
        "var text=pane.textContent;"
        "if(navigator.clipboard&&navigator.clipboard.writeText){"
        "navigator.clipboard.writeText(text).then(function(){"
        "cp.textContent='Copiado';setTimeout(function(){cp.textContent='Copiar';},1600);"
        "},function(){});}"
        "else{try{var t=document.createElement('textarea');t.value=text;"
        "document.body.appendChild(t);t.select();document.execCommand('copy');"
        "document.body.removeChild(t);cp.textContent='Copiado';"
        "setTimeout(function(){cp.textContent='Copiar';},1600);}catch(e){}}"
        "});}"
        "});})();"
    )


def cooldown_timer(*, seconds: int, total: int, label: str = "Proximo envio") -> str:
    """Temporizador del cooldown con barra de progreso dorada.

    La barra avanza segun el tiempo restante. El texto se formatea como
    ``mm:ss`` y se actualiza en el cliente con ``data-until`` (epoch en
    segundos), de modo que un reloj desajustado del navegador no invente una
    cuenta atras: se usa el valor que calculo el servidor.
    """
    import time as _time

    remaining = max(0, int(seconds))
    total = max(1, int(total))
    pct = int(round((total - remaining) * 100 / total)) if remaining else 100
    until = int(_time.time()) + remaining
    mins, secs = divmod(remaining, 60)
    return (
        '<div class="timer" data-timer data-until="{}" data-total="{}">'.format(
            until, total
        )
        + f'<div class="trow"><span>{esc(label)}</span>'
        + f'<span class="tval" data-clock>{mins:02d}:{secs:02d}</span></div>'
        + f'<div class="bar"><i style="width:{pct}%"></i></div></div>'
    )


def cooldown_timer_script() -> str:
    """JS que anima los temporizadores de cooldown ya renderizados."""
    return (
        "(function(){"
        "var nodes=document.querySelectorAll('[data-timer]');"
        "if(!nodes.length)return;"
        "function pad(n){return (n<10?'0':'')+n;}"
        "function tick(){"
        "nodes.forEach(function(n){"
        "var until=parseInt(n.getAttribute('data-until'),10)||0;"
        "var total=parseInt(n.getAttribute('data-total'),10)||3600;"
        "var now=Math.floor(Date.now()/1000);"
        "var left=Math.max(0,until-now);"
        "var clock=n.querySelector('[data-clock]');"
        "if(clock){var m=Math.floor(left/60),s=left%60;"
        "clock.textContent=pad(m)+':'+pad(s);}"
        "var bar=n.querySelector('.bar i');"
        "if(bar){var pct=Math.round((total-left)*100/total);"
        "bar.style.width=Math.max(0,Math.min(100,pct))+'%';}"
        "});}"
        "tick();setInterval(tick,1000);})();"
    )


def developer_html() -> str:
    """Chip compacto del desarrollador para el pie.

    El unico perfil externo que el sitio enlaza es la cuenta declarada por el
    responsable del proyecto. El enlace sale con ``rel="noopener noreferrer"``
    y en pestana nueva, para no entregar la pestana actual a un tercero.
    """
    handle = esc(DEVELOPER["handle"])
    user = esc(DEVELOPER["tiktok_user"])
    return (
        '<a class="devtt" href="/tiktok" aria-label="Desarrollador" '
        f'title="TikTok oficial de {handle}">'
        '<span class="devk">Dev</span>'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true">'
        '<path d="M13.6 3.5v10.4a3.6 3.6 0 1 1-3.2-3.58"/>'
        '<path d="M13.6 3.5c.4 2.7 2.1 4.4 4.9 4.7"/></svg>'
        f'<span class="devt">@{user}</span></a>'
    )


def footer() -> str:
    """Pie compacto: dos renglones como maximo en cualquier ancho.

    Antes eran tres bloques apilados (barra social, tarjeta alta del
    desarrollador y linea legal), lo que estiraba el final de todas las paginas.
    Ahora la marca, el chip del desarrollador y los accesos comparten el primer
    renglon, y la nota legal ocupa el segundo. En movil la barra de accesos baja
    sola a su propia linea sin crecer mas.
    """
    return (
        '<footer class="foot"><div class="footin">'
        '<div class="footrow">'
        '<span class="footbrand">LIKES999 <b>GALAXY</b></span>'
        + developer_html()
        + social_bar_html()
        + "</div>"
        '<p class="footnote">Envio simulado mientras la puerta de despacho este '
        "cerrada. Free Fire LATAM y Brasil.</p>"
        '<p class="footcopy">&copy; 2026 LIKES999 GALAXY. Todos los derechos '
        "reservados.</p>"
        "</div></footer>"
    )
