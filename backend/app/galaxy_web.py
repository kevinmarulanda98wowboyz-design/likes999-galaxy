"""LIKES999 GALAXY — premium public web interface (M70).

Two server-rendered surfaces, one self-contained module:

* ``/galaxy``      — the public UID console: search box, live profile preview
                     (calls the read-only ``POST /api/public/scan``), equipment
                     "boxes" and visual gauges, plus the honest likes request
                     section gated by the 24 h cooldown and the license quota.
* ``/vendedores``  — the B2B reseller panel: API key status, the 365-day annual
                     license countdown and the daily quota balance
                     (``likes_reserved_today`` / ``remaining_today``).

Why server-rendered HTML and one inline script, not an SPA
----------------------------------------------------------
The project already ships FastAPI and no bundler; a SPA would add a build step
and a framework for a page that is one fetch and one render. The single inline
script is authorised by a per-response CSP nonce (``default-src 'none'``), so a
hostile UID can never inject markup: every value is written with
``textContent``/``setAttribute``.

Honesty rules the markup and the script both enforce
----------------------------------------------------
* A region is shown as *confirmada* only when the backend resolved a single
  code. *ambigua*/*desconocida* are rendered as exactly that and never default
  to a plausible-looking code.
* When the active source returns sample data the page says so and labels the
  card as demonstration data.
* An absent value is rendered as "no disponible", never filled in.
* The gauges are derived from counts the backend actually returned (sections
  answered, equipped items, region provenance). No scale is invented.
* No submission claims a delivery: an accepted request reserves quota, it does
  not add likes.
"""

from __future__ import annotations

from .ads import ad_unit_html
from .banners import slot_html, social_bar_html
from .config import settings
from .html import esc

