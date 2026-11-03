#!/usr/bin/env python3
"""Genera el bucle de video de la portada (``hero-loop.mp4``).

Este script **renderiza** la pieza; no la descarga ni la genera con un modelo de
IA (el entorno no tiene ninguno). Compone, fotograma a fotograma, una escena de
HUD de esports sobre obsidiana con acentos de oro: rejilla en perspectiva,
anillos de instrumentacion, nodos holograficos, chorros de datos y un barrido.

Dos decisiones que importan:

* **El bucle es cerrado de verdad.** Cada fase que varia en el tiempo recorre un
  numero entero de ciclos a lo largo de la duracion, asi que el ultimo fotograma
  empalma con el primero sin salto. No se "corta" el video para que parezca un
  bucle: lo es.
* **El video es mudo.** El sonido de la portada lo gobierna el boton, no la
  pieza; por eso no lleva pista de audio.

Uso:
    python scripts/build-hero-loop.py
    python scripts/build-hero-loop.py --seconds 12 --width 1600 --height 900

La salida por defecto es ``backend/app/static/design/hero-loop.mp4``, que es
justo la ruta que ``galaxy_app._hero_loop_deployed()`` comprueba para decidir si
la portada emite el ``<video>`` y el cajon de Ajustes ofrece el interruptor de
sonido.
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO_ROOT / "backend" / "app" / "static" / "design" / "hero-loop.mp4"
DEFAULT_POSTER = (
    REPO_ROOT / "backend" / "app" / "static" / "design" / "hero-loop-poster.webp"
)

# Paleta. El oro coincide con el degradado de la marca en ``galaxy_theme.py``
# (``rgb(230,193,105) -> rgb(201,163,77)``) para que el video y el logotipo no
# canten como dos dorados distintos.
OBSIDIAN = (10, 12, 16)
GOLD = (105, 193, 230)  # BGR
GOLD_DEEP = (77, 163, 201)  # BGR
CYAN = (232, 225, 55)  # BGR
MAGENTA = (255, 76, 177)  # BGR
WHITE = (236, 240, 245)


def _lerp(a, b, k):
    return a + (b - a) * k


def _glow_layer(h: int, w: int, cx: float, cy: float, radius: float, color, strength: float):
    """Un halo radial suave, en BGR float32. Suma de dos gaussianas."""
    ys = np.arange(h, dtype=np.float32)[:, None]
    xs = np.arange(w, dtype=np.float32)[None, :]
    d2 = (xs - cx) ** 2 + (ys - cy) ** 2
    inner = np.exp(-d2 / (2.0 * (radius * 0.55) ** 2))
    outer = np.exp(-d2 / (2.0 * (radius * 1.6) ** 2))
    m = (inner * 0.75 + outer * 0.35) * strength
    layer = np.empty((h, w, 3), dtype=np.float32)
    for i in range(3):
        layer[:, :, i] = m * color[i]
    return layer


def _base_frame(h: int, w: int) -> np.ndarray:
    """Fondo estatico: degradado vertical + vineta. Se calcula una sola vez."""
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    frame = np.empty((h, w, 3), dtype=np.float32)
    for i in range(3):
        frame[:, :, i] = _lerp(OBSIDIAN[i] * 0.5, OBSIDIAN[i] * 1.35, ys)
    # Vineta: los bordes caen hacia el negro para que el texto de la portada
    # (que va encima, en HTML) tenga contraste garantizado.
    yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    r = np.sqrt(xx**2 + yy**2) / math.sqrt(2.0)
    vig = np.clip(1.0 - 0.72 * r**2.1, 0.18, 1.0).astype(np.float32)
    frame *= vig[:, :, None]
    return frame


def _draw_grid(frame, h, w, t):
    """Rejilla en perspectiva que avanza hacia el espectador (bucle cerrado)."""
    canvas = np.zeros((h, w), dtype=np.float32)
    horizon = h * 0.56
    vx = w * 0.5
    # Lineas horizontales: z recorre un tramo y se envuelve con modulo, de modo
    # que el patron de una vuelta completa coincide con el de la siguiente.
    rows = 26
    for k in range(rows):
        z = ((k / rows) + t) % 1.0
        if z <= 0.001:
            continue
        y = horizon + (h - horizon) * (z**2.4)
        if y < horizon or y >= h:
            continue
        fade = (1.0 - z) * 0.55
        cv2.line(canvas, (0, int(y)), (w, int(y)), fade, 1, cv2.LINE_AA)
    cols = 22
    for k in range(-cols, cols + 1):
        x_far = vx + k * (w * 0.055)
        cv2.line(
            canvas,
            (int(vx + k * (w * 0.012)), int(horizon)),
            (int(x_far * 1.9 - vx * 0.9), h),
            0.34,
            1,
            cv2.LINE_AA,
        )
    canvas = cv2.GaussianBlur(canvas, (0, 0), 1.1)
    for i in range(3):
        frame[:, :, i] += canvas * CYAN[i] * 0.16


def _draw_rings(frame, h, w, t):
    """Anillos de instrumentacion girando en sentidos opuestos."""
    cx, cy = w * 0.5, h * 0.44
    for idx, (radius, speed, color, ticks) in enumerate(
        (
            (h * 0.30, 1.0, GOLD, 48),
            (h * 0.235, -2.0, CYAN, 36),
            (h * 0.36, 1.0, GOLD_DEEP, 0),
        )
    ):
        ang0 = 2.0 * math.pi * speed * t
        if ticks:
            for k in range(ticks):
                a = ang0 + 2.0 * math.pi * k / ticks
                major = k % 4 == 0
                r0 = radius
                r1 = radius + (h * 0.028 if major else h * 0.014)
                p0 = (int(cx + math.cos(a) * r0), int(cy + math.sin(a) * r0))
                p1 = (int(cx + math.cos(a) * r1), int(cy + math.sin(a) * r1))
                cv2.line(frame, p0, p1, color, 1, cv2.LINE_AA)
        # Arco parcial, no un circulo entero: parece una aguja, no un aro.
        span = 2.0 * math.pi * 0.62
        cv2.ellipse(
            frame,
            (int(cx), int(cy)),
            (int(radius * 1.12), int(radius * 1.12)),
            math.degrees(ang0),
            0,
            math.degrees(span),
            color,
            1,
            cv2.LINE_AA,
        )
        del idx


def _draw_nodes(frame, h, w, t):
    """Red de nodos holograficos con enlaces que laten."""
    rng = np.random.default_rng(20260101)
    n = 13
    pts = []
    for _ in range(n):
        pts.append(
            (
                float(rng.uniform(w * 0.08, w * 0.92)),
                float(rng.uniform(h * 0.14, h * 0.86)),
            )
        )
    pulse = 0.5 + 0.5 * math.sin(2.0 * math.pi * t)
    for i in range(n):
        for j in range(i + 1, n):
            d = math.dist(pts[i], pts[j])
            if d > min(w, h) * 0.30:
                continue
            a = (1.0 - d / (min(w, h) * 0.30)) * (0.16 + 0.24 * pulse)
            cv2.line(
                frame,
                (int(pts[i][0]), int(pts[i][1])),
                (int(pts[j][0]), int(pts[j][1])),
                GOLD,
                1,
                cv2.LINE_AA,
            )
            del a
    for i, (x, y) in enumerate(pts):
        phase = 2.0 * math.pi * ((t + i / n) % 1.0)
        s = 0.5 + 0.5 * math.sin(phase)
        color = CYAN if i % 3 == 0 else GOLD
        r = 2 + int(3 * s)
        cv2.circle(frame, (int(x), int(y)), r, color, -1, cv2.LINE_AA)
        cv2.circle(frame, (int(x), int(y)), r + 5, color, 1, cv2.LINE_AA)


def _draw_streams(frame, h, w, t):
    """Chorros de datos: columnas de luz que suben a distintas velocidades."""
    rng = np.random.default_rng(777)
    for k in range(26):
        x = float(rng.uniform(0, w))
        speed = float(rng.integers(1, 4))
        off = float(rng.uniform(0, 1))
        length = float(rng.uniform(0.08, 0.26)) * h
        phase = (t * speed + off) % 1.0
        y = h - phase * (h + length)
        color = CYAN if k % 4 == 0 else GOLD_DEEP
        alpha = 0.10 + 0.16 * (0.5 + 0.5 * math.sin(2.0 * math.pi * phase))
        overlay = frame.copy()
        cv2.rectangle(
            overlay,
            (int(x), int(max(0, y))),
            (int(x) + 2, int(min(h, y + length))),
            color,
            -1,
        )
        cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0, frame)


def _draw_sweep(frame, h, w, t):
    """Barrido vertical que cruza la escena una vez por vuelta."""
    x = int(t * (w + w * 0.25) - w * 0.12)
    band = np.zeros((h, w), dtype=np.float32)
    cv2.line(band, (x, 0), (x, h), 1.0, 3, cv2.LINE_AA)
    cv2.line(band, (x - 40, 0), (x - 40, h), 0.25, 1, cv2.LINE_AA)
    band = cv2.GaussianBlur(band, (0, 0), 14.0)
    for i in range(3):
        frame[:, :, i] += band * WHITE[i] * 0.22


def _draw_grain(frame, h, w, rng):
    """Grano fino: rompe el aspecto plastico de un degradado perfecto."""
    noise = rng.normal(0.0, 2.6, (h, w, 1)).astype(np.float32)
    frame += noise


def _frame_at(h, w, t, base, rng):
    frame = base.copy()
    # Halo central que respira: da la sensacion de "nucleo" de datos.
    breath = 0.5 + 0.5 * math.sin(2.0 * math.pi * t)
    frame += _glow_layer(
        h, w, w * 0.5, h * 0.44, h * 0.62, GOLD, 0.10 + 0.06 * breath
    )
    frame += _glow_layer(h, w, w * 0.16, h * 0.22, h * 0.42, MAGENTA, 0.05)
    frame += _glow_layer(h, w, w * 0.86, h * 0.80, h * 0.46, CYAN, 0.05)
    _draw_grid(frame, h, w, t)
    _draw_streams(frame, h, w, t)
    _draw_nodes(frame, h, w, t)
    _draw_rings(frame, h, w, t)
    _draw_sweep(frame, h, w, t)
    _draw_grain(frame, h, w, rng)
    return np.clip(frame, 0, 255).astype(np.uint8)


def render(
    out: Path,
    *,
    seconds: float = 12.0,
    fps: int = 24,
    width: int = 1600,
    height: int = 900,
    crf: int = 22,
    poster: Path | None = None,
) -> Path:
    """Renderiza el bucle completo y lo codifica a H.264 (yuv420p)."""
    frames = int(round(seconds * fps))
    # yuv420p exige dimensiones pares; el propio H.264 tambien.
    width -= width % 2
    height -= height % 2

    base = _base_frame(height, width)
    rng = np.random.default_rng(4242)

    # Poster: el primer fotograma del propio bucle, en WebP. Es el cartel que ve
    # quien no reproduce el video (o mientras carga), asi que comparte encuadre y
    # tono con el bucle en lugar de ser un cartel ajeno: la portada no cambia de
    # aspecto al arrancar el video.
    if poster is not None:
        first = _frame_at(height, width, 0.0, base, np.random.default_rng(4242))
        poster.parent.mkdir(parents=True, exist_ok=True)
        from PIL import Image

        Image.fromarray(cv2.cvtColor(first, cv2.COLOR_BGR2RGB)).save(
            poster, "WEBP", quality=88, method=6
        )

    ffmpeg = None
    try:
        import imageio_ffmpeg

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # pragma: no cover - depende del entorno
        pass

    out.parent.mkdir(parents=True, exist_ok=True)

    if ffmpeg:
        # Se escribe a un temporal en crudo y se codifica con libx264: es el
        # unico perfil que todos los navegadores reproducen (mp4v no lo hacen).
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw.yuv"
            with raw.open("wb") as fh:
                for i in range(frames):
                    t = i / frames
                    fh.write(_frame_at(height, width, t, base, rng).tobytes())
            cmd = [
                ffmpeg, "-y", "-loglevel", "error",
                "-f", "rawvideo", "-pix_fmt", "bgr24",
                "-s", f"{width}x{height}", "-r", str(fps),
                "-i", str(raw),
                "-an",
                "-c:v", "libx264", "-preset", "slow", "-crf", str(crf),
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-profile:v", "high", "-level", "4.0",
                str(out),
            ]
            subprocess.run(cmd, check=True)
    else:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(out), fourcc, fps, (width, height))
        if not writer.isOpened():
            raise RuntimeError(
                "No hay codificador disponible: falta ffmpeg y OpenCV no pudo "
                "abrir el VideoWriter."
            )
        for i in range(frames):
            t = i / frames
            writer.write(_frame_at(height, width, t, base, rng))
        writer.release()

    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--poster", type=Path, default=DEFAULT_POSTER)
    ap.add_argument("--no-poster", action="store_true")
    ap.add_argument("--seconds", type=float, default=12.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--crf", type=int, default=22)
    args = ap.parse_args(argv)

    out = render(
        args.out,
        seconds=args.seconds,
        fps=args.fps,
        width=args.width,
        height=args.height,
        crf=args.crf,
        poster=None if args.no_poster else args.poster,
    )
    size = out.stat().st_size
    print(f"hero-loop.mp4 -> {out}")
    print(f"  {args.width}x{args.height} @ {args.fps}fps, {args.seconds}s, {size/1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
