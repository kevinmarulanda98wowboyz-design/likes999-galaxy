"""Build the isolated GRIID Noir production asset library.

The source pack contains art-direction boards, not production files. This
script turns that direction into original, named SVG assets with transparent
backgrounds where appropriate. It never crops the source boards.

Run from the repository root:
    python backend/scripts/build_noir_assets.py
"""

from __future__ import annotations

import csv
import html
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "static" / "design" / "noir"
GOLD = "#D5A638"
GOLD_LIGHT = "#F0CE78"
PURPLE = "#9B70E8"
BLUE = "#42A5F5"
GREEN = "#38B98A"
RED = "#E66A72"
SILVER = "#B9C0CC"
TEXT = "#F4F5F7"
BG = "#090A0D"
SURFACE = "#191A1E"
ELEVATED = "#202127"

MANIFEST: list[dict[str, str]] = []


def _write(rel: str, text: str, *, kind: str, dims: str, usage: str) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")
    MANIFEST.append(
        {
            "path": rel,
            "kind": kind,
            "format": "SVG",
            "dimensions": dims,
            "screen_usage": usage,
            "source": "original vector built for GRIID Noir v1 from the reference boards",
            "status": "production",
        }
    )


def svg(
    w: int,
    h: int,
    body: str,
    *,
    defs: str = "",
    title: str = "",
    viewbox: str | None = None,
    bg: str | None = None,
) -> str:
    vb = viewbox or f"0 0 {w} {h}"
    background = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="{vb}" role="img" aria-labelledby="t">'
        f'<title id="t">{html.escape(title)}</title>'
        f"<defs>{defs}</defs>{background}{body}</svg>"
    )


def lg(gid: str, c1: str, c2: str, x1: str = "0", y1: str = "0", x2: str = "1", y2: str = "1") -> str:
    return (
        f'<linearGradient id="{gid}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
        f'<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/>'
        "</linearGradient>"
    )


def rg(gid: str, color: str, opacity: str = ".55") -> str:
    return (
        f'<radialGradient id="{gid}" cx="50%" cy="45%" r="65%">'
        f'<stop offset="0" stop-color="{color}" stop-opacity="{opacity}"/>'
        f'<stop offset="1" stop-color="{color}" stop-opacity="0"/>'
        "</radialGradient>"
    )


def glow(gid: str = "glow", color: str = GOLD, std: str = "9") -> str:
    return (
        f'<filter id="{gid}" x="-60%" y="-60%" width="220%" height="220%">'
        f'<feGaussianBlur stdDeviation="{std}" result="b"/>'
        '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>'
        "</filter>"
    )


def star_path(cx: float, cy: float, r: float) -> str:
    import math

    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        radius = r if i % 2 == 0 else r * 0.44
        points.append(f"{cx + radius * math.cos(angle):.2f},{cy + radius * math.sin(angle):.2f}")
    return "M" + " L".join(points) + " Z"


def icon_group(name: str, x: float, y: float, size: float, color: str = GOLD) -> str:
    d = ICONS.get(name, ICONS["star"])
    scale = size / 24
    return (
        f'<g transform="translate({x} {y}) scale({scale})" fill="none" '
        f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round">{d}</g>'
    )