# --------------------------------------------------------------------------- #
# Premium style. Inline only: no CDN, no external font, no build step.
# --------------------------------------------------------------------------- #
_STYLE = r"""
:root{
 --bg:#05060b;--bg2:#0a0b14;--panel:rgba(18,20,32,.72);--panel2:rgba(24,27,42,.85);
 --line:#242a3f;--line2:#323a55;--gold:#e6c169;--gold2:#f7e2a6;--gold3:#9a7826;
 --vio:#8b6bff;--vio2:#b7a4ff;--cyan:#4fd1e5;
 --neon:#5ff0dc;--neon2:#9df8ec;
 --txt:#eef1f8;--dim:#9aa4bd;--dim2:#6d7794;
 --ok:#3ddc97;--warn:#ffc24b;--bad:#ff6b8a;--info:#6ea8fe;
 --r:18px;--r-sm:12px;--sh:0 18px 50px rgba(0,0,0,.55);
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
 background:
  radial-gradient(1100px 620px at 82% -12%,rgba(139,107,255,.16),transparent 60%),
  radial-gradient(900px 520px at -8% 6%,rgba(79,209,229,.10),transparent 55%),
  radial-gradient(760px 420px at 50% 108%,rgba(230,193,105,.10),transparent 60%),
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
 filter:drop-shadow(0 0 9px rgba(230,193,105,.4))}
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
.pill.ok .dot{background:var(--ok);box-shadow:0 0 9px var(--ok)}
.pill.warn .dot{background:var(--warn);box-shadow:0 0 9px var(--warn)}
.wrap{max-width:1160px;margin:0 auto;padding:18px 16px 40px}
/* ---- hero ---- */
.hero{text-align:center;padding:30px 8px 12px;position:relative}
.kicker{display:inline-block;font-size:11px;letter-spacing:3px;text-transform:uppercase;
 color:var(--vio2);border:1px solid var(--line2);border-radius:999px;padding:6px 14px;
 background:rgba(139,107,255,.08);margin-bottom:16px}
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
.field input:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 4px rgba(230,193,105,.16)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:9px;
 padding:16px 22px;border-radius:14px;border:none;cursor:pointer;font-weight:800;font-size:15px;
 background:linear-gradient(92deg,var(--gold2),var(--gold));color:#1a1406;
 box-shadow:0 10px 26px rgba(230,193,105,.22);white-space:nowrap}
.btn:hover{filter:brightness(1.05)}
.btn.sec{background:transparent;color:var(--txt);border:1px solid var(--line2);box-shadow:none}
.btn.vio{background:linear-gradient(92deg,var(--vio2),var(--vio));color:#0d0820;box-shadow:0 10px 26px rgba(139,107,255,.24)}
.btn:disabled{opacity:.5;cursor:not-allowed}
.autoreg{display:flex;align-items:center;gap:9px;justify-content:center;margin:16px auto 0;
 color:var(--dim);font-size:13px;max-width:640px;flex-wrap:wrap}
.tag{font-size:10px;letter-spacing:1.6px;text-transform:uppercase;color:var(--gold2);
 border:1px solid var(--gold3);border-radius:999px;padding:3px 9px;background:rgba(230,193,105,.08)}
.hint{text-align:center;color:var(--dim2);font-size:13px;margin:14px 0 0}
.hint strong{color:var(--gold2);cursor:pointer}
/* ---- banners ---- */
.banner{border-radius:var(--r-sm);padding:13px 16px;margin:16px 0;font-size:13.5px;
 border-left:3px solid var(--info);background:rgba(110,168,254,.08);color:var(--txt)}
.banner.warn{border-left-color:var(--warn);background:rgba(255,194,75,.09)}
.banner.bad{border-left-color:var(--bad);background:rgba(255,107,138,.10)}
.banner.ok{border-left-color:var(--ok);background:rgba(61,220,151,.09)}
/* ---- panels / cards ---- */
.panel{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);
 padding:18px;margin-bottom:16px;backdrop-filter:blur(8px);box-shadow:var(--sh)}
.galhead{display:flex;align-items:center;gap:11px;justify-content:space-between;
 margin-bottom:12px;flex-wrap:wrap}
.galhead h2{font-size:16px;margin:0;letter-spacing:.3px}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700}
.badge.ok,.confirmada{background:rgba(61,220,151,.16);color:var(--ok)}
.badge.warn,.ambigua,.declarada{background:rgba(255,194,75,.16);color:var(--warn)}
.badge.bad,.desconocida{background:rgba(255,107,138,.16);color:var(--bad)}
.badge.info{background:rgba(110,168,254,.16);color:var(--info)}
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
 background:conic-gradient(var(--gold) calc(var(--p)*1%),rgba(255,255,255,.07) 0);
 display:grid;place-items:center;position:relative}
.ring::after{content:"";position:absolute;inset:6px;border-radius:50%;background:#0b0d16}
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
 background:linear-gradient(120deg,rgba(139,107,255,.16),rgba(95,240,220,.10) 55%,rgba(230,193,105,.12));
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
.gxstat .v.neon{color:var(--neon2);text-shadow:0 0 14px rgba(95,240,220,.4)}
.gxstat .v.gold{color:var(--gold2);text-shadow:0 0 14px rgba(230,193,105,.3)}
.gxgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:13px 0 0}
.gxlink{display:flex;align-items:center;gap:11px;padding:11px 13px;border-radius:var(--r-sm);
 border:1px solid var(--line2);background:rgba(255,255,255,.03);color:var(--txt);
 transition:border-color .18s,background .18s,transform .18s}
.gxlink:hover{text-decoration:none;border-color:rgba(95,240,220,.5);
 background:rgba(95,240,220,.06);transform:translateY(-1px)}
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
.rar.BLUE{background:rgba(110,168,254,.9);color:#06101f}
.rar.PURPLE{background:rgba(183,164,255,.9);color:#120a26}
.rar.GOLD,.rar.RED{background:linear-gradient(92deg,var(--gold2),var(--gold));color:#1a1406}
.rar.ORANGE{background:rgba(255,160,80,.9);color:#241000}
.rar.GRAY,.rar.DEFAULT{background:rgba(154,164,189,.85);color:#0c0f18}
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
input:focus,select:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 4px rgba(230,193,105,.14)}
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
.note.bad{border-left-color:var(--bad);background:rgba(255,107,138,.10)}
.note.ok{border-left-color:var(--ok);background:rgba(61,220,151,.09)}
.dim{color:var(--dim)}.dim2{color:var(--dim2)}
.small{font-size:12.5px}
.sq{border-left:3px solid var(--vio)}
footer.foot{border-top:1px solid var(--line);margin-top:8px;padding:20px 16px;color:var(--dim2);font-size:12.5px}
footer.foot .inner{max-width:1160px;margin:0 auto;display:flex;gap:14px;
 justify-content:space-between;flex-wrap:wrap}
.sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;
 clip:rect(0 0 0 0);white-space:nowrap;border:0}
.tbar{background:rgba(255,194,75,.1);border-bottom:1px solid rgba(255,194,75,.35);
 color:#ffdf9b;font-size:12.5px;font-weight:600;text-align:center;padding:8px 12px}
/* M72 — discreet sponsor slots. In normal flow only: no fixed position, no
   overlay, no z-index. They read as a quiet card, never a pop-up. */
.slot{position:relative;background:linear-gradient(180deg,rgba(24,27,42,.68),rgba(16,18,30,.68));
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
.avatar{box-shadow:0 0 0 2px rgba(230,193,105,.22),0 12px 30px rgba(0,0,0,.5)}
.item{transition:transform .14s,border-color .14s,box-shadow .14s;cursor:pointer}
.item:hover{transform:translateY(-3px);border-color:var(--line2);
 box-shadow:0 12px 26px rgba(0,0,0,.45)}
.item:focus-visible{outline:2px solid var(--vio2);outline-offset:2px}
@media(max-width:640px){.slot{padding:14px 14px}.social a{padding:6px 11px}}

/* ------------------------------------------------------------------------ */
/* M75 — refinamiento visual. Bordes neon sutiles, tipografia nitida y una  */
/* composicion mas calmada. Solo CSS: no anade recursos ni scripts.          */
/* ------------------------------------------------------------------------ */
/* Header mas compacto y minimalista. */
.top .inner{padding:9px 16px;gap:12px}
.emblem{width:38px;height:38px}
.brand .nm{font-size:17px}
.brand .sb{font-size:10px;letter-spacing:2.1px}
nav.menu a{padding:7px 12px;font-size:12.5px}
header.top{box-shadow:0 1px 0 rgba(230,193,105,.10),0 12px 34px -22px rgba(0,0,0,.9)}
nav.menu a{transition:color .15s,background .15s,border-color .15s}
nav.menu a.on{box-shadow:0 0 18px -8px rgba(230,193,105,.6)}
.brand .nm{text-shadow:0 0 22px rgba(230,193,105,.16)}
/* Hero mas ajustado: menos aire, mas foco. */
.hero{padding:24px 8px 8px}
/* Tarjeta de perfil: borde neon sutil y profundidad premium. */
.pcard{padding:20px;border-radius:var(--r);border:1px solid var(--line2);
 background:linear-gradient(180deg,rgba(24,27,42,.72),rgba(14,16,26,.72));
 box-shadow:0 0 0 1px rgba(230,193,105,.07) inset,0 26px 60px -34px rgba(0,0,0,.95)}
.pname{letter-spacing:-.4px}
.avatar{box-shadow:0 0 0 2px rgba(230,193,105,.30),
 0 0 34px -12px rgba(230,193,105,.45),0 12px 30px rgba(0,0,0,.5)}
/* Paneles y metricas: borde definido, brillo contenido. */
.panel{box-shadow:var(--sh),0 0 0 1px rgba(230,193,105,.05) inset}
.stat,.gauge{border-color:var(--line2);box-shadow:0 0 0 1px rgba(255,255,255,.02) inset}
.stat .v{text-shadow:0 0 18px rgba(230,193,105,.26)}
.gauge .ring{box-shadow:0 0 20px -8px rgba(230,193,105,.55)}
/* Inventario: borde neon al pasar el cursor. */
.item:hover{border-color:var(--gold3);
 box-shadow:0 0 0 1px rgba(230,193,105,.22) inset,
 0 16px 34px -18px rgba(230,193,105,.35),0 14px 30px rgba(0,0,0,.5)}
/* Modales: borde neon y entrada suave. */
.modal .box{border-color:var(--gold3);
 box-shadow:0 0 0 1px rgba(230,193,105,.14) inset,
 0 0 60px -18px rgba(230,193,105,.5),var(--sh)}
.modal.on .box{animation:pop .16s ease-out}
@keyframes pop{from{transform:translateY(6px) scale(.985);opacity:.6}to{transform:none;opacity:1}}
/* Botones y foco: brillo contenido. */
.btn{box-shadow:0 10px 30px -12px rgba(230,193,105,.55)}
.btn.vio{box-shadow:0 10px 30px -12px rgba(139,107,255,.6)}
.field input:focus{box-shadow:0 0 0 4px rgba(230,193,105,.16),
 0 0 30px -14px rgba(230,193,105,.7)}
/* Slots de patrocinio: mas discretos aun, sin ganar protagonismo. */
.slot:hover{border-color:var(--line2)}
h2,.galhead h2{letter-spacing:.2px}
/* M76 — Adsterra unit: same normal-flow contract as the house slots. Only
   rendered when the operator opts in; otherwise the markup is absent entirely. */
.adslot{position:relative;background:linear-gradient(180deg,rgba(24,27,42,.68),rgba(16,18,30,.68));
 border:1px dashed var(--line2);border-radius:var(--r-sm);padding:16px 18px;margin:18px 0;
 display:grid;gap:6px;min-height:60px}
.adslot .slabel{position:absolute;top:-9px;left:14px;background:var(--bg2);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:9.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
/* M76 — result / status screen. A calm, high-contrast log: one row per fact,
   each with its icon, and a prominent status flag. */
.resultcard{position:relative;border:1px solid var(--line2);border-radius:var(--r);
 padding:24px 22px;background:linear-gradient(180deg,rgba(24,27,42,.72),rgba(14,16,26,.72));
 box-shadow:0 0 0 1px rgba(230,193,105,.08) inset,0 26px 60px -34px rgba(0,0,0,.95)}
.rflag{display:inline-block;font-size:11px;letter-spacing:1.6px;text-transform:uppercase;
 font-weight:800;padding:5px 12px;border-radius:999px;margin-bottom:12px}
.rflag.ok{color:#06170f;background:linear-gradient(92deg,#8ff0c4,var(--ok));
 box-shadow:0 0 24px -6px rgba(61,220,151,.7)}
.rflag.warn{color:#1a1406;background:linear-gradient(92deg,var(--gold2),var(--gold));
 box-shadow:0 0 20px -8px rgba(230,193,105,.7)}
.rhead{font-size:26px;margin:0 0 14px;letter-spacing:-.4px;font-weight:800}
.rows{display:grid;gap:10px;margin:16px 0 6px}
.rrow{display:grid;grid-template-columns:34px 1fr auto;align-items:center;gap:12px;
 background:var(--panel2);border:1px solid var(--line2);border-radius:var(--r-sm);
 padding:13px 15px}
.ric{display:grid;place-items:center;width:34px;height:34px;border-radius:50%;
 border:1px solid var(--line2);background:rgba(230,193,105,.10);color:var(--gold2)}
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
nav.menu a.on{border-color:rgba(95,240,220,.45);
 background:linear-gradient(180deg,rgba(95,240,220,.10),rgba(230,193,105,.06))}
.field input:focus{border-color:var(--neon);
 box-shadow:0 0 0 4px rgba(95,240,220,.16),0 0 30px -14px rgba(95,240,220,.7)}
.chip.on{color:var(--neon2);border-color:rgba(95,240,220,.5);
 background:rgba(95,240,220,.10)}
@media(prefers-reduced-motion:reduce){
 .modal.on .box{animation:none}
 .item{transition:none}
}
"""

