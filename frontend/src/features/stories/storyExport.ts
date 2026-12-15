import { HIGHLIGHTS, type StoryLayer } from "./storyLayers";
import { clampStoryMedia, type StoryMediaTransform } from "./storyMath";

export const STORY_EXPORT_WIDTH = 1080;
export const STORY_EXPORT_HEIGHT = 1920;
export const STORY_POSTER_WIDTH = 360;
export const STORY_POSTER_HEIGHT = 640;

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.decoding = "async";
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("No se pudo leer la imagen."));
    image.src = src;
  });
}

function drawCover(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  width: number,
  height: number,
  scaleBoost = 1
) {
  const scale = Math.max(width / image.width, height / image.height) * scaleBoost;
  const drawWidth = image.width * scale;
  const drawHeight = image.height * scale;
  ctx.drawImage(image, (width - drawWidth) / 2, (height - drawHeight) / 2, drawWidth, drawHeight);
}

function drawBlurredBackdrop(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  width: number,
  height: number
) {
  ctx.save();
  ctx.globalAlpha = 0.62;
  ctx.filter = "blur(30px) brightness(0.52) saturate(1.15)";
  drawCover(ctx, image, width, height, 1.08);
  ctx.restore();
  ctx.fillStyle = "rgba(14, 14, 16, 0.35)";
  ctx.fillRect(0, 0, width, height);
}

function drawContained(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  width: number,
  height: number,
  media: StoryMediaTransform
) {
  const value = clampStoryMedia(media);
  const base = Math.min(width / image.width, height / image.height);
  const scale = base * value.scale;
  const drawWidth = image.width * scale;
  const drawHeight = image.height * scale;
  const x = (width - drawWidth) / 2 + value.x * width;
  const y = (height - drawHeight) / 2 + value.y * height;
  ctx.drawImage(image, x, y, drawWidth, drawHeight);
}

function wrapLines(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    if (ctx.measureText(candidate).width <= maxWidth || !current) {
      current = candidate;
    } else {
      lines.push(current);
      current = word;
    }
  }
  if (current) lines.push(current);
  return lines.length ? lines : [""];
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
  radius: number
) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + width, y, x + width, y + height, r);
  ctx.arcTo(x + width, y + height, x, y + height, r);
  ctx.arcTo(x, y + height, x, y, r);
  ctx.arcTo(x, y, x + width, y, r);
  ctx.closePath();
}

function fontFamily(style: number): string {
  if (style === 1) return 'Georgia, "Times New Roman", serif';
  if (style === 2) return 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  return '"Space Grotesk", "Outfit", system-ui, sans-serif';
}

function fillHighlight(
  ctx: CanvasRenderingContext2D,
  highlight: number,
  width: number,
  height: number
) {
  if (highlight === 0) return;
  if (highlight === 1) ctx.fillStyle = "rgba(0,0,0,.62)";
  else if (highlight === 2) ctx.fillStyle = "#FFFFFF";
  else if (highlight === 3) ctx.fillStyle = "#E5605A";
  else if (highlight === 4) ctx.fillStyle = "#8B5CF6";
  else if (highlight === 5) {
    const gradient = ctx.createLinearGradient(0, 0, width, height);
    gradient.addColorStop(0, "#F6C86B");
    gradient.addColorStop(1, "#E5605A");
    ctx.fillStyle = gradient;
  } else {
    const gradient = ctx.createLinearGradient(0, 0, width, height);
    gradient.addColorStop(0, "#4FB8E8");
    gradient.addColorStop(1, "#8B5CF6");
    ctx.fillStyle = gradient;
  }
  roundRect(ctx, 0, 0, width, height, width * 0.035);
  ctx.fill();
}

function drawText(ctx: CanvasRenderingContext2D, layer: Extract<StoryLayer, { kind: "text" }>, width: number, height: number) {
  const fontSize = width * 0.068;
  ctx.font = `700 ${fontSize}px ${fontFamily(layer.style)}`;
  const lines = wrapLines(ctx, layer.text, width * 0.78);
  const paddingX = layer.highlight === 0 ? 0 : fontSize * 0.3;
  const paddingY = layer.highlight === 0 ? 0 : fontSize * 0.12;
  const lineHeight = fontSize * 1.24;
  const blockWidth = Math.max(...lines.map((line) => ctx.measureText(line).width)) + paddingX * 2;
  const blockHeight = lines.length * lineHeight + paddingY * 2;
  fillHighlight(ctx, layer.highlight, blockWidth, blockHeight);
  ctx.fillStyle = layer.highlight === 2 || layer.highlight === 5 ? "#0B0C0E" : "#FFFFFF";
  ctx.textBaseline = "top";
  ctx.shadowColor = layer.highlight === 2 || layer.highlight === 5 ? "transparent" : "rgba(0,0,0,.62)";
  ctx.shadowBlur = layer.highlight === 2 || layer.highlight === 5 ? 0 : fontSize * 0.18;
  lines.forEach((line, index) => {
    const lineWidth = ctx.measureText(line).width;
    const x =
      layer.align === "center"
        ? (blockWidth - lineWidth) / 2
        : layer.align === "right"
          ? blockWidth - lineWidth - paddingX
          : paddingX;
    ctx.fillText(line, x, paddingY + index * lineHeight);
  });
}