ICONS: dict[str, str] = {
    "home": '<path d="M3 10.5 12 3l9 7.5V21H3V10.5Z"/><path d="M9 21v-7h6v7"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    "compass": '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2.2 5.3-5.3 2.2 2.2-5.3 5.3-2.2Z"/>',
    "users": '<path d="M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z"/><path d="M2 20a7 7 0 0 1 14 0"/><path d="M17 11a3 3 0 1 0 0-6"/><path d="M17 20a6 6 0 0 0-2-4.5"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "coins": '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
    "bell": '<path d="M18 9a6 6 0 1 0-12 0c0 5-2 6-2 6h16s-2-1-2-6"/><path d="M13.7 20a2 2 0 0 1-3.4 0"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2 2 2 0 1 1-4 0 1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 2.6 15a2 2 0 1 1 0-4 1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 9.5 4.1a2 2 0 1 1 4 0A1.7 1.7 0 0 0 16.4 5.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21.4 11a2 2 0 1 1 0 4Z"/>',
    "shield": '<path d="M12 3l7 3v5.5c0 4.3-3 8-7 9.5-4-1.5-7-5.2-7-9.5V6l7-3Z"/>',
    "star": '<path d="M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9L12 3Z"/>',
    "crown": '<path d="M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8Z"/><path d="M5 19h14"/>',
    "trophy": '<path d="M8 4h8v5a4 4 0 0 1-8 0V4Z"/><path d="M8 6H4v2a4 4 0 0 0 4 4M16 6h4v2a4 4 0 0 1-4 4"/><path d="M12 13v5M8 21h8"/>',
    "gift": '<path d="M4 10h16v10H4V10Z"/><path d="M2 7h20v4H2V7ZM12 7v13"/><path d="M12 7c-4 0-5-5-2-5 2 0 2 3 2 5Zm0 0c4 0 5-5 2-5-2 0-2 3-2 5Z"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "device": '<rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M10 5h4M11 18.5h2"/>',
    "tools": '<path d="M4 20l5-5M14.5 4.5a5 5 0 0 0 5 5L10 19H5v-5L14.5 4.5Z"/><path d="M16 3l5 5"/>',
    "spark": '<path d="M12 2l2.2 6.8L21 11l-6.8 2.2L12 20l-2.2-6.8L3 11l6.8-2.2L12 2Z"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.2a2.5 2.5 0 1 1 3.6 2.2c-.8.5-1.2 1-1.2 1.9M12 17h.01"/>',
    "key": '<circle cx="8" cy="12" r="4"/><path d="M12 12h9M17 12v4M20 12v3"/>',
    "cart": '<path d="M4 5h2l2.2 10.5h9.6L20 8H7"/><circle cx="9.5" cy="19" r="1.2"/><circle cx="17.5" cy="19" r="1.2"/>',
    "lock": '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    "doc": '<path d="M6 3h8l4 4v14H6V3Z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "check": '<path d="m5 12 4 4L19 6"/>',
    "heart": '<path d="M20.8 5.7a5 5 0 0 0-7.1 0L12 7.4l-1.7-1.7a5 5 0 0 0-7.1 7.1L12 21l8.8-8.2a5 5 0 0 0 0-7.1Z"/>',
    "comment": '<path d="M21 12a8 8 0 0 1-8 8H6l-4 2 1.5-5A8 8 0 1 1 21 12Z"/>',
    "share": '<circle cx="18" cy="5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="19" r="2.5"/><path d="m8.3 10.8 7.4-4.3M8.3 13.2l7.4 4.3"/>',
    "bookmark": '<path d="M6 3h12v18l-6-4-6 4V3Z"/>',
    "play": '<path d="M8 5l11 7-11 7V5Z" fill="currentColor" stroke="none"/>',
    "pause": '<path d="M7 5h3v14H7zM14 5h3v14h-3z" fill="currentColor" stroke="none"/>',
    "volume": '<path d="M4 10v4h4l5 4V6l-5 4H4Z"/><path d="M16 9a4 4 0 0 1 0 6M19 6a8 8 0 0 1 0 12"/>',
    "upload": '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 15v5h16v-5"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9" r="1.5"/><path d="m4 17 5-5 4 4 2-2 5 4"/>',
    "clip": '<rect x="4" y="5" width="16" height="14" rx="2"/><path d="m10 9 5 3-5 3V9Z" fill="currentColor" stroke="none"/>',
    "fire": '<path d="M12 22c4 0 7-3 7-7 0-5-4-7-4-12-3 2-4 5-4 8-1-1-2-3-2-5-2 2-4 5-4 9 0 4 3 7 7 7Z"/>',
    "bolt": '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z"/>',
    "gem": '<path d="M12 2 21 9l-9 13L3 9l9-7Z"/><path d="M3 9h18M12 2v20M8 9l4 13 4-13"/>',
    "chart": '<path d="M4 20V9m5 11V4m5 16v-7m5 7V7"/>',
    "chevron": '<path d="m9 5 7 7-7 7"/>',
    "close": '<path d="M5 5l14 14M19 5 5 19"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "eye": '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/>',
    "logout": '<path d="M10 4H4v16h6M14 8l4 4-4 4M8 12h10"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
}