_EMBLEM = (
    '<svg class="emblem" viewBox="0 0 64 64" role="img" aria-label="LIKES999 GALAXY">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#f7e2a6"/><stop offset=".55" stop-color="#e6c169"/>'
    '<stop offset="1" stop-color="#8b6bff"/></linearGradient></defs>'
    '<path d="M32 3l25 14.5v29L32 61 7 46.5v-29z" fill="none" stroke="url(#g)" '
    'stroke-width="2.5"/>'
    '<path d="M32 14l4.6 10.4L47 26l-7.6 7.3 1.8 10.7L32 39.4 22.8 44l1.8-10.7L17 26l10.4-1.6z" '
    'fill="url(#g)"/>'
    '<circle cx="32" cy="32" r="2.6" fill="#0b0e14"/></svg>'
)

#: Shown where it cannot be missed: no real dispatch happens in this build.
_TESTBAR = (
    '<div class="tbar" role="status"><strong>Modo de prueba:</strong> '
    "no se envian likes reales. No hay ningun proveedor autorizado.</div>"
)


#: Self-contained favicon: a gold shield on the dark theme, as an SVG data URI.
#: Inline so the page makes no request for it and nothing extra needs deploying.
_FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Crect width='64' height='64' rx='14' fill='%2305060b'/%3E"
    "%3Cpath d='M32 8l19 11v22L32 56 13 41V19z' fill='none' stroke='%23e6c169' "
    "stroke-width='3'/%3E%3Cpath d='M32 20l3.4 7.6L43 29l-5.6 5.4 1.3 7.9L32 38.6l-6.7 3.7 "
    "1.3-7.9L21 29l7.6-1.4z' fill='%23e6c169'/%3E%3C/svg%3E"
)


def _head(title: str, *, body_attrs: str = "", description: str = "") -> str:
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
        '<meta name="theme-color" content="#05060b">'
        # Self-contained favicon: an inline SVG data URI. No request, no file to
        # deploy, and it removes the "/favicon.ico 404" noise on every page load.
        f'<link rel="icon" href="{_FAVICON}">'
        f"{desc}"
        # Build marker: the version and deployed commit, in the markup itself.
        # "The new design is not showing" is otherwise diagnosed by eyeballing
        # HTML; this makes it a one-glance check (`curl -s /galaxy | grep build`)
        # and distinguishes a stale container from a browser cache. A short SHA
        # names public history, never a credential.
        f'<meta name="likes999-build" content="{esc(settings.version)}+{esc(settings.revision)}">'
        f"<title>{esc(title)}</title><style>{_STYLE}</style></head>"
        f"<body{body_attrs}>"
    )


def _header(*, active: str, right: str = "") -> str:
    def nav(href: str, label: str, key: str) -> str:
        cls = "on" if key == active else ""
        return f'<a class="{cls}" href="{href}">{esc(label)}</a>'

    return (
        '<header class="top"><div class="inner">'
        '<div class="brand">' + _EMBLEM
        + '<div class="bt"><span class="nm">LIKES <i>999</i> GALAXY</span>'
        '<span class="sb">Galaxy Premium</span></div></div>'
        '<nav class="menu" aria-label="Navegacion principal">'
        + nav("/galaxy", "Consola UID", "galaxy")
        + nav("/planes", "Planes", "planes")
        + nav("/galaxy#likes", "Enviar likes", "likes")
        + nav("/vendedores", "Vendedores", "vendedores")
        + nav("/privacidad", "Privacidad", "privacidad")
        + "</nav>" + right + "</div></header>" + _TESTBAR
    )


def _footer() -> str:
    return (
        '<footer class="foot">'
        + social_bar_html()
        + '<div class="inner">'
        "<span>LIKES999 GALAXY — consola de UID y panel de vendedores.</span>"
        '<span><a href="/portal">Portal</a> · <a href="/consulta">Consulta</a> · '
        '<a href="/privacidad">Privacidad</a></span>'
        "</div></footer>"
    )