function drawPill(
  ctx: CanvasRenderingContext2D,
  text: string,
  fontSize: number,
  icon: "clock" | "location"
) {
  ctx.font = `600 ${fontSize}px "Space Grotesk", "Outfit", system-ui, sans-serif`;
  const paddingX = fontSize * 0.85;
  const height = fontSize * 2.2;
  const iconSize = fontSize * 1.05;
  const textWidth = ctx.measureText(text).width;
  const width = textWidth + paddingX * 2 + iconSize + fontSize * 0.38;
  ctx.fillStyle = "rgba(11,12,14,.8)";
  ctx.strokeStyle = "rgba(255,255,255,.18)";
  ctx.lineWidth = Math.max(1, fontSize * 0.07);
  roundRect(ctx, 0, 0, width, height, height / 2);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "#fff";
  ctx.textBaseline = "middle";
  const centerY = height / 2;
  if (icon === "clock") {
    ctx.beginPath();
    ctx.arc(paddingX + iconSize / 2, centerY, iconSize * 0.42, 0, Math.PI * 2);
    ctx.strokeStyle = "#fff";
    ctx.lineWidth = Math.max(1, iconSize * 0.09);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(paddingX + iconSize / 2, centerY);
    ctx.lineTo(paddingX + iconSize / 2, centerY - iconSize * 0.24);
    ctx.moveTo(paddingX + iconSize / 2, centerY);
    ctx.lineTo(paddingX + iconSize / 2 + iconSize * 0.2, centerY);
    ctx.stroke();
  } else {
    ctx.beginPath();
    ctx.arc(paddingX + iconSize / 2, centerY - iconSize * 0.12, iconSize * 0.3, Math.PI, 0);
    ctx.lineTo(paddingX + iconSize / 2, centerY + iconSize * 0.42);
    ctx.closePath();
    ctx.fill();
  }
  ctx.fillText(text, paddingX + iconSize + fontSize * 0.38, centerY + fontSize * 0.04);
}

function drawLayer(ctx: CanvasRenderingContext2D, layer: StoryLayer, width: number, height: number) {
  ctx.save();
  ctx.translate(layer.x * width, layer.y * height);
  ctx.rotate(layer.rotate);
  ctx.scale(layer.scale, layer.scale);
  if (layer.kind === "text") drawText(ctx, layer, width, height);
  else if (layer.kind === "sticker") {
    ctx.font = `${width * 0.11}px "Apple Color Emoji", "Segoe UI Emoji", sans-serif`;
    ctx.textBaseline = "top";
    ctx.fillText(layer.sticker, 0, 0);
  } else if (layer.kind === "time") {
    drawPill(
      ctx,
      new Date().toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" }),
      width * 0.034,
      "clock"
    );
  } else {
    drawPill(ctx, layer.label, width * 0.034, "location");
  }
  ctx.restore();
}

export async function renderStoryImage(
  src: string,
  layers: StoryLayer[],
  media: StoryMediaTransform | null = null,
  width = STORY_EXPORT_WIDTH,
  height = STORY_EXPORT_HEIGHT,
  quality = 0.9
): Promise<Blob> {
  const image = await loadImage(src);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("El navegador no permite componer la imagen.");
  ctx.fillStyle = "#0e0e10";
  ctx.fillRect(0, 0, width, height);
  if (media) {
    drawBlurredBackdrop(ctx, image, width, height);
    drawContained(ctx, image, width, height, media);
  } else {
    drawCover(ctx, image, width, height);
  }
  for (const layer of layers) drawLayer(ctx, layer, width, height);
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("No se pudo generar la imagen final."))),
      "image/jpeg",
      quality
    );
  });
}

export async function renderStoryPoster(
  src: string,
  layers: StoryLayer[],
  media: StoryMediaTransform | null = null
): Promise<Blob> {
  return renderStoryImage(src, layers, media, STORY_POSTER_WIDTH, STORY_POSTER_HEIGHT, 0.84);
}

export function blobToFile(blob: Blob, name: string): File {
  return new File([blob], name, { type: blob.type || "image/jpeg" });
}

export { HIGHLIGHTS };