def build_brand() -> None:
    mark = (
        '<path d="M128 18l86 48v92l-86 48-86-48V66l86-48Z" fill="url(#g1)" '
        'stroke="#F0CE78" stroke-width="2"/>'
        '<path d="M128 48l60 34v64l-60 34-60-34V82l60-34Z" fill="#090A0D" opacity=".82"/>'
        '<path d="M128 70c-38 0-68 26-68 58s30 58 68 58c31 0 56-15 65-39h-65v-22h88v13'
        'c-7 42-43 70-88 70-50 0-90-36-90-80s40-80 90-80c31 0 59 13 78 35l-18 18'
        'c-15-17-36-27-60-27Z" fill="#090A0D" stroke="#F0CE78" stroke-width="2"/>'
        '<path d="M128 84c-30 0-54 20-54 44s24 44 54 44c22 0 40-10 49-26h-49v-20h64v10'
        'c-7 32-32 52-64 52-39 0-70-28-70-60s31-60 70-60c23 0 44 9 59 25l-14 14'
        'c-11-11-27-17-45-17Z" fill="url(#g2)"/>'
    )
    crown = (
        '<path d="M84 46l18 12 26-28 26 28 18-12-9 34H93l-9-34Z" fill="url(#g2)" '
        'stroke="#F0CE78" stroke-width="2"/>'
        '<circle cx="128" cy="38" r="5" fill="#F0CE78"/>'
    )
    defs = lg("g1", "#8A6F2F", GOLD_LIGHT) + lg("g2", GOLD, "#FFE39A") + glow("glow", GOLD, "8")
    body = f'<g filter="url(#glow)">{mark}{crown}</g>'
    _write("brand/griid-mark.svg", svg(256, 256, body, defs=defs, title="GRIID mark"), kind="logo", dims="256x256", usage="brand, header, favicon source")

    word = (
        '<path d="M24 44h42v24h20V44h42v66c0 22-18 40-40 40h-24c-22 0-40-18-40-40V44Z" fill="url(#g1)"/>'
        '<path d="M24 44h42v24h20V44h42v18h-18v22h-24V62H86v22H24V44Z" fill="#090A0D"/>'
        '<text x="156" y="104" font-family="Arial Black, Arial, sans-serif" font-size="82" '
        'font-weight="900" letter-spacing="2" fill="url(#g2)">GRIID</text>'
        '<text x="160" y="142" font-family="Arial, sans-serif" font-size="16" '
        'letter-spacing="5" fill="#B9C0CC">PLAY · CONNECT · EARN</text>'
    )
    _write("brand/griid-wordmark.svg", svg(520, 180, word, defs=lg("g1", "#8A6F2F", GOLD_LIGHT) + lg("g2", "#F4F5F7", GOLD), title="GRIID wordmark"), kind="logo", dims="520x180", usage="login, banners, public pages")

    mono = (
        '<path d="M128 18l86 48v92l-86 48-86-48V66l86-48Z" fill="none" stroke="#F4F5F7" stroke-width="3"/>'
        '<path d="M95 98h34v22h22v-22h30v54c0 22-18 40-40 40h-6c-22 0-40-18-40-40v-54Z" fill="#F4F5F7"/>'
        '<path d="M95 98h34v22h22v-22h30v18h-14v18h-16v-18h-22v18H95V98Z" fill="#090A0D"/>'
    )
    _write("brand/griid-mark-mono.svg", svg(256, 256, mono, title="GRIID monochrome mark"), kind="logo", dims="256x256", usage="dark surfaces, print, fallback")

    app = (
        '<rect width="512" height="512" rx="112" fill="#090A0D"/>'
        '<rect x="18" y="18" width="476" height="476" rx="96" fill="url(#bg)" stroke="#D5A638" stroke-opacity=".45" stroke-width="2"/>'
        '<g transform="translate(96 104) scale(1.25)">' + mark + crown + "</g>"
    )
    _write("brand/app-icon.svg", svg(512, 512, app, defs=lg("bg", "#202127", "#090A0D") + lg("g1", "#8A6F2F", GOLD_LIGHT) + lg("g2", GOLD, "#FFE39A"), title="GRIID app icon"), kind="app-icon", dims="512x512", usage="PWA, Android icon, store")

    _write("brand/favicon.svg", svg(64, 64, '<rect width="64" height="64" rx="14" fill="#090A0D"/><g transform="translate(8 8) scale(.1875)">' + mark + crown + "</g>", defs=lg("g1", "#8A6F2F", GOLD_LIGHT) + lg("g2", GOLD, "#FFE39A"), title="GRIID favicon"), kind="favicon", dims="64x64", usage="browser tab")


def build_icons() -> None:
    for name in ICONS:
        body = f'<rect width="64" height="64" rx="16" fill="#101116"/>' + icon_group(name, 10, 10, 44, GOLD)
        _write(f"icons/{name}.svg", svg(64, 64, body, title=f"GRIID icon {name}"), kind="icon", dims="64x64", usage="navigation and actions")


