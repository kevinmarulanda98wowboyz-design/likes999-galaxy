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
* ``EMBLEM``, ``FAVICON``, ``TESTBAR`` -- the shared chrome fragments.
* ``head()``, ``header()``, ``footer()`` -- the shell every page builds on.

Modules that used to carry their own copy import from here instead, so a change
to the identity is a change in one file.
"""

from __future__ import annotations

from .banners import social_bar_html
from .html import build_meta, esc


PREMIUM_STYLE = r"""
:root{
 --bg:#0e1116;--bg2:#131822;--panel:rgba(23,28,38,.66);--panel2:rgba(29,35,47,.72);
 --line:#232a37;--line2:#2e3746;--gold:#8fb8f0;--gold2:#c2d8f7;--gold3:#4a6c9c;
 --goldw:#e6c169;
 --vio:#7d8fd4;--vio2:#b3c0ea;--cyan:#8ab4f8;
 --neon:#9cc7e8;--neon2:#c6ddf3;
 --txt:#e7ebf2;--dim:#98a3b7;--dim2:#6c7689;
 --ok:#5cc98e;--warn:#e0b567;--bad:#e07a8b;--info:#7aa9e8;
 --r:18px;--r-sm:12px;--sh:0 22px 55px -28px rgba(0,0,0,.6);
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
 background:
  radial-gradient(1100px 620px at 82% -12%,rgba(125,143,212,.10),transparent 60%),
  radial-gradient(900px 520px at -8% 6%,rgba(138,180,248,.06),transparent 55%),
  radial-gradient(760px 420px at 50% 108%,rgba(143,184,240,.06),transparent 60%),
  linear-gradient(180deg,var(--bg),var(--bg2));
 background-attachment:fixed;color:var(--txt);min-height:100vh;
 font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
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
.brand{display:flex;align-items:center;gap:11px;min-width:0}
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
nav.menu a.on{color:var(--gold2);border-color:var(--line2);background:rgba(143,184,240,.08)}
nav.menu a.soon{opacity:.45;cursor:not-allowed}
.pill{display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border-radius:999px;
 border:1px solid var(--line2);background:rgba(255,255,255,.03);font-size:12px;color:var(--dim)}
.pill .dot{width:7px;height:7px;border-radius:50%;background:var(--dim2)}
.pill.ok .dot{background:var(--ok)}
.pill.warn .dot{background:var(--warn)}
.wrap{max-width:1160px;margin:0 auto;padding:18px 16px 40px}
/* ---- hero ---- */
.hero{text-align:center;padding:30px 8px 12px;position:relative}
.kicker{display:inline-block;font-size:11px;letter-spacing:3px;text-transform:uppercase;
 color:var(--vio2);border:1px solid var(--line2);border-radius:999px;padding:6px 14px;
 background:rgba(125,143,212,.08);margin-bottom:16px}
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
.field input:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 3px rgba(143,184,240,.12)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:9px;
 padding:16px 22px;border-radius:14px;border:none;cursor:pointer;font-weight:800;font-size:15px;
 background:linear-gradient(92deg,var(--gold2),var(--gold));color:#0e1420;
 box-shadow:0 10px 26px rgba(143,184,240,.22);white-space:nowrap}
.btn:hover{filter:brightness(1.05)}
.btn.sec{background:transparent;color:var(--txt);border:1px solid var(--line2);box-shadow:none}
.btn.vio{background:linear-gradient(92deg,var(--vio2),var(--vio));color:#12162a;box-shadow:0 10px 26px rgba(125,143,212,.24)}
.btn:disabled{opacity:.5;cursor:not-allowed}
.autoreg{display:flex;align-items:center;gap:9px;justify-content:center;margin:16px auto 0;
 color:var(--dim);font-size:13px;max-width:640px;flex-wrap:wrap}
.tag{font-size:10px;letter-spacing:1.6px;text-transform:uppercase;color:var(--gold2);
 border:1px solid var(--gold3);border-radius:999px;padding:3px 9px;background:rgba(143,184,240,.08)}
.hint{text-align:center;color:var(--dim2);font-size:13px;margin:14px 0 0}
.hint strong{color:var(--gold2);cursor:pointer}
/* ---- banners ---- */
.banner{border-radius:var(--r-sm);padding:13px 16px;margin:16px 0;font-size:13.5px;
 border-left:3px solid var(--info);background:rgba(122,169,232,.08);color:var(--txt)}
.banner.warn{border-left-color:var(--warn);background:rgba(224,181,103,.09)}
.banner.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
.banner.ok{border-left-color:var(--ok);background:rgba(92,201,142,.09)}
/* ---- panels / cards ---- */
.panel{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);
 padding:18px;margin-bottom:16px;backdrop-filter:blur(8px);box-shadow:var(--sh)}