# --------------------------------------------------------------------------- #
# The one inline script. Authorised by the CSP nonce.
# --------------------------------------------------------------------------- #
_SCRIPT = r"""
(function(){
 "use strict";
 var $=function(id){return document.getElementById(id);};
 var form=$("uidform"), input=$("uid"), btn=$("go"), msg=$("msg"),
     load=$("load"), result=$("result");
 var MODE=document.body.dataset.source;   /* sample | real */
 var lastQuery=null;

 function el(tag,cls,txt){var n=document.createElement(tag);
   if(cls)n.className=cls; if(txt!=null)n.textContent=txt; return n;}
 function clear(n){while(n.firstChild)n.removeChild(n.firstChild);}
 function show(n,on){if(n)n.classList.toggle("on",!!on);}
 function setMsg(text,kind){clear(msg); if(!text){msg.style.display="none";return;}
   msg.className="banner "+(kind||""); msg.textContent=text; msg.style.display="block";}

 var REGION_LABEL={
   confirmada:["Region confirmada","badge ok"],
   declarada:["Region indicada","badge warn"],
   ambigua:["Region ambigua","badge warn"],
   desconocida:["Region desconocida","badge bad"]};
 function regionBadge(st,region){
   var spec=REGION_LABEL[st]||REGION_LABEL.desconocida;
   var b=el("span",spec[1]);
   b.textContent=(st==="confirmada"&&region)?(spec[0]+": "+region):spec[0];
   return b;
 }
 /* A rank badge shows the raw game code. "oculto" is a real answer: the player
    hides that rank, so we say so instead of printing a rank they concealed. */
 function rankBadge(prefix,value){
   if(value==null||value==="") return el("span","badge info",prefix+": no disponible");
   if(value==="oculto") return el("span","badge warn",prefix+": oculto");
   return el("span","badge info",prefix+": "+String(value));
 }
 function rarityClass(r){
   var up=String(r||"").toUpperCase();
   var known={"BLUE":1,"PURPLE":1,"GOLD":1,"RED":1,"ORANGE":1,"GRAY":1};
   return known[up]?up:"DEFAULT";
 }

 function busy(on){show(load,on); btn.disabled=on; input.disabled=on;
   if(on){clear(result); setMsg("",null);}}

 function nameOf(list,slot){for(var i=0;i<list.length;i++){if(list[i].slot===slot)return list[i];}
   return null;}
 function avatarUrl(eq){var a=nameOf(eq||[],"avatar");return a&&a.image_url?a.image_url:null;}

 function gauge(label,value,pct){
   var g=el("div","gauge");
   var r=el("div","ring"); r.style.setProperty("--p",String(pct));
   r.appendChild(el("b",null,value));
   g.appendChild(r);
   var box=el("div"); box.appendChild(el("div","k",label));
   box.appendChild(el("div","v",value)); g.appendChild(box);
   return g;
 }

 function provenance(resp){
   var s=el("span","dim2 small");
   var when=resp.consulted_at?new Date(resp.consulted_at):null;
   var t=(when&&!isNaN(when.getTime()))?when.toLocaleString():"fecha no disponible";
   s.textContent="UID consultado: "+t; return s;
 }

 function playerCard(resp){
   var card=el("div","pcard");
   var src=avatarUrl(resp.equipped);
   if(src){var img=el("img","avatar"); img.alt=""; img.loading="lazy"; img.src=src;
     img.addEventListener("error",function(){img.replaceWith(el("div","avatar ph","Sin imagen"));});
     card.appendChild(img);}
   else{card.appendChild(el("div","avatar ph","Sin imagen"));}
   var pid=el("div");
   pid.appendChild(el("h2","pname",resp.nickname||("Jugador "+String(resp.uid))));
   var ur=el("div","uidrow"); ur.appendChild(el("span","uid","UID "+String(resp.uid)));
   var cp=el("button","btn sec sm","Copiar"); cp.type="button";
   cp.addEventListener("click",function(){
     var done=function(){cp.textContent="Copiado";setTimeout(function(){cp.textContent="Copiar";},1400);};
     if(navigator.clipboard&&navigator.clipboard.writeText){
       navigator.clipboard.writeText(String(resp.uid)).then(done,function(){cp.textContent="No disponible";});
     } else cp.textContent="No disponible";
   });
   ur.appendChild(cp); pid.appendChild(ur);
   var badges=el("div","badges");
   badges.appendChild(regionBadge(resp.region_status,resp.region));
   var rk=resp.ranks||{};
   if(rk.br!=null) badges.appendChild(rankBadge("BR",rk.br));
   if(rk.cs!=null) badges.appendChild(rankBadge("CS",rk.cs));
   if(MODE!=="real") badges.appendChild(el("span","badge warn","Datos de demostracion"));
   if(resp.data_status) badges.appendChild(el("span","badge info","Datos: "+resp.data_status));
   pid.appendChild(badges);
   if(resp.region_note) pid.appendChild(el("p","dim2 small",resp.region_note));
   card.appendChild(pid);
   return card;
 }

 function gauges(resp){
   var wrap=el("div","gauges");
   var total=resp.sections?Object.keys(resp.sections).length:0;
   var answered=0;
   if(resp.sections){for(var k in resp.sections){if(resp.sections[k]&&resp.sections[k]!=="no_disponible"
     &&resp.sections[k]!=="no_consultado")answered++;}}
   var secPct=total?Math.round(answered*100/total):0;
   wrap.appendChild(gauge("Secciones con dato",answered+" / "+total,secPct));
   var eq=(resp.equipped||[]).length;
   wrap.appendChild(gauge("Objetos equipados",String(eq),Math.min(100,eq*10)));
   var regPct=resp.region_status==="confirmada"?100:(resp.region_status==="declarada"?60:20);
   wrap.appendChild(gauge("Fiabilidad de region",resp.region_status||"desconocida",regPct));
   return wrap;
 }

 function stats(resp){
   var s=el("div","stats");
   function card(k,v){var c=el("div","stat");c.appendChild(el("div","k",k));
     var val=el("div","v"+(v==null?" na":"")); val.textContent=(v==null?"no disponible":String(v));
     c.appendChild(val); return c;}
   s.appendChild(card("Nivel",resp.level));
   s.appendChild(card("Likes",resp.likes));
   var rk2=resp.ranks||{};
   s.appendChild(card("Rango BR",rk2.br));
   s.appendChild(card("Rango CS",rk2.cs));
   s.appendChild(card("Region",resp.region));
   s.appendChild(card("Objetos",(resp.equipped||[]).length));
   return s;
 }

 function closeModal(){var m=$("modal"); m.classList.remove("on");}
 function openModal(item){
   var modal=$("modal"), body=$("modalbody"); clear(body);
   var h=el("h2",null,item.name||("Objeto "+String(item.item_id)));
   h.style.margin="0 0 4px"; body.appendChild(h);
   var b=el("span","badge "+rarityClass(item.rarity),item.rarity||"sin rareza");
   body.appendChild(b);
   var kv=el("div","kv");
   function row(k,v){kv.appendChild(el("div","k",k));
     var d=el("div","v"); d.textContent=(v==null?"no disponible":String(v)); kv.appendChild(d);}
   row("Slot",item.slot); row("ID de objeto",item.item_id); row("Categoria",item.category);
   row("Rareza",item.rarity); row("En catalogo",item.catalog_known?"si":"no");
   body.appendChild(kv);
   var close=el("button","btn sec","Cerrar"); close.type="button"; close.style.marginTop="16px";
   close.addEventListener("click",closeModal);
   body.appendChild(close); modal.classList.add("on");
   close.focus();   /* move focus into the dialog so keyboard users are not lost */
 }
 /* Close on Escape and on a backdrop click: expected behaviour of a dialog, and
    it keeps the modal from feeling like a trap. */
 $("modal").addEventListener("click",function(ev){
   if(ev.target===$("modal")) closeModal();
 });
 document.addEventListener("keydown",function(ev){
   if(ev.key==="Escape") closeModal();
 });

 function gallery(resp){
   var eq=resp.equipped||[];
   var panel=el("div","panel");
   var head=el("div","galhead");
   head.appendChild(el("h2",null,"Equipamiento"));
   head.appendChild(el("span","dim2 small",eq.length+" objetos"));
   panel.appendChild(head);
   if(!eq.length){panel.appendChild(el("div","empty","No hay equipamiento en los datos devueltos."));return panel;}
   var chips=el("div","chips"); var items=el("div","items");
   var slots={}; eq.forEach(function(it){slots[it.slot]=1;});
   var all=el("button","chip on","Todos"); all.type="button"; chips.appendChild(all);
   function render(slot){
     clear(items);
     eq.forEach(function(it){
       if(slot!=="__all"&&it.slot!==slot)return;
       var b=el("div","item");
       /* The box opens a detail modal on click. Make it reachable and operable
          from the keyboard too (Tab + Enter/Space), not just the mouse. */
       b.tabIndex=0; b.setAttribute("role","button");
       b.setAttribute("aria-label","Ver detalle de "+(it.name||("objeto "+String(it.item_id))));
       b.appendChild(el("span","rar "+rarityClass(it.rarity),String(it.rarity||"")));
       var th=el("div","thumb");
       if(it.image_url){var im=el("img"); im.alt=""; im.loading="lazy"; im.src=it.image_url;
         im.addEventListener("error",function(){th.innerHTML="";th.appendChild(el("div","ph","Sin imagen"));});
         th.appendChild(im);}
       else th.appendChild(el("div","ph","Sin imagen"));
       b.appendChild(th);
       b.appendChild(el("div","nm",it.name||("Objeto "+String(it.item_id))));
       b.appendChild(el("div","sl",String(it.slot||"")));
       b.addEventListener("click",function(){openModal(it);});
       b.addEventListener("keydown",function(ev){
         if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();openModal(it);}
       });
       items.appendChild(b);
     });
     if(!items.firstChild) items.appendChild(el("div","empty","Sin objetos en este slot."));
   }
   all.addEventListener("click",function(){
     Array.prototype.forEach.call(chips.querySelectorAll(".chip"),function(c){c.classList.remove("on");});
     all.classList.add("on"); render("__all");
   });
   Object.keys(slots).forEach(function(sl){
     var c=el("button","chip",sl); c.type="button";
     c.addEventListener("click",function(){
       Array.prototype.forEach.call(chips.querySelectorAll(".chip"),function(x){x.classList.remove("on");});
       c.classList.add("on"); render(sl);
     });
     chips.appendChild(c);
   });
   panel.appendChild(chips); panel.appendChild(items); render("__all");
   return panel;
 }

 function renderResponse(resp){
   clear(result);
   if(resp.error_code&&!resp.found&&resp.detail){
     if(resp.error_code==="uid_invalido"||resp.error_code==="solicitud_invalida"){
       setMsg(resp.detail,"bad"); return;
     }
   }
   if(MODE!=="real"){
     var w=el("div","banner warn");
     w.appendChild(el("strong",null,"Datos de demostracion. "));
     w.appendChild(document.createTextNode("La fuente activa devuelve datos de ejemplo, no el "+
       "perfil real de este UID. Sirve para comprobar la presentacion."));
     result.appendChild(w);
   }
   if(resp.region_status==="ambigua"){
     var b=el("div","banner warn");
     b.appendChild(el("strong",null,"Region ambigua. "));
     b.appendChild(document.createTextNode((resp.region_note||"El cluster agrupa varias regiones.")+
       ((resp.candidate_regions&&resp.candidate_regions.length)?
        (" Posibles: "+resp.candidate_regions.join(", ")+"."):"")));
     result.appendChild(b);
   }
   if(!resp.found){
     var e=el("div","empty");
     e.appendChild(el("h3",null,"Perfil no encontrado"));
     e.appendChild(el("p","dim small",resp.detail||"No hay datos para este UID."));
     result.appendChild(e); return;
   }
   var panel=el("div","panel");
   panel.appendChild(playerCard(resp));
   panel.appendChild(gauges(resp));
   panel.appendChild(stats(resp));
   result.appendChild(panel);
   result.appendChild(gallery(resp));
   var pv=el("div","panel sq");
   var hh=el("div","galhead"); hh.appendChild(el("h2",null,"Procedencia"));
   pv.appendChild(hh); pv.appendChild(provenance(resp));
   result.appendChild(pv);
 }

 function fetchProfile(uid,region){
   lastQuery={uid:uid,region:region||""};
   busy(true);
   var body={uid:uid}; if(region)body.region=region;
   fetch("/api/public/scan",{method:"POST",
     headers:{"Content-Type":"application/json","Accept":"application/json"},
     body:JSON.stringify(body)})
   .then(function(r){return r.json().then(function(j){return {ok:r.ok,status:r.status,json:j};})
     .catch(function(){return {ok:r.ok,status:r.status,json:{}};});})
   .then(function(res){
     busy(false);
     if(!res.ok){
       var d=res.json&&res.json.detail;
       setMsg(typeof d==="string"?d:"El servicio no esta disponible ahora mismo.","bad");return;
     }
     renderResponse(res.json||{});
   }).catch(function(){busy(false);setMsg("No se pudo completar la consulta.","bad");});
 }

 form.addEventListener("submit",function(ev){
   ev.preventDefault();
   var uid=(input.value||"").trim();
   if(!/^[0-9]{5,20}$/.test(uid)){setMsg("Introduce un UID numerico valido (solo digitos).","bad");return;}
   fetchProfile(uid,"");
 });
 var sample=$("sample"); if(sample){sample.addEventListener("click",function(){
   input.value="100000001"; fetchProfile("100000001","");});}
})();
"""