def avatar_art(key: str, accent: str, accent2: str, variant: str) -> str:
    defs = (
        lg("bg", "#202127", "#090A0D")
        + rg("halo", accent, ".55")
        + f'<clipPath id="clip"><circle cx="128" cy="128" r="124"/></clipPath>'
        + glow("glow", accent, "7")
    )
    head = '<circle cx="128" cy="116" r="54" fill="#0B0C10" stroke="#2B2D35" stroke-width="2"/>'
    face = '<circle cx="128" cy="116" r="48" fill="#161820"/>'
    shoulders = '<path d="M42 256c4-62 38-92 86-92s82 30 86 92H42Z" fill="#0B0C10" stroke="#2B2D35" stroke-width="2"/>'
    neck = '<path d="M110 158h36v34h-36z" fill="#0B0C10"/>'
    eyes = '<path d="M106 116h12M138 116h12" stroke="' + accent + '" stroke-width="4" stroke-linecap="round"/>'
    extras = ""
    if variant == "hood":
        extras = (
            '<path d="M70 118c0-46 26-76 58-76s58 30 58 76l-16 58H86l-16-58Z" fill="#12141B" stroke="' + accent + '" stroke-width="3"/>'
            '<path d="M94 132c10 24 24 34 34 34s24-10 34-34" fill="none" stroke="' + accent + '" stroke-width="3" opacity=".7"/>'
        )
    elif variant == "helmet":
        extras = (
            '<path d="M76 116c0-40 22-68 52-68s52 28 52 68v20H76v-20Z" fill="#1A1D24" stroke="' + accent + '" stroke-width="3"/>'
            '<path d="M90 116h76l-8 26H98l-8-26Z" fill="' + accent + '" opacity=".24" stroke="' + accent + '" stroke-width="2"/>'
        )
    elif variant == "cat":
        extras = (
            '<path d="M78 84 96 40l24 26M182 84l-18-44-24 26" fill="#171922" stroke="' + accent + '" stroke-width="3"/>'
            '<path d="M82 116c0-28 20-50 46-50s46 22 46 50v18H82v-18Z" fill="#171922"/>'
        )
    elif variant == "panda":
        extras = (
            '<circle cx="82" cy="78" r="18" fill="#0B0C10"/><circle cx="174" cy="78" r="18" fill="#0B0C10"/>'
            '<circle cx="104" cy="112" r="14" fill="#0B0C10"/><circle cx="152" cy="112" r="14" fill="#0B0C10"/>'
        )
    elif variant == "bot":
        extras = (
            '<rect x="78" y="62" width="100" height="88" rx="24" fill="#171A21" stroke="' + accent + '" stroke-width="3"/>'
            '<path d="M128 62V38M120 32h16" stroke="' + accent + '" stroke-width="3" stroke-linecap="round"/>'
            '<circle cx="128" cy="34" r="6" fill="' + accent + '"/>'
            '<path d="M102 108h16M138 108h16" stroke="' + accent + '" stroke-width="5" stroke-linecap="round"/>'
        )
    elif variant == "mask":
        extras = (
            '<path d="M84 112h88v34c0 14-18 24-44 24s-44-10-44-24v-34Z" fill="#171A21" stroke="' + accent + '" stroke-width="3"/>'
            '<path d="M94 124h68" stroke="' + accent + '" stroke-width="3" opacity=".8"/>'
        )
    elif variant == "queen":
        extras = (
            '<path d="M82 64l14-34 32 22 32-22 14 34-46 18-46-18Z" fill="' + accent2 + '" stroke="' + accent + '" stroke-width="3"/>'
            '<circle cx="128" cy="30" r="6" fill="' + accent + '"/>'
        )
    elif variant == "visor":
        extras = (
            '<path d="M78 112c0-36 22-62 50-62s50 26 50 62v14H78v-14Z" fill="#171A21" stroke="' + accent + '" stroke-width="3"/>'
            '<path d="M88 108h80l-7 24H95l-7-24Z" fill="' + accent + '" opacity=".22" stroke="' + accent + '" stroke-width="2"/>'
        )
    body = (
        '<g clip-path="url(#clip)">'
        f'<rect width="256" height="256" fill="url(#bg)"/>'
        f'<circle cx="128" cy="110" r="116" fill="url(#halo)"/>'
        '<path d="M18 250c20-42 46-66 74-76M238 250c-20-42-46-66-74-76" stroke="' + accent + '" stroke-width="2" opacity=".35"/>'
        + shoulders + neck + head + face + extras + eyes
        + f'<path d="M44 232h168" stroke="{accent}" stroke-width="2" opacity=".25"/>'
        + "</g>"
        + f'<circle cx="128" cy="128" r="124" fill="none" stroke="{accent}" stroke-width="3" opacity=".7"/>'
    )
    return svg(256, 256, body, defs=defs, title=f"GRIID avatar {key}")


def build_avatars() -> None:
    specs = [
        ("nova", BLUE, PURPLE, "helmet"),
        ("pulse", RED, "#FF9AB0", "mask"),
        ("vex", GREEN, "#8FF0CD", "cat"),
        ("orion", GOLD, GOLD_LIGHT, "queen"),
        ("flux", PURPLE, "#D9C4FF", "hood"),
        ("kilo", "#FF9F5A", "#FFD1A8", "panda"),
        ("zenit", "#6EE7F5", BLUE, "visor"),
        ("onyx", SILVER, "#E6EAF0", "bot"),
    ]
    for key, a, b, variant in specs:
        _write(f"avatars/{key}.svg", avatar_art(key, a, b, variant), kind="avatar", dims="256x256", usage="profile, feed, comments, directory")