.galhead{display:flex;align-items:center;gap:11px;justify-content:space-between;
 margin-bottom:12px;flex-wrap:wrap}
.galhead h2{font-size:16px;margin:0;letter-spacing:.3px}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700}
.badge.ok,.confirmada{background:rgba(92,201,142,.16);color:var(--ok)}
.badge.warn,.ambigua,.declarada{background:rgba(224,181,103,.16);color:var(--warn)}
.badge.bad,.desconocida{background:rgba(224,122,139,.16);color:var(--bad)}
.badge.info{background:rgba(122,169,232,.16);color:var(--info)}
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
 background:linear-gradient(120deg,rgba(125,143,212,.09),rgba(156,199,232,.05) 55%,rgba(143,184,240,.06));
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
.gxlink:hover{text-decoration:none;border-color:rgba(156,199,232,.5);
 background:rgba(156,199,232,.06);transform:translateY(-1px)}
.gxlink .gxi{display:grid;place-items:center;width:36px;height:36px;border-radius:50%;
 border:1px solid var(--line2);flex:0 0 auto}
.gxlink .gxlt{display:block;font-size:13.5px;font-weight:700}
.gxlink .gxls{display:block;font-size:11px;color:var(--dim2)}
/* ---- equipment boxes ---- */
.chips{display:flex;gap:7px;flex-wrap:wrap;margin-bottom:14px}
.chip{padding:7px 13px;border-radius:999px;border:1px solid var(--line2);
 background:rgba(255,255,255,.03);color:var(--dim);font-size:12px;font-weight:600;cursor:pointer}
.chip.on{color:var(--gold2);border-color:var(--gold3);background:rgba(143,184,240,.1)}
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
.rar.GOLD,.rar.RED{background:linear-gradient(92deg,var(--goldw),#c9a94f);color:#0e1420}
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
input,select,textarea{font:inherit;width:100%;padding:13px 14px;border-radius:11px;
 border:1px solid var(--line2);background:rgba(6,8,14,.85);color:var(--txt)}
input:focus,select:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 3px rgba(143,184,240,.12)}
.check{display:flex;gap:10px;align-items:flex-start;margin-top:14px;font-size:13px;color:var(--dim)}
.check input{width:auto;min-width:22px;height:22px;padding:0;margin-top:2px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:560px){.grid2{grid-template-columns:1fr}}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--dim2);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.5px}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace;word-break:break-all}
.token{background:rgba(6,8,14,.8);border:1px dashed var(--gold);border-radius:11px;padding:13px;font-size:13px}
.note{border-left:3px solid var(--gold);background:rgba(143,184,240,.08);padding:11px 14px;
 border-radius:8px;font-size:13px;margin-bottom:12px}
.note.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
.note.ok{border-left-color:var(--ok);background:rgba(92,201,142,.09)}
.dim{color:var(--dim)}.dim2{color:var(--dim2)}
.small{font-size:12.5px}
.sq{border-left:3px solid var(--vio)}
footer.foot{border-top:1px solid var(--line);margin-top:8px;padding:20px 16px;color:var(--dim2);font-size:12.5px}
footer.foot .inner{max-width:1160px;margin:0 auto;display:flex;gap:14px;
 justify-content:space-between;flex-wrap:wrap}
.sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;
 clip:rect(0 0 0 0);white-space:nowrap;border:0}