def _availability(source_key: str, is_real: bool) -> str:
    if is_real:
        return '<span class="pill ok"><span class="dot"></span>Perfiles: fuente real</span>'
    return (
        '<span class="pill warn"><span class="dot"></span>Perfiles: datos de demostracion</span>'
    )


def _gx_tile(href: str, title: str, sub: str, icon: str) -> str:
    return (
        f'<a class="gxlink" href="{esc(href)}">'
        f'<span class="gxi" aria-hidden="true">{icon}</span>'
        f'<span><span class="gxlt">{esc(title)}</span>'
        f'<span class="gxls">{esc(sub)}</span></span></a>'
    )


def _galaxy_center(*, is_real: bool, provider_available: bool) -> str:
    """The "Centro Galaxy" dashboard block (M76).

    Mirrors the mock's layout — a head, a three-cell stat strip and a grid of
    shortcuts — but every figure is a fact the backend actually knows. The mock
    advertises counts ("5.830 usuarios", "49.921 likes hoy") that this deployment
    has no source for, and inventing them here would present fabricated numbers
    as platform activity, which is the very thing this project refuses to do.
    """
    source_v = ("Real" if is_real else "Demo")
    gate_v = ("Activo" if provider_available else "Deshabilitado")
    gate_cls = "neon" if provider_available else ""
    return (
        '<section class="gxcard" aria-label="Centro Galaxy">'
        '<div class="gxhead"><span class="gxav" aria-hidden="true">'
        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#e6c169" '
        'stroke-width="2" stroke-linejoin="round"><path d="M12 2l3 6 6 1-4.5 4.2L18 20l-6-3.2L6 20l1.5-6.8L3 9l6-1z"/></svg>'
        "</span><div><div class=\"gxt\">Tu centro Galaxy</div>"
        '<div class="gxs">Todo en un solo lugar</div></div></div>'
        '<div class="gxstats">'
        f'<div class="gxstat"><span class="k">Fuente</span><span class="v gold">{esc(source_v)}</span></div>'
        f'<div class="gxstat"><span class="k">Envio real</span><span class="v {gate_cls}">{esc(gate_v)}</span></div>'
        '<div class="gxstat"><span class="k">Cooldown</span><span class="v">24 h</span></div>'
        "</div>"
        '<div class="gxgrid">'
        + _gx_tile("/consulta", "Consultar UID", "Ver perfil de jugador",
                   '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#5ff0dc" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.2-3.2"/></svg>')
        + _gx_tile("/galaxy#enviar", "Enviar likes", "Apoya a tu equipo",
                   '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#5ff0dc" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M12 20s-7-4.6-7-9a4 4 0 017-2.6A4 4 0 0119 11c0 4.4-7 9-7 9z"/></svg>')
        + _gx_tile("/vendedores", "Revendedores", "Tus API Keys y cuota",
                   '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#e6c169" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M3 7h18v10H3z"/><path d="M3 11h18"/></svg>')
        + _gx_tile("/planes", "Planes VIP", "Starter, Pro y Elite",
                   '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#e6c169" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M3 8l4 3 5-7 5 7 4-3-2 11H5z"/></svg>')
        + "</div></section>"
    )