def frame_svg(name: str, c1: str, c2: str, gem: str) -> str:
    defs = lg("ring", c1, c2) + glow("glow", gem, "8") + rg("inner", gem, ".18")
    body = (
        '<circle cx="256" cy="256" r="214" fill="none" stroke="url(#ring)" stroke-width="20" filter="url(#glow)"/>'
        '<circle cx="256" cy="256" r="198" fill="none" stroke="url(#inner)" stroke-width="8"/>'
        '<circle cx="256" cy="256" r="188" fill="none" stroke="#090A0D" stroke-width="10"/>'
        '<path d="M256 30l18 28-18 28-18-28 18-28ZM256 426l18 28-18 28-18-28 18-28Z" fill="' + gem + '"/>'
        '<path d="M30 256l28-18 28 18-28 18-28-18ZM426 256l28-18 28 18-28 18-28-18Z" fill="' + gem + '"/>'
        '<path d="M256 70l10 16-10 16-10-16 10-16ZM256 350l10 16-10 16-10-16 10-16Z" fill="#F4F5F7" opacity=".7"/>'
    )
    return svg(512, 512, body, defs=defs, title=f"GRIID frame {name}")


def build_frames() -> None:
    for name, a, b, gem in (
        ("bronze", "#8C5A2B", "#D79A55", "#FFB877"),
        ("silver", "#7B8494", "#E6EAF0", SILVER),
        ("gold", "#8A6F2F", GOLD_LIGHT, GOLD),
        ("epic", "#5A2FB0", PURPLE, "#C7A7FF"),
        ("legendary", "#8A2B4A", RED, "#FF9BB0"),
        ("mythic", "#1B6B8A", BLUE, "#8FDFFF"),
    ):
        _write(f"frames/{name}.svg", frame_svg(name, a, b, gem), kind="frame", dims="512x512", usage="profile avatar frame by rarity")


def badge_svg(name: str, c1: str, c2: str, symbol: str) -> str:
    defs = lg("bg", c1, c2) + glow("glow", c2, "6")
    shield = 'M128 18l94 34v76c0 58-42 98-94 112-52-14-94-54-94-112V52l94-34Z'
    body = (
        f'<path d="{shield}" fill="url(#bg)" stroke="#F4F5F7" stroke-opacity=".55" stroke-width="3" filter="url(#glow)"/>'
        f'<path d="M128 38l72 26v64c0 44-30 76-72 90-42-14-72-46-72-90V64l72-26Z" fill="#090A0D" opacity=".45" stroke="{c2}" stroke-width="2"/>'
        + icon_group(symbol, 76, 78, 104, "#F4F5F7")
    )
    return svg(256, 256, body, defs=defs, title=f"GRIID badge {name}")


def build_badges() -> None:
    for name, a, b, symbol in (
        ("verified", "#1B6B8A", BLUE, "check"),
        ("official", "#8A6F2F", GOLD_LIGHT, "crown"),
        ("creator", "#5A2FB0", PURPLE, "spark"),
        ("vip", "#8A6F2F", GOLD, "crown"),
        ("champion", "#8A2B4A", RED, "trophy"),
        ("founder", "#1B6B8A", BLUE, "gem"),
        ("moderator", "#2A6B52", GREEN, "shield"),
        ("premium", "#6B5A2A", GOLD_LIGHT, "star"),
    ):
        _write(f"badges/{name}.svg", badge_svg(name, a, b, symbol), kind="badge", dims="256x256", usage="profile, feed, directory, admin")


def medal_svg(name: str, c1: str, c2: str) -> str:
    defs = lg("bg", c1, c2) + glow("glow", c2, "7")
    body = (
        '<path d="M86 18h34l8 58H94L86 18ZM136 18h34l-8 58h-34l8-58Z" fill="#202127" stroke="' + c2 + '" stroke-width="2"/>'
        '<circle cx="128" cy="142" r="82" fill="url(#bg)" stroke="#F4F5F7" stroke-opacity=".6" stroke-width="4" filter="url(#glow)"/>'
        '<circle cx="128" cy="142" r="62" fill="#090A0D" opacity=".38"/>'
        + f'<path d="{star_path(128, 142, 38)}" fill="#F4F5F7" opacity=".92"/>'
        '<path d="M70 224l18-46M186 224l-18-46" stroke="' + c2 + '" stroke-width="4" stroke-linecap="round"/>'
    )
    return svg(256, 256, body, defs=defs, title=f"GRIID medal {name}")


def build_medals() -> None:
    for name, a, b in (
        ("gold", "#8A6F2F", GOLD_LIGHT),
        ("silver", "#6F7786", SILVER),
        ("bronze", "#7A4A22", "#D79A55"),
        ("crystal", "#4B2A8A", "#C7A7FF"),
        ("energy", "#1B6B8A", "#6EE7F5"),
    ):
        _write(f"medals/{name}.svg", medal_svg(name, a, b), kind="medal", dims="256x256", usage="missions, rewards, hall of fame")