.tbar{background:rgba(224,181,103,.1);border-bottom:1px solid rgba(224,181,103,.35);
 color:#ecd9a8;font-size:12.5px;font-weight:600;text-align:center;padding:8px 12px}
/* M72 — discreet sponsor slots. In normal flow only: no fixed position, no
   overlay, no z-index. They read as a quiet card, never a pop-up. */
.slot{position:relative;background:linear-gradient(180deg,rgba(29,35,47,.55),rgba(21,25,34,.60));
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
/* Footer social bar: navigation, distinct from a paid slot (solid, not dashed). */
.social{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin:6px 0 14px}
.social a{display:inline-flex;align-items:center;gap:7px;color:var(--dim);
 background:var(--panel2);border:1px solid var(--line);border-radius:999px;
 padding:7px 14px;font-size:12.5px;font-weight:600;text-decoration:none;
 transition:border-color .15s,color .15s}
.social a:hover{border-color:var(--line2);color:var(--txt)}
.social a svg{color:var(--vio2)}
/* M72 — premium card polish. Slightly stronger depth and a text-shadow on the
   name so it stays legible over a bright avatar. */
.pcard{position:relative}
.pname{text-shadow:0 2px 14px rgba(0,0,0,.55)}
.avatar{box-shadow:0 0 0 1px rgba(143,184,240,.20),0 14px 30px -18px rgba(0,0,0,.6)}
.item{transition:transform .14s,border-color .14s,box-shadow .14s;cursor:pointer}
.item:hover{transform:translateY(-3px);border-color:var(--line2);
 box-shadow:0 12px 26px rgba(0,0,0,.45)}
.item:focus-visible{outline:2px solid var(--vio2);outline-offset:2px}
@media(max-width:640px){.slot{padding:14px 14px}.social a{padding:6px 11px}}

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
 background:linear-gradient(180deg,rgba(29,35,47,.58),rgba(21,25,34,.64));
 box-shadow:var(--sh)}
.pname{letter-spacing:-.4px}
.avatar{box-shadow:0 0 0 1px rgba(143,184,240,.22),0 14px 30px -18px rgba(0,0,0,.6)}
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
.field input:focus{box-shadow:0 0 0 3px rgba(143,184,240,.14)}
/* Slots de patrocinio: mas discretos aun, sin ganar protagonismo. */
.slot:hover{border-color:var(--line2)}
h2,.galhead h2{letter-spacing:.2px}
/* M76 — Adsterra unit: same normal-flow contract as the house slots. Only
   rendered when the operator opts in; otherwise the markup is absent entirely. */
.adslot{position:relative;background:linear-gradient(180deg,rgba(29,35,47,.55),rgba(21,25,34,.60));
 border:1px dashed var(--line2);border-radius:var(--r-sm);padding:16px 18px;margin:18px 0;
 display:grid;gap:6px;min-height:60px}
.adslot .slabel{position:absolute;top:-9px;left:14px;background:var(--bg2);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:9.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
/* M76 — result / status screen. A calm, high-contrast log: one row per fact,
   each with its icon, and a prominent status flag. */
.resultcard{position:relative;border:1px solid var(--line2);border-radius:var(--r);
 padding:24px 22px;background:linear-gradient(180deg,rgba(29,35,47,.58),rgba(21,25,34,.64));
 box-shadow:var(--sh)}
.rflag{display:inline-block;font-size:11px;letter-spacing:1.6px;text-transform:uppercase;
 font-weight:800;padding:5px 12px;border-radius:999px;margin-bottom:12px}
.rflag.ok{color:#0d1a13;background:linear-gradient(92deg,#8fd9b0,var(--ok))}
.rflag.warn{color:#0e1420;background:linear-gradient(92deg,var(--gold2),var(--gold))}
.rhead{font-size:26px;margin:0 0 14px;letter-spacing:-.4px;font-weight:800}
.rows{display:grid;gap:10px;margin:16px 0 6px}
.rrow{display:grid;grid-template-columns:34px 1fr auto;align-items:center;gap:12px;
 background:var(--panel2);border:1px solid var(--line2);border-radius:var(--r-sm);
 padding:13px 15px}
.ric{display:grid;place-items:center;width:34px;height:34px;border-radius:50%;
 border:1px solid var(--line2);background:rgba(143,184,240,.06);color:var(--gold2)}
.ric svg{width:17px;height:17px}
.rlabel{font-size:12px;letter-spacing:1.2px;text-transform:uppercase;color:var(--dim2);
 font-weight:700}
.rval{font-size:20px;font-weight:800;color:var(--gold2);font-family:ui-monospace,Menlo,Consolas,monospace}
.rval.na{color:var(--dim2);font-size:14px;font-family:inherit}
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
nav.menu a.on{border-color:rgba(156,199,232,.45);
 background:linear-gradient(180deg,rgba(156,199,232,.10),rgba(143,184,240,.06))}
.field input:focus{border-color:var(--neon);box-shadow:0 0 0 3px rgba(156,199,232,.12)}
.chip.on{color:var(--neon2);border-color:rgba(156,199,232,.5);
 background:rgba(156,199,232,.10)}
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
border:1px solid var(--line);background:var(--gold);color:#0e1420;font-weight:700;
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
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.row>*{flex:1 1 auto;min-width:0}
.row input,.row select,.row button,.row form{max-width:100%}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
.pager{display:flex;gap:8px;align-items:center;justify-content:space-between;margin-top:12px}
.pager a,.pager span{padding:8px 12px;border:1px solid var(--line);border-radius:8px;
text-decoration:none;color:var(--txt)}
.danger{background:var(--bad);color:#1a0f12}
.ghost{background:transparent;color:var(--txt);border:1px solid var(--line)}
/* The test-mode bar on the admin pages. Same words, same intent as .tbar. */
.testbar{background:rgba(224,181,103,.1);border-bottom:1px solid rgba(224,181,103,.35);
color:#ecd9a8;font-size:13px;font-weight:600;text-align:center;padding:8px 12px;line-height:1.35}
.testbar strong{color:#f4e6c4}
/* Request lifecycle states, used by the admin request table. */
.recibida,.en_cola{background:rgba(122,169,232,.16);color:var(--info)}
.enviada_por_proveedor{background:rgba(125,143,212,.18);color:var(--vio2)}
.incierta,.no_disponible,.paused{background:rgba(224,181,103,.16);color:var(--warn)}
.rechazada,.error{background:rgba(224,122,139,.16);color:var(--bad)}
.active{background:rgba(92,201,142,.16);color:var(--ok)}
.deleted{background:rgba(154,164,189,.16);color:var(--dim)}

/* ---- page components ported from the retired per-page stylesheets ---- */
.brand .nm i{color:var(--gold);font-style:normal}
.brand .nm u{color:var(--gold2);text-decoration:none}
.dot{width:8px;height:8px;border-radius:50%;background:var(--warn); box-shadow:none}
.hero::before{content:"";position:absolute;inset:0;pointer-events:none; background: radial-gradient(520px 200px at 15% 0%,rgba(143,184,240,.13),transparent 70%), radial-gradient(400px 180px at 100% 100%,rgba(122,169,232,.08),transparent 70%)}
.hero>*{position:relative}
h1.title{font-size:clamp(25px,6.2vw,40px);margin:0 0 8px;letter-spacing:.6px; font-weight:800;line-height:1.05}
h1.title em{font-style:normal;background:linear-gradient(90deg,var(--gold2),var(--gold)); -webkit-background-clip:text;background-clip:text;color:transparent}
.btn:active{transform:translateY(0)}
.btn.sec:hover{border-color:var(--gold);color:var(--gold2)}
.autoreg .tag{border:1px solid var(--line2);background:var(--panel);border-radius:999px; padding:4px 10px;font-weight:600}
.panel.sq{border-radius:6px}
.panel h2{font-size:15px;margin:0 0 12px;letter-spacing:.4px}
.pcard .cover{height:96px;background: linear-gradient(120deg,rgba(143,184,240,.22),transparent 60%), linear-gradient(300deg,rgba(122,169,232,.16),transparent 60%),#12161e; border-bottom:1px solid var(--line)}
.pcard .body{padding:0 18px 18px;margin-top:-46px}
.prow{display:flex;gap:16px;align-items:flex-end;flex-wrap:wrap}
.pid{min-width:0;flex:1 1 220px;padding-bottom:4px}
.badge.gold{border-color:#8a7442;color:var(--goldw);background:rgba(230,193,105,.08)}
.tile{border:1px solid var(--line);border-radius:15px;background:linear-gradient(180deg,#0e1420,#12161e); padding:11px;cursor:pointer;text-align:left;color:var(--txt);display:flex;flex-direction:column; gap:9px;transition:transform .12s ease,border-color .12s ease;font:inherit}
.tile:hover{transform:translateY(-2px);border-color:var(--gold3)}
.tile:active{transform:translateY(0)}
.tile .frame{position:relative;width:100%;aspect-ratio:1/1;border-radius:11px; background:radial-gradient(circle at 50% 40%,#1c2331,#12161e);border:1px solid var(--line); display:flex;align-items:center;justify-content:center;overflow:hidden}
.tile .frame img{width:100%;height:100%;object-fit:contain;display:block; opacity:0;transition:opacity .35s ease}
.tile .frame img.on{opacity:1}
.tile .frame .noimg{color:var(--dim2);font-size:10.5px;text-align:center;padding:8px;line-height:1.35}
.tile .tname{font-size:13px;font-weight:700;line-height:1.3;margin:0; display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden; min-height:2.6em}
.tile .tmeta{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.tile .slot{font-size:10px;letter-spacing:.6px;text-transform:uppercase;color:var(--dim2); font-weight:700}
.r-PURPLE .frame{border-color:#9b8ce0}
.r-BLUE .frame{border-color:#7aa9e8}
.r-GREEN .frame{border-color:#5cc98e}
.r-GOLD .frame{border-color:var(--goldw)}
.r-RED .frame{border-color:#e07a8b}
.r-ORANGE .frame{border-color:#e2a878}
.empty svg{width:52px;height:52px;opacity:.5;margin-bottom:12px}
.modal .big{width:100%;aspect-ratio:1/1;border-radius:15px;background:#12161e; border:1px solid var(--line);display:flex;align-items:center;justify-content:center; overflow:hidden;margin-bottom:14px}
.modal .big img{width:100%;height:100%;object-fit:contain}
.modal h3{margin:0 0 4px;font-size:18px}
.top{position:sticky;top:0;z-index:20;backdrop-filter:blur(10px); background:rgba(14,17,22,.82);border-bottom:1px solid var(--line)}
.notice{max-width:820px;margin:20px auto 0;padding:14px 16px;border-radius:14px; border:1px solid var(--line2);background:linear-gradient(180deg,rgba(224,181,103,.07), rgba(224,181,103,.02));display:flex;gap:10px;align-items:flex-start;text-align:left}
.notice .ic{color:var(--warn);flex:none;margin-top:2px}
.notice strong{color:var(--warn)}
.card.rec{border-color:var(--gold);box-shadow:var(--sh)}
.card h2{margin:4px 0 2px;font-size:20px;letter-spacing:.3px}
.price{display:flex;align-items:baseline;gap:6px;margin:12px 0 4px}
.price b{font-size:40px;letter-spacing:-1px;color:var(--gold2);font-weight:800}
.price span{color:var(--dim);font-size:13.5px}
ul.feat{list-style:none;padding:0;margin:16px 0 20px;display:grid;gap:10px}
ul.feat li{display:flex;gap:9px;align-items:flex-start;font-size:14px;color:var(--txt)}
ul.feat li .tick{color:var(--ok);flex:none;margin-top:1px}
ul.feat li .k{color:var(--dim);font-size:12.5px;display:block}
.btn.off{border:1px dashed var(--line2);background:rgba(255,255,255,.02); color:var(--dim);cursor:not-allowed}
.btn.off:hover{filter:none}
.btnnote{font-size:11.5px;color:var(--dim2);text-align:center;margin-top:9px}
td.n{color:var(--gold2);font-weight:700}
.faq{display:grid;gap:10px}
.faq details{border:1px solid var(--line);border-radius:12px;padding:12px 14px; background:rgba(255,255,255,.015)}
.faq summary{cursor:pointer;font-weight:600;color:var(--txt)}
.faq p{color:var(--dim);margin:10px 0 0;font-size:13.5px}
.foot{border-top:1px solid var(--line);margin-top:34px}
.foot .inner{max-width:1120px;margin:0 auto;padding:16px;display:flex;gap:12px; flex-wrap:wrap;justify-content:space-between;color:var(--dim2);font-size:12.5px}

"""


#: Mobile-app shell: bottom tab bar, side drawer, full-screen sections and the
#: two modals (rewarded ad, checkout). Kept apart from ``PREMIUM_STYLE`` so the
#: desktop surfaces keep exactly the CSS they had; only the surfaces that opt in
#: with :func:`app_shell` carry this block.
#:
#: The accents follow the approved mock-up: gold gradients for the calls to
#: action, neon green for anything that is live, and a near-black canvas so the
#: panels read as raised cards rather than a flat page.
APP_STYLE = r"""
:root{
 --app-bg:#021825;--app-card:#081727;--app-card2:#0b1e30;
 --app-line:rgba(123,215,186,.14);--app-line2:rgba(123,215,186,.24);
 --mint:#7bd7ba;--mint2:#5fc4a4;
 --gd1:#F5A623;--gd2:#D4AF37;--gd3:#FFD27A;
 --neon:#7bd7ba;--neon-dim:rgba(123,215,186,.16);
 --tabh:66px;
}
body{background:linear-gradient(180deg,#021825,#081727)}
/* ---- sections: one visible at a time, no reload ---- */
.screen{display:none;padding-bottom:calc(var(--tabh) + 22px);animation:fade .22s ease}
.screen.active{display:block}
@keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.screen.active{animation:none}}

/* ---- header: hamburger + compact brand + live pill ---- */
.appbar{position:sticky;top:0;z-index:60;background:rgba(2,24,37,.92);
 backdrop-filter:blur(14px);border-bottom:1px solid var(--app-line)}
.appbar .row{display:flex;align-items:center;gap:10px;padding:9px 12px}
.burger{width:42px;height:42px;flex:0 0 auto;display:grid;place-items:center;
 border:1px solid var(--app-line2);border-radius:12px;background:rgba(255,255,255,.03);
 color:#e8eef7;cursor:pointer;transition:border-color .15s,background .15s}
.burger:hover{border-color:var(--mint);background:rgba(123,215,186,.08)}
.burger svg{width:20px;height:20px}
.appbar .bname{font-size:14px;font-weight:800;letter-spacing:.04em;margin-left:2px}
.appbar .bname i{font-style:normal;color:var(--mint)}
.appbar .live{margin-left:auto;display:inline-flex;align-items:center;gap:6px;
 font-size:10.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;
 color:var(--neon);border:1px solid var(--neon-dim);background:rgba(0,255,102,.06);
 padding:5px 10px;border-radius:999px;white-space:nowrap}
.appbar .live .dot{width:6px;height:6px;border-radius:50%;background:var(--neon);
 box-shadow:0 0 8px var(--neon);animation:pulse 1.8s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
@media (prefers-reduced-motion:reduce){.appbar .live .dot{animation:none}}

/* ---- bottom tab bar: pinned to the bottom of the viewport ---- */
.tabbar{position:fixed;left:0;right:0;bottom:0;z-index:70;display:flex;
 background:rgba(2,24,37,.95);backdrop-filter:blur(16px);
 border-top:1px solid var(--app-line);padding-bottom:env(safe-area-inset-bottom)}
.tabbar button{flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;
 padding:9px 2px 8px;background:none;border:0;color:#7d8798;font:inherit;
 font-size:10px;font-weight:600;letter-spacing:.02em;cursor:pointer;
 transition:color .15s;min-height:var(--tabh)}
.tabbar button svg{width:21px;height:21px;stroke-width:1.9}
.tabbar button[aria-current="true"]{color:var(--mint)}
.tabbar button[aria-current="true"] svg{filter:drop-shadow(0 0 6px rgba(123,215,186,.55))}
.tabbar button:focus-visible{outline:2px solid var(--mint);outline-offset:-3px}

/* ---- side drawer (hamburger) ---- */
.scrim{position:fixed;inset:0;z-index:80;background:rgba(0,0,0,.62);
 opacity:0;pointer-events:none;transition:opacity .22s}
.scrim.on{opacity:1;pointer-events:auto}
.drawer{position:fixed;top:0;bottom:0;left:0;z-index:90;width:270px;max-width:82vw;
 background:linear-gradient(180deg,#081727,#021825);border-right:1px solid var(--app-line2);
 transform:translateX(-102%);transition:transform .26s cubic-bezier(.2,.8,.2,1);
 display:flex;flex-direction:column;box-shadow:22px 0 60px -30px #000}
.drawer.on{transform:none}
.drawer .dh{padding:16px 16px 12px;border-bottom:1px solid var(--app-line)}
.drawer .dh .nm{font-size:14px;font-weight:800;letter-spacing:.04em}
.drawer .dh .nm i{font-style:normal;color:var(--mint)}
.drawer .dh .sb{display:block;font-size:11px;color:#6f7a8c;margin-top:2px}
.drawer nav{padding:8px 0;overflow-y:auto;flex:1}
.drawer nav a{display:flex;align-items:center;gap:11px;padding:12px 16px;color:#cfd7e3;
 font-size:13.5px;text-decoration:none;border-left:2px solid transparent}
.drawer nav a:hover{background:rgba(123,215,186,.07);border-left-color:var(--mint);
 color:#fff;text-decoration:none}
.drawer nav a svg{width:17px;height:17px;flex:0 0 auto;color:var(--mint)}
.drawer .df{padding:12px 16px;border-top:1px solid var(--app-line);font-size:10.5px;color:#5d6779}
@media (prefers-reduced-motion:reduce){.drawer{transition:none}.scrim{transition:none}}

/* ---- app cards ---- */
.appcard{background:linear-gradient(180deg,var(--app-card2),var(--app-card));
 border:1px solid var(--app-line);border-radius:18px;padding:15px;margin:0 0 13px;
 box-shadow:0 20px 50px -34px #000}
.appcard.glow{border-color:rgba(123,215,186,.34);
 box-shadow:0 0 0 1px rgba(123,215,186,.09),0 22px 55px -34px #000}
.appcard h2{margin:0 0 4px;font-size:15px;letter-spacing:.02em}
.appcard .lead{margin:0;color:#93a0b4;font-size:12.5px}
.wrap-app{max-width:640px;margin:0 auto;padding:14px 13px 0}

/* ---- buttons ---- */
.abtn{display:inline-flex;align-items:center;justify-content:center;gap:8px;
 width:100%;padding:13px 16px;border:0;border-radius:13px;font:inherit;
 font-size:14px;font-weight:800;letter-spacing:.02em;cursor:pointer;min-height:48px}
.abtn.gold{background:linear-gradient(135deg,var(--mint),var(--mint2));color:#04201a;
 box-shadow:0 12px 30px -14px rgba(123,215,186,.6)}
.abtn.gold:hover{filter:brightness(1.07)}
/* Oro en dosis minima: solo el boton "Ver" y la insignia de plan recomendado. */
.abtn.gold2{background:linear-gradient(135deg,var(--gd1),var(--gd2));color:#231703;
 box-shadow:0 10px 24px -14px rgba(245,166,35,.6)}
.abtn.gold2:hover{filter:brightness(1.07)}
.abtn.ghost{background:rgba(255,255,255,.04);color:#dfe6f0;
 border:1px solid var(--app-line2)}
.abtn.ghost:hover{border-color:var(--mint)}
.abtn:disabled{opacity:.5;cursor:not-allowed;filter:none}
.abtn:focus-visible{outline:2px solid var(--mint);outline-offset:2px}

/* ---- stat tiles + hero ---- */
.tiles{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.tile{background:rgba(255,255,255,.025);border:1px solid var(--app-line);
 border-radius:14px;padding:12px}
.tile .k{font-size:10px;text-transform:uppercase;letter-spacing:.09em;color:#77839a}
.tile .v{font-size:19px;font-weight:800;margin-top:5px;color:#eef3fa;
 overflow-wrap:anywhere}
.tile .v.gold{color:var(--mint)}
.hero-app{text-align:center;padding:22px 4px 16px}
.hero-app .kick{font-size:10.5px;font-weight:800;letter-spacing:.22em;
 text-transform:uppercase;color:var(--mint)}
.hero-app h1{margin:9px 0 7px;font-size:27px;line-height:1.1;letter-spacing:-.01em}
.hero-app h1 em{font-style:normal;
 background:linear-gradient(135deg,var(--mint),#a8ecdb);
 -webkit-background-clip:text;background-clip:text;color:transparent}
.hero-app p{margin:0;color:#94a1b5;font-size:13px}
.field-app{display:flex;gap:9px;margin-top:15px}
.field-app input{flex:1;min-width:0;padding:13px 14px;border-radius:13px;
 border:1px solid var(--app-line2);background:rgba(255,255,255,.04);
 color:#eef3fa;font:inherit;font-size:15px;min-height:48px}
.field-app input:focus{outline:0;border-color:var(--mint)}
.field-app input::placeholder{color:#67728a}

/* ---- banner placeholder (ad) ---- */
.adslot{display:flex;align-items:center;gap:12px;margin:0 0 13px;padding:13px 15px;
 border:1px dashed rgba(123,215,186,.3);border-radius:15px;
 background:rgba(123,215,186,.035);color:#8b96a8;font-size:11.5px}
.adslot .tag{flex:0 0 auto;font-size:9.5px;font-weight:800;letter-spacing:.1em;
 text-transform:uppercase;color:#04201a;background:linear-gradient(135deg,var(--mint),var(--mint2));
 padding:4px 9px;border-radius:7px}
.adslot .txt{line-height:1.4}

/* ---- plan cards ---- */
.plan{background:linear-gradient(180deg,var(--app-card2),var(--app-card));
 border:1px solid var(--app-line);border-radius:18px;padding:17px;margin-bottom:13px;
 position:relative;overflow:hidden}
.plan.rec{border-color:rgba(123,215,186,.42)}
.plan.rec::before{content:"RECOMENDADO";position:absolute;top:0;right:0;
 font-size:9px;font-weight:800;letter-spacing:.12em;color:#241803;
 background:linear-gradient(135deg,var(--gd1),var(--gd2));padding:5px 11px;
 border-bottom-left-radius:11px}
.plan .pn{font-size:16px;font-weight:800;letter-spacing:.03em}
.plan .pp{font-size:29px;font-weight:800;margin:7px 0 2px;
 background:linear-gradient(135deg,var(--mint),#a8ecdb);
 -webkit-background-clip:text;background-clip:text;color:transparent}
.plan .pp small{font-size:12.5px;font-weight:600;color:#7c8798;
 -webkit-text-fill-color:#7c8798}
.plan ul{list-style:none;margin:12px 0 15px;padding:0}
.plan li{display:flex;gap:9px;align-items:flex-start;padding:5px 0;font-size:13px;
 color:#c3ccda}
.plan li svg{width:15px;height:15px;flex:0 0 auto;color:var(--mint);margin-top:2px}

/* ---- modals (rewarded ad + checkout) ---- */
.ov{position:fixed;inset:0;z-index:100;display:none;place-items:center;padding:16px;
 background:rgba(2,16,26,.88);backdrop-filter:blur(6px)}
.ov.on{display:grid}
.ov .card{width:100%;max-width:430px;background:linear-gradient(180deg,#0b1e30,#081727);
 border:1px solid var(--app-line2);border-radius:20px;padding:20px;
 box-shadow:0 30px 80px -40px #000}
.ov .card h3{margin:0 0 6px;font-size:17px}
.ov .card p{margin:0;color:#93a0b4;font-size:12.5px;line-height:1.55}
.adstage{aspect-ratio:16/9;margin:15px 0 13px;border-radius:14px;display:grid;
 place-items:center;gap:8px;text-align:center;color:#8b96a8;font-size:11.5px;
 border:1px solid var(--app-line);
 background:radial-gradient(400px 200px at 50% 20%,rgba(123,215,186,.10),transparent 65%),#04121e}
.adstage .play{width:46px;height:46px;border-radius:50%;display:grid;place-items:center;
 background:linear-gradient(135deg,var(--mint),var(--mint2));color:#04201a;font-size:17px}
.prog{height:7px;border-radius:99px;background:rgba(255,255,255,.09);overflow:hidden}
.prog i{display:block;height:100%;width:0;border-radius:99px;
 background:linear-gradient(90deg,var(--mint),#a8ecdb);transition:width .25s linear}
.count{font-variant-numeric:tabular-nums}
.ov .row2{display:flex;gap:9px;margin-top:15px}
.ov .row2 .abtn{width:auto;flex:1}
.payline{display:flex;justify-content:space-between;gap:10px;padding:9px 0;
 border-bottom:1px solid var(--app-line);font-size:13px}
.payline:last-of-type{border-bottom:0}
.payline b{color:var(--mint);font-variant-numeric:tabular-nums}
.demo{display:inline-block;margin-bottom:12px;font-size:9.5px;font-weight:800;
 letter-spacing:.1em;text-transform:uppercase;color:#04201a;
 background:linear-gradient(135deg,var(--mint),var(--mint2));padding:4px 9px;border-radius:7px}
.honest{margin-top:13px;font-size:11px;color:#7c8798;line-height:1.5;
 border-left:2px solid var(--app-line2);padding-left:10px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
"""


EMBLEM = (
    '<svg class="emblem" viewBox="0 0 64 64" role="img" aria-label="LIKES999 GALAXY">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#c2d8f7"/><stop offset=".55" stop-color="#8fb8f0"/>'
    '<stop offset="1" stop-color="#7d8fd4"/></linearGradient></defs>'
    '<path d="M32 3l25 14.5v29L32 61 7 46.5v-29z" fill="none" stroke="url(#g)" '
    'stroke-width="2.5"/>'
    '<path d="M32 14l4.6 10.4L47 26l-7.6 7.3 1.8 10.7L32 39.4 22.8 44l1.8-10.7L17 26l10.4-1.6z" '
    'fill="url(#g)"/>'
    '<circle cx="32" cy="32" r="2.6" fill="#12161e"/></svg>'
)

#: Shown where it cannot be missed: no real dispatch happens in this build.
TESTBAR = (
    '<div class="tbar" role="status"><strong>Modo de prueba:</strong> '
    "no se envian likes reales. No hay ningun proveedor autorizado.</div>"
)


#: Self-contained favicon: a gold shield on the dark theme, as an SVG data URI.
#: Inline so the page makes no request for it and nothing extra needs deploying.
FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Crect width='64' height='64' rx='14' fill='%230e1116'/%3E"
    "%3Cpath d='M32 8l19 11v22L32 56 13 41V19z' fill='none' stroke='%238fb8f0' "
    "stroke-width='3'/%3E%3Cpath d='M32 20l3.4 7.6L43 29l-5.6 5.4 1.3 7.9L32 38.6l-6.7 3.7 "
    "1.3-7.9L21 29l7.6-1.4z' fill='%238fb8f0'/%3E%3C/svg%3E"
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
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<meta name="color-scheme" content="dark">'
        '<meta name="theme-color" content="#0e1116">'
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


def header(*, active: str, right: str = "", public: bool = False) -> str:
    def nav(href: str, label: str, key: str) -> str:
        cls = "on" if key == active else ""
        return f'<a class="{cls}" href="{href}">{esc(label)}</a>'

    def soon(label: str) -> str:
        return (
            f'<a class="soon" aria-disabled="true" title="En preparacion">'
            f"{esc(label)}</a>"
        )

    if public:
        # The public surface must not advertise a dispatch control: real likes
        # delivery stays off, so the send link and the operator-only vendor
        # surface are simply absent here.
        menu = (
            nav("/consulta", "Consulta", "consulta")
            + soon("Objetos")
            + soon("Like Boost")
            + nav("/privacidad", "Privacidad", "privacidad")
        )
    else:
        menu = (
            nav("/galaxy", "Consola UID", "galaxy")
            + nav("/planes", "Planes", "planes")
            + nav("/galaxy#likes", "Enviar likes", "likes")
            + nav("/vendedores", "Vendedores", "vendedores")
            + nav("/privacidad", "Privacidad", "privacidad")
        )

    return (
        '<header class="top"><div class="inner">'
        '<div class="brand">' + EMBLEM
        + '<div class="bt"><span class="nm">LIKES <i>999</i> GALAXY</span>'
        '<span class="sb">Galaxy Premium</span></div></div>'
        '<nav class="menu" aria-label="Navegacion principal">'
        + menu + "</nav>" + right + "</div></header>" + TESTBAR
    )


def footer() -> str:
    return (
        '<footer class="foot">'
        + social_bar_html()
        + '<div class="inner">'
        "<span>LIKES999 GALAXY — consola de UID y panel de vendedores.</span>"
        '<span><a href="/galaxy">Consola</a> · <a href="/consulta">Consulta</a> · '
        '<a href="/privacidad">Privacidad</a></span>'
        "</div></footer>"
    )