def portal_page(
    *,
    nonce: str,
    allowed_regions: list[str],
    source_key: str,
    is_real_source: bool,
    provider_available: bool,
    message: str = "",
    message_kind: str = "",
    last_token: str = "",
    last_uid: str = "",
    last_region: str = "",
    last_status: str = "",
    last_likes_added: int | None = None,
) -> str:
    """Render the premium public UID console (``/galaxy``)."""
    region_opts = "".join(
        f'<option value="{esc(r)}">{esc(r)}</option>' for r in allowed_regions
    )
    mode = "real" if is_real_source else "sample"

    notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    tracking = ""
    if last_token:
        added = "no disponible" if last_likes_added is None else str(last_likes_added)
        tracking = (
            '<div class="panel" id="likes"><div class="galhead"><h2>Solicitud registrada</h2>'
            '<span class="badge warn">Sin confirmar</span></div>'
            '<div class="token"><div class="dim2 small">Token de seguimiento</div>'
            f'<div class="mono">{esc(last_token)}</div></div>'
            '<p class="dim small">Guardalo: no volvera a mostrarse y es la unica forma de '
            "consultar o retirar la solicitud.</p>"
            '<table style="margin-top:10px">'
            f"<tr><th>UID</th><td class='mono'>{esc(last_uid)}</td></tr>"
            f"<tr><th>Region</th><td>{esc(last_region) or 'sin region'}</td></tr>"
            f"<tr><th>Estado</th><td><span class='badge {esc(last_status)}'>"
            f"{esc(last_status)}</span></td></tr>"
            f"<tr><th>Cantidad confirmada</th><td>{esc(added)}</td></tr></table>"
            "<p class='dim2 small'>Un estado de exito del proveedor no es prueba de entrega: "
            "solo un contador antes/despues verificado confirmaria likes reales.</p></div>"
        )

    if provider_available:
        likes_gate = (
            '<div class="note ok">Hay un proveedor autorizado y operativo. '
            "Puedes registrar tu solicitud.</div>"
        )
    else:
        likes_gate = (
            '<div class="note bad"><strong>Envio real deshabilitado.</strong> No hay ningun '
            "proveedor autorizado, asi que no se enviara ningun like. Puedes registrar la "
            "solicitud en modo de prueba para validar el flujo, el cooldown de 24 h y la "
            "cuota de tu licencia.</div>"
        )

    return (
        _head(
            "LIKES999 GALAXY — Consola UID",
            body_attrs=f' data-source="{esc(mode)}"',
            description=(
                "Consulta publica de perfil de Free Fire por UID: nombre, nivel, "
                "rango, region y equipamiento. Sin registro y sin contrasena."
            ),
        )
        + _header(active="galaxy", right=_availability(source_key, is_real_source))
        + '<div class="wrap">'
        # M72: a single quiet sponsor slot above the fold — in normal flow, so it
        # never covers the search box and never opens by itself.
        + slot_html("top")
        + ad_unit_html(nonce=nonce)
        + '<section class="hero">'
        '<div class="kicker">UID Intelligence · LATAM</div>'
        '<h1 class="title">DESCUBRE <em>EL PERFIL</em></h1>'
        '<p class="sub">Introduce el UID publico de Free Fire y explora la vista previa del '
        "jugador: nombre, nivel, rango, region y equipamiento. Sin registro y sin contrasena.</p>"
        '<form id="uidform" class="searchbar" autocomplete="off">'
        '<label class="sr" for="uid">UID del jugador</label>'
        '<div class="field">'
        '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="#9aa4bd" stroke-width="2" '
        'aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.2-3.2"/></svg>'
        '<input id="uid" name="uid" type="text" inputmode="numeric" pattern="[0-9]*" '
        'maxlength="20" placeholder="ID del jugador" aria-label="UID del jugador">'
        "</div>"
        '<button id="go" class="btn" type="submit">Consultar perfil</button>'
        "</form>"
        '<div class="autoreg"><span class="tag">Region automatica</span>'
        "<span>La region se detecta cuando hay evidencia. Nunca se inventa.</span></div>"
        '<p class="hint">Solo digitos. Ejemplo de demostracion: '
        '<strong id="sample">100000001</strong>.</p>'
        "</section>"
        + _galaxy_center(is_real=is_real_source, provider_available=provider_available)
        + '<div id="msg" class="banner" style="display:none" role="status" aria-live="polite"></div>'
        '<div id="load" class="load" aria-hidden="true"><div class="spin"></div>'
        '<div class="dim small">Consultando el perfil...</div>'
        '<div class="skel"></div><div class="skel" style="max-width:260px"></div></div>'
        '<div id="result"></div>'
        + notice
        + '<section class="panel" id="enviar">'
        '<div class="galhead"><h2>Enviar likes por UID</h2>'
        '<span class="badge warn">Cooldown 24 h por UID</span></div>'
        + likes_gate
        + '<p class="dim small">Registra la solicitud con tu UID y region. Se respeta el '
        "cooldown de 24 horas por UID y la cuota diaria de la licencia. Nunca pedimos tu "
        "contrasena.</p>"
        '<form method="post" action="/galaxy/solicitud">'
        '<div class="grid2">'
        '<div><label for="s_uid">UID de Free Fire</label>'
        '<input id="s_uid" name="uid" inputmode="numeric" autocomplete="off" pattern="[0-9]*" '
        'required placeholder="Solo numeros"></div>'
        '<div><label for="s_region">Region</label>'
        '<select id="s_region" name="region" required>'
        '<option value="">Selecciona tu region</option>' + region_opts + "</select></div>"
        "</div>"
        '<label class="check"><input type="checkbox" name="consent" value="true" required>'
        "<span>Acepto que se guarde mi UID y mi region para registrar y mostrar el estado "
        "de esta solicitud. Puedo retirarla en cualquier momento con mi token.</span></label>"
        '<button class="btn vio" type="submit" style="margin-top:16px">Registrar solicitud</button>'
        "</form>"
        # honest explanation of the likes module (retired the old copy verbatim)
        '<p class="dim2 small" style="margin-top:14px">El modulo de despacho real esta '
        'separado por adaptador. Para activarlo hace falta un proveedor autorizado con '
        "documentacion publica, autorizacion registrada, regiones y limites confirmados y "
        "una forma de verificar el contador antes/despues. Mientras falte cualquiera de esos "
        "puntos, el sistema no envia likes y marca todo resultado sin contador verificado "
        "como no confirmado.</p>"
        "</section>"
        + tracking
        # M76: the second ad unit sits in the waiting/result area, below the
        # fold. In normal flow only — it never covers the form or the result.
        + ad_unit_html(nonce=nonce)
        + '<section class="panel sq"><div class="galhead"><h2>Fuente de datos</h2></div>'
        f'<p class="dim small">Fuente de perfiles activa: <strong>{esc(source_key)}</strong>. '
        + (
            "Devuelve datos de ejemplo, no perfiles reales."
            if not is_real_source
            else "Fuente real configurada."
        )
        + "</p></section>"
        + slot_html("mid")
        + '<section class="panel"><div class="galhead"><h2>Eres revendedor?</h2></div>'
        '<p class="dim small">Consulta el estado de tus API Keys, los dias restantes de tu '
        "licencia anual y tu saldo de cuota diario.</p>"
        '<a class="btn sec" href="/vendedores">Abrir panel de vendedores</a></section>'
        "</div>"
        '<div class="modal" id="modal" role="dialog" aria-modal="true" '
        'aria-label="Detalle del objeto"><div class="box" id="modalbody"></div></div>'
        + _footer()
        + f'<script nonce="{esc(nonce)}">{_SCRIPT}</script></body></html>'
    )