def banner_svg(kind: str, accent: str, icon: str, variant: int) -> str:
    defs = lg("bg", "#090A0D", "#17191F") + rg("glow", accent, ".55") + lg("line", accent, "transparent")
    body = (
        '<rect width="1200" height="400" fill="url(#bg)"/>'
        f'<circle cx="{980 - variant * 30}" cy="{120 + variant * 20}" r="220" fill="url(#glow)"/>'
        '<path d="M0 330L260 200l190 90 250-170 240 150 260-110v240H0Z" fill="' + accent + '" opacity=".10"/>'
        '<path d="M0 360L300 230l210 90 250-170 220 140 220-90v200H0Z" fill="' + accent + '" opacity=".08"/>'
        '<path d="M0 70h1200M0 140h1200M0 210h1200M0 280h1200" stroke="' + accent + '" stroke-opacity=".08" stroke-width="1"/>'
        '<path d="M120 0v400M240 0v400M360 0v400M480 0v400M600 0v400M720 0v400M840 0v400M960 0v400M1080 0v400" stroke="' + accent + '" stroke-opacity=".06" stroke-width="1"/>'
        f'<circle cx="980" cy="200" r="116" fill="#090A0D" stroke="{accent}" stroke-opacity=".45" stroke-width="2"/>'
        f'<circle cx="980" cy="200" r="94" fill="{accent}" opacity=".10"/>'
        + icon_group(icon, 932, 152, 96, accent)
        + '<path d="M70 300h260M70 320h190" stroke="' + accent + '" stroke-width="3" stroke-linecap="round" opacity=".45"/>'
        + '<path d="M70 76h160M70 96h100" stroke="#F4F5F7" stroke-width="2" stroke-linecap="round" opacity=".25"/>'
    )
    return svg(1200, 400, body, defs=defs, title=f"GRIID {kind} banner")


def build_banners() -> None:
    specs = {
        "home": (GOLD, "crown"),
        "consulta": (BLUE, "search"),
        "comunidad": (PURPLE, "users"),
        "explorar": (BLUE, "compass"),
        "buscar": (SILVER, "search"),
        "perfiles": (GOLD, "user"),
        "directorio": (GREEN, "users"),
        "historial": (SILVER, "clock"),
        "notificaciones": (RED, "bell"),
        "misiones": (PURPLE, "target"),
        "recompensas": (GOLD, "gift"),
        "planes": (GOLD, "crown"),
        "cuenta": (BLUE, "shield"),
        "ajustes": (SILVER, "gear"),
        "sesiones": (BLUE, "device"),
        "herramientas": (GREEN, "tools"),
        "servicios": (PURPLE, "spark"),
        "torneos": (RED, "trophy"),
        "soporte": (BLUE, "help"),
        "portal": (GREEN, "key"),
        "vendedores": (GOLD, "cart"),
        "admin": (RED, "lock"),
        "legal": (SILVER, "doc"),
        "default": (GOLD, "star"),
    }
    for i, (kind, (accent, icon)) in enumerate(specs.items()):
        _write(f"banners/{kind}.svg", banner_svg(kind, accent, icon, i % 4), kind="banner", dims="1200x400", usage=f"{kind} section header and page accent")


def cover_svg(name: str, accent: str, variant: int) -> str:
    defs = lg("bg", "#090A0D", "#202127") + rg("glow", accent, ".6") + glow("glowf", accent, "10")
    body = (
        '<rect width="1200" height="400" fill="url(#bg)"/>'
        f'<circle cx="{240 + variant * 180}" cy="{110 + variant * 20}" r="170" fill="url(#glow)"/>'
        '<path d="M0 330L180 210l150 70 210-150 220 150 220-110 220 140v90H0Z" fill="' + accent + '" opacity=".14"/>'
        '<path d="M0 360L200 250l170 80 200-140 230 140 220-100 180 120v50H0Z" fill="' + accent + '" opacity=".10"/>'
        '<path d="M120 0l180 400M420 0l120 400M780 0l-80 400M1080 0l-100 400" stroke="' + accent + '" stroke-opacity=".16" stroke-width="2"/>'
        f'<path d="M900 80l36 72 80 10-58 56 14 80-72-38-72 38 14-80-58-56 80-10 36-72Z" fill="{accent}" opacity=".28" filter="url(#glowf)"/>'
        '<path d="M0 0h1200v400H0Z" fill="none" stroke="' + accent + '" stroke-opacity=".25" stroke-width="2"/>'
    )
    return svg(1200, 400, body, defs=defs, title=f"GRIID cover {name}")


def build_covers() -> None:
    for i, (name, accent) in enumerate(
        (
            ("obsidiana", GOLD),
            ("brasa", "#FF7A2F"),
            ("neon", "#7AE8FF"),
            ("violeta", PURPLE),
            ("toxica", GREEN),
            ("carmesi", RED),
            ("glacial", "#8FD4FF"),
            ("galaxia", "#C7A7FF"),
        )
    ):
        _write(f"covers/{name}.svg", cover_svg(name, accent, i % 4), kind="cover", dims="1200x400", usage="profile cover")


def build_rewards() -> None:
    coin_defs = lg("coin", "#8A6F2F", GOLD_LIGHT) + rg("shine", "#FFF3C4", ".8")
    coin = (
        '<circle cx="128" cy="128" r="96" fill="url(#coin)" stroke="#FFE39A" stroke-width="4"/>'
        '<circle cx="128" cy="128" r="76" fill="none" stroke="#FFF3C4" stroke-width="3" opacity=".6"/>'
        + f'<path d="{star_path(128, 128, 42)}" fill="#FFF3C4" opacity=".9"/>'
        '<ellipse cx="96" cy="82" rx="34" ry="16" fill="url(#shine)" opacity=".55" transform="rotate(-25 96 82)"/>'
    )
    _write("coins/coin.svg", svg(256, 256, coin, defs=coin_defs, title="GRIID coin"), kind="coin", dims="256x256", usage="balance, rewards, missions")

    stack = (
        '<ellipse cx="128" cy="204" rx="96" ry="30" fill="#5A451B"/>'
        '<ellipse cx="128" cy="188" rx="96" ry="30" fill="#8A6F2F" stroke="#FFE39A" stroke-width="3"/>'
        '<ellipse cx="128" cy="170" rx="96" ry="30" fill="#8A6F2F" stroke="#FFE39A" stroke-width="3"/>'
        '<ellipse cx="128" cy="152" rx="96" ry="30" fill="#8A6F2F" stroke="#FFE39A" stroke-width="3"/>'
        + f'<circle cx="128" cy="112" r="62" fill="url(#coin)" stroke="#FFE39A" stroke-width="4"/><path d="{star_path(128, 112, 26)}" fill="#FFF3C4"/>'
    )
    _write("coins/coin-stack.svg", svg(256, 256, stack, defs=coin_defs, title="GRIID coin stack"), kind="coin", dims="256x256", usage="rewards summary, missions")

    for name, a, b in (("purple", "#5A2FB0", PURPLE), ("blue", "#1B6B8A", BLUE), ("green", "#2A6B52", GREEN), ("gold", "#8A6F2F", GOLD_LIGHT)):
        gem = (
            f'<path d="M128 18l92 62-92 158L36 80l92-62Z" fill="url(#g)" stroke="#F4F5F7" stroke-opacity=".55" stroke-width="3"/>'
            '<path d="M36 80h184M128 18v220M84 80l44 158 44-158" fill="none" stroke="#F4F5F7" stroke-opacity=".45" stroke-width="2"/>'
        )
        _write(f"coins/gem-{name}.svg", svg(256, 256, gem, defs=lg("g", a, b), title=f"GRIID {name} gem"), kind="gem", dims="256x256", usage="rewards, rarity, missions")

    def chest(name: str, a: str, b: str, accent: str) -> str:
        defs = lg("wood", a, b) + glow("glow", accent, "10")
        body = (
            '<ellipse cx="256" cy="410" rx="170" ry="24" fill="#000" opacity=".5"/>'
            '<path d="M108 180h296v180c0 24-20 44-44 44H152c-24 0-44-20-44-44V180Z" fill="url(#wood)" stroke="' + accent + '" stroke-width="5"/>'
            '<path d="M100 180c0-54 40-96 92-96h128c52 0 92 42 92 96H100Z" fill="url(#wood)" stroke="' + accent + '" stroke-width="5"/>'
            '<path d="M100 180h312M160 84v96M352 84v96" stroke="' + accent + '" stroke-width="4" opacity=".7"/>'
            '<rect x="220" y="210" width="72" height="70" rx="12" fill="#090A0D" stroke="' + accent + '" stroke-width="4"/>'
            + f'<path d="{star_path(256, 245, 22)}" fill="{accent}" filter="url(#glow)"/>'
            '<path d="M130 330h252" stroke="' + accent + '" stroke-width="4" opacity=".6"/>'
        )
        return svg(512, 512, body, defs=defs, title=f"GRIID {name} chest")

    for name, a, b, accent in (
        ("bronze", "#5B3A22", "#9A6A3C", "#E0A35A"),
        ("silver", "#4D5563", "#9BA6B7", SILVER),
        ("gold", "#6B4E18", "#B9892E", GOLD_LIGHT),
        ("epic", "#2E1A55", "#5A2FB0", "#C7A7FF"),
        ("legendary", "#4A1828", "#8A2B4A", "#FF9BB0"),
    ):
        _write(f"chests/{name}.svg", chest(name, a, b, accent), kind="chest", dims="512x512", usage="rewards and mission claims")