def submission_page(
    *,
    uid: str,
    region: str,
    status: str,
    likes_before: int | None,
    likes_after: int | None,
    likes_added: int | None,
    created_at: str,
    confirmed: bool,
    token: str = "",
    provider: str = "",
    rejection_reason: str = "",
    nickname: str = "",
    requests_today: int = 0,
    requests_limit: int = 0,
) -> str:
    """Result of a likes request submitted from the premium console.

    The screen is a status/log view: it states, field by field, what the system
    knows (nick, counter before/after, how many were added, the daily request
    tally). It never turns a provider's ``success: true`` into a confirmed
    delivery — only a measured ``before < after`` does that.
    """

    def _n(value: int | None) -> str:
        return str(value) if value is not None else "no disponible"

    def _icon(kind: str) -> str:
        if kind == "nick":
            return (
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" aria-hidden="true"><circle cx="12" cy="8" r="4"/>'
                '<path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg>'
            )
        if kind == "before":
            return (
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" aria-hidden="true"><path d="M12 5v14"/>'
                '<path d="M6 13l6 6 6-6"/></svg>'
            )
        if kind == "sent":
            return (
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" aria-hidden="true"><path d="M13 2L4 14h6l-1 8 9-12h-6z"/></svg>'
            )
        if kind == "after":
            return (
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" aria-hidden="true"><path d="M12 19V5"/>'
                '<path d="M6 11l6-6 6 6"/></svg>'
            )
        return (
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/>'
            '<path d="M12 7v5l3 3"/></svg>'
        )

    if status == "rechazada":
        headline = "Solicitud no aceptada"
        flag_cls = "warn"
        flag = "NO ACEPTADA"
        intro = (
            '<div class="note bad"><strong>Tu solicitud no fue aceptada.</strong> '
            f"{esc(rejection_reason or 'Intentalo de nuevo mas tarde.')}</div>"
        )
    elif confirmed:
        headline = "Envio confirmado"
        flag_cls = "ok"
        flag = "SUCCESSFUL SEND!"
        intro = (
            '<div class="note ok">Entrega confirmada con evidencia de contador '
            "antes/despues.</div>"
        )
    else:
        headline = "Solicitud registrada"
        flag_cls = "warn"
        flag = "SIN CONFIRMAR"
        intro = (
            '<div class="note">Sin confirmacion: no hay evidencia verificada de que se '
            "hayan anadido likes. Un estado de exito del proveedor no cuenta como prueba."
            "</div>"
        )

    sent_value = _n(likes_added)
    # A signed delta makes the change explicit, but only when a real amount was
    # measured. An unknown amount stays "no disponible" — never "+0".
    sent_badge = (
        f'+{likes_added}'
        if (likes_added is not None and likes_added > 0)
        else sent_value
    )

    def row(icon: str, label: str, value: str, *, value_cls: str = "") -> str:
        cls = f"rval {value_cls}".strip()
        return (
            '<div class="rrow">'
            f'<span class="ric">{_icon(icon)}</span>'
            f'<span class="rlabel">{esc(label)}</span>'
            f'<span class="{cls}">{value}</span>'
            "</div>"
        )

    nick_value = esc(nickname) if nickname else "no disponible"
    nick_row = row("nick", "NICK", nick_value, value_cls="" if nickname else "na")
    before_row = row(
        "before", "BEFORE", _n(likes_before), value_cls="" if likes_before is not None else "na"
    )
    sent_row = row(
        "sent", "SENT", sent_badge, value_cls="" if likes_added is not None else "na"
    )
    after_row = row(
        "after", "AFTER", _n(likes_after), value_cls="" if likes_after is not None else "na"
    )

    limit_txt = str(requests_limit) if requests_limit else "?"
    today_row = (
        '<div class="rrow">'
        f'<span class="ric">{_icon("clock")}</span>'
        '<span class="rlabel">REQUESTS TODAY</span>'
        f'<span class="rval">{requests_today}/{esc(limit_txt)}</span>'
        "</div>"
    )

    # A rejected request never mints a tracking token, so its page must not show
    # the empty "Token de seguimiento" block: that would imply a registration
    # that did not happen.
    tracking_block = ""
    if token:
        tracking_block = (
            '<div class="panel"><div class="galhead"><h2>Token de seguimiento</h2></div>'
            f'<div class="token mono">{esc(token)}</div>'
            '<p class="dim small">Guardalo ahora. No volvera a mostrarse.</p></div>'
        )

    return (
        _head(headline)
        + _header(active="likes")
        + '<div class="wrap">'
        + '<section class="resultcard">'
        + f'<div class="rflag {flag_cls}">{esc(flag)}</div>'
        + f'<h1 class="rhead">{esc(headline)}</h1>'
        + intro
        + '<div class="rows">'
        + nick_row
        + before_row
        + sent_row
        + after_row
        + today_row
        + "</div>"
        + '<div class="meta">'
        + f'<span>UID <b class="mono">{esc(uid)}</b></span>'
        + f'<span>Region <b>{esc(region) or "sin region"}</b></span>'
        + f'<span>Estado <b>{esc(status)}</b></span>'
        + f'<span>Proveedor <b>{esc(provider) or "ninguno"}</b></span>'
        + f'<span>Fecha <b>{esc(created_at) or "no disponible"}</b></span>'
        + "</div>"
        + "</section>"
        + tracking_block
        + '<div class="panel"><a class="btn sec" href="/galaxy">Volver a la consola</a> '
        '<a class="btn sec" href="/portal/consulta" style="margin-left:8px">Consultar estado</a>'
        "</div></div>"
        + _footer()
        + "</body></html>"
    )


# --------------------------------------------------------------------------- #
# Vendor / reseller panel (B2B)
# --------------------------------------------------------------------------- #
def vendors_login(message: str = "", message_kind: str = "") -> str:
    notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    return (
        _head("Panel de vendedores — LIKES999 GALAXY")
        + _header(active="vendedores")
        + '<div class="wrap" style="max-width:520px">'
        '<section class="hero" style="padding-top:18px">'
        '<div class="kicker">Panel B2B</div>'
        '<h1 class="title" style="font-size:34px">VENDEDORES</h1>'
        '<p class="sub">Accede con tu API Key para ver el estado de tu licencia anual y tu '
        "cuota diaria.</p></section>"
        + notice
        + '<div class="panel"><form method="post" action="/vendedores/login">'
        '<label for="api_key">API Key</label>'
        '<input id="api_key" name="api_key" type="password" autocomplete="off" required '
        'placeholder="k999_...">'
        '<button class="btn" type="submit" style="margin-top:16px">Entrar</button>'
        "</form>"
        '<p class="dim2 small" style="margin-top:12px">Tu clave se verifica con HMAC y se '
        "guarda solo como hash. No se muestra de nuevo ni se registra en la pagina.</p>"
        "</div></div>"
        + _footer()
        + "</body></html>"
    )