def empty_svg(kind: str, accent: str, icon: str) -> str:
    defs = rg("glow", accent, ".5") + glow("glowf", accent, "8")
    body = (
        '<rect x="24" y="24" width="592" height="372" rx="34" fill="#111218" stroke="' + accent + '" stroke-opacity=".3" stroke-width="2" stroke-dasharray="10 12"/>'
        f'<circle cx="320" cy="196" r="150" fill="url(#glow)"/>'
        f'<circle cx="320" cy="196" r="98" fill="#090A0D" stroke="{accent}" stroke-opacity=".55" stroke-width="3"/>'
        + icon_group(icon, 268, 144, 104, accent)
        + '<path d="M180 300h280" stroke="' + accent + '" stroke-width="3" stroke-linecap="round" opacity=".45"/>'
        + '<path d="M220 322h200" stroke="#F4F5F7" stroke-width="2" stroke-linecap="round" opacity=".18"/>'
        + '<path d="M92 94l18 18M530 86l-16 16M96 300l16-16M544 302l-16-16" stroke="' + accent + '" stroke-width="3" stroke-linecap="round" opacity=".5"/>'
    )
    return svg(640, 420, body, defs=defs, title=f"GRIID empty state {kind}")


def build_empty() -> None:
    specs = {
        "feed": (PURPLE, "comment"),
        "clips": (BLUE, "clip"),
        "notifications": (RED, "bell"),
        "tournaments": (RED, "trophy"),
        "search": (SILVER, "search"),
        "directory": (GREEN, "users"),
        "history": (SILVER, "clock"),
        "missions": (PURPLE, "target"),
        "rewards": (GOLD, "gift"),
        "support": (BLUE, "help"),
        "default": (GOLD, "star"),
    }
    for kind, (accent, icon) in specs.items():
        _write(f"empty/{kind}.svg", empty_svg(kind, accent, icon), kind="empty-state", dims="640x420", usage=f"empty state for {kind}")


def build_illustrations() -> None:
    specs = {
        "connect": (BLUE, "users"),
        "share": (PURPLE, "share"),
        "earn": (GOLD, "coins"),
        "security": (GREEN, "shield"),
        "support": (BLUE, "help"),
        "portal": (GREEN, "key"),
        "tournament": (RED, "trophy"),
        "admin": (RED, "lock"),
    }
    for kind, (accent, icon) in specs.items():
        defs = rg("glow", accent, ".55") + glow("glowf", accent, "10")
        body = (
            '<rect width="640" height="480" fill="#090A0D"/>'
            f'<circle cx="320" cy="230" r="190" fill="url(#glow)"/>'
            f'<circle cx="320" cy="230" r="150" fill="none" stroke="{accent}" stroke-opacity=".35" stroke-width="2"/>'
            f'<circle cx="320" cy="230" r="116" fill="#15171D" stroke="{accent}" stroke-opacity=".6" stroke-width="3"/>'
            + icon_group(icon, 248, 158, 144, accent)
            + '<path d="M100 390h440" stroke="' + accent + '" stroke-width="3" stroke-linecap="round" opacity=".3"/>'
            + '<path d="M180 418h280" stroke="#F4F5F7" stroke-width="2" stroke-linecap="round" opacity=".16"/>'
        )
        _write(f"illustrations/{kind}.svg", svg(640, 480, body, defs=defs, title=f"GRIID illustration {kind}"), kind="illustration", dims="640x480", usage=f"{kind} onboarding and section art")


def write_manifest() -> None:
    csv_path = ROOT / "ASSET_MANIFEST.csv"
    fields = ["path", "kind", "format", "dimensions", "screen_usage", "source", "status"]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(MANIFEST)
    counts: dict[str, int] = {}
    for item in MANIFEST:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    lines = [
        "# GRIID Noir — biblioteca de assets",
        "",
        "Assets vectoriales originales, aislados y nombrados a partir de la dirección",
        "de arte de `GRIID_NOIR_COMPLETE_VISUAL_ASSET_PACK_v1`. No son recortes de",
        "las láminas: las láminas son referencia y no se usan como fondo de página.",
        "",
        f"Total: **{len(MANIFEST)} assets**.",
        "",
        "## Familias",
    ]
    for kind, count in sorted(counts.items()):
        lines.append(f"- `{kind}`: {count}")
    lines += [
        "",
        "## Reglas",
        "- SVG para logos, iconos, marcos, insignias, medallas, banners, portadas,",
        "  monedas, cofres, estados vacíos e ilustraciones.",
        "- Fondo transparente en marcos, insignias, medallas, monedas y cofres.",
        "- Sin texto esencial dentro de banners: el texto vive en HTML.",
        "- Sin datos de usuarios, métricas, saldos ni contenido de demostración.",
        "- Los recursos fotográficos de las láminas no se recortan ni se publican",
        "  como assets finales; esta biblioteca es vectorial y original.",
        "- Manifiesto: `ASSET_MANIFEST.csv`.",
    ]
    (ROOT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    build_brand()
    build_icons()
    build_avatars()
    build_frames()
    build_badges()
    build_medals()
    build_banners()
    build_covers()
    build_rewards()
    build_empty()
    build_illustrations()
    write_manifest()
    print(f"built {len(MANIFEST)} assets in {ROOT}")


if __name__ == "__main__":
    main()