def _days_left(expires_at: str, now_iso: str) -> int | None:
    """Whole days between ``now_iso`` and ``expires_at`` (both ISO-8601). Never
    guesses: an unparseable or absent expiry returns ``None``."""
    if not expires_at:
        return None
    try:
        import datetime as _dt

        exp = _dt.datetime.fromisoformat(expires_at)
        now = _dt.datetime.fromisoformat(now_iso)
    except (TypeError, ValueError):
        return None
    if exp.tzinfo is None or now.tzinfo is None:
        return None
    return max(0, (exp - now).days)


def vendors_panel(
    *,
    nonce: str,
    csrf: str,
    license_view: dict,
    keys: list[dict],
    now_iso: str,
    message: str = "",
    message_kind: str = "",
    last_order: dict | None = None,
) -> str:
    """Render the reseller dashboard for the authenticated API client.

    Every number comes straight from :func:`app.licenses.license_view` and the
    client's own key rows. ``likes_reserved_today`` is labelled as *reserved*
    quota, never "likes delivered" — the simulated engine confirms nothing.
    """
    notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""

    status = str(license_view.get("status", ""))
    status_cls = {
        "active": "ok",
        "expired": "bad",
        "revoked": "bad",
        "suspended": "warn",
    }.get(status, "info")
    days_left = _days_left(str(license_view.get("expires_at", "")), now_iso)
    days_txt = "no disponible" if days_left is None else f"{days_left} dias"

    limit = int(license_view.get("daily_limit", 0) or 0)
    reserved = int(license_view.get("reserved_today", 0) or 0)
    remaining = int(license_view.get("remaining_today", 0) or 0)
    pct = int(round(reserved * 100 / limit)) if limit > 0 else 0
    pct = max(0, min(100, pct))

    key_rows = ""
    for k in keys:
        active = k.get("active")
        badge = (
            '<span class="badge ok">activa</span>'
            if active
            else '<span class="badge bad">inactiva</span>'
        )
        key_rows += (
            "<tr>"
            f"<td class='mono'>{esc(k.get('key_prefix', ''))}…</td>"
            f"<td>{badge}</td>"
            f"<td class='dim2 small'>{esc(k.get('last_used_at', '') or 'nunca')}</td>"
            "</tr>"
        )
    if not key_rows:
        key_rows = "<tr><td colspan='3' class='dim'>Sin claves registradas.</td></tr>"

    order_block = ""
    if last_order:
        order_block = (
            '<div class="note ' + ("ok" if last_order.get("accepted") else "bad") + '">'
            f"<strong>Solicitud {'registrada' if last_order.get('accepted') else 'no aceptada'}:</strong> "
            f"{esc(last_order.get('message', ''))}"
            + (
                f" <span class='dim2'>id de orden: {esc(last_order.get('order_id', ''))}</span>"
                if last_order.get("order_id")
                else ""
            )
            + '<div class="dim2 small" style="margin-top:6px">En modo simulado se reserva '
            "cuota; no se confirma ninguna entrega de likes.</div></div>"
        )

    return (
        _head("Panel de vendedores — LIKES999 GALAXY")
        + _header(active="vendedores")
        + '<div class="wrap">'
        '<section class="hero" style="text-align:left;padding:20px 4px 6px">'
        '<div class="kicker">Panel B2B</div>'
        f'<h1 class="title" style="font-size:38px">{esc(license_view.get("client_name", ""))}</h1>'
        f'<p class="sub" style="margin-left:0">Plan <strong>{esc(license_view.get("plan_tier", ""))}</strong> · '
        f"Licencia <span class='badge {status_cls}'>{esc(status)}</span></p></section>"
        + notice
        + order_block
        + '<div class="gauges">'
        + _gauge_html("Dias de licencia", days_txt, 100 if days_left is None else max(0, min(100, int(days_left * 100 / 365))))
        + _gauge_html("Cuota reservada hoy", f"{reserved} / {limit}", pct)
        + _gauge_html("Saldo restante hoy", str(remaining), 100 - pct)
        + "</div>"
        + '<div class="panel"><div class="galhead"><h2>Licencia anual (365 dias)</h2>'
        f'<span class="badge {status_cls}">{esc(status)}</span></div><table>'
        f"<tr><th>Plan</th><td>{esc(license_view.get('plan_tier', ''))}</td></tr>"
        f"<tr><th>Vence (UTC)</th><td class='mono'>{esc(license_view.get('expires_at', '') or 'sin vencimiento')}</td></tr>"
        f"<tr><th>Dias restantes</th><td>{esc(days_txt)}</td></tr>"
        f"<tr><th>Limite diario</th><td>{limit}</td></tr>"
        f"<tr><th>Cuota reservada hoy</th><td>{reserved}</td></tr>"
        f"<tr><th>Saldo restante hoy</th><td>{remaining}</td></tr>"
        f"<tr><th>Dia de cuota (UTC)</th><td class='mono'>{esc(license_view.get('quota_day', ''))}</td></tr>"
        "</table>"
        '<p class="dim2 small" style="margin-top:10px">La cuota se <strong>reserva</strong> al '
        "aceptar una orden. No es un recuento de likes entregados: el motor simulado no "
        "confirma ninguna entrega.</p></div>"
        + '<div class="panel"><div class="galhead"><h2>Mis API Keys</h2></div><table>'
        "<tr><th>Prefijo</th><th>Estado</th><th>Ultimo uso</th></tr>" + key_rows + "</table></div>"
        + '<div class="panel"><div class="galhead"><h2>Registrar solicitud de likes</h2>'
        '<span class="badge warn">Cooldown 24 h</span></div>'
        '<p class="dim small">Valida el UID y la region, respeta el cooldown de 24 h por UID '
        "y reserva cuota de tu licencia. En modo simulado no se envia ningun like.</p>"
        '<form method="post" action="/vendedores/orden">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="grid2">'
        '<div><label for="v_uid">UID</label><input id="v_uid" name="uid" inputmode="numeric" '
        'pattern="[0-9]*" required placeholder="Solo numeros"></div>'
        "<div><label for=\"v_region\">Region</label><input id=\"v_region\" name=\"region\" "
        'required maxlength="8" placeholder="BR, SAC, US, NA"></div>'
        "</div>"
        '<label for="v_amount">Cantidad</label>'
        '<input id="v_amount" name="amount" type="number" min="1" max="1000" value="10">'
        '<button class="btn vio" type="submit" style="margin-top:16px">Registrar orden</button>'
        "</form></div>"
        '<div class="panel"><form method="post" action="/vendedores/logout">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<button class="btn sec" type="submit">Cerrar sesion</button></form></div>'
        "</div>"
        + _footer()
        + "</body></html>"
    )


def _gauge_html(label: str, value: str, pct: int) -> str:
    pct = max(0, min(100, int(pct)))
    return (
        '<div class="gauge"><div class="ring" style="--p:' + str(pct) + '">'
        f'<b>{esc(value)}</b></div><div><div class="k">{esc(label)}</div>'
        f'<div class="v">{esc(value)}</div></div></div>'
    )


__all__ = [
    "portal_page",
    "submission_page",
    "vendors_login",
    "vendors_panel",
]
