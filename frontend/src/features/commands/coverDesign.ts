export type CoverPaletteId = "amber" | "coral" | "violet" | "cyan" | "emerald" | "midnight" | "blue" | "rose";
export type CoverFontId = "grotesk" | "manrope" | "outfit" | "serif" | "mono";
export type CoverAlign = "left" | "center";

export type CoverDesign = {
  text: string;
  subtitle: string;
  palette: CoverPaletteId;
  font: CoverFontId;
  align: CoverAlign;
};

export type CoverPalette = {
  id: CoverPaletteId;
  name: string;
  from: string;
  to: string;
  ink: string;
  muted: string;
};

export type CoverFont = {
  id: CoverFontId;
  name: string;
  sample: string;
  family: string;
};

export const COVER_WIDTH = 1200;
export const COVER_HEIGHT = 630;

export const COVER_PALETTES: CoverPalette[] = [
  { id: "amber", name: "Ámbar", from: "#F6C86B", to: "#DF8A2E", ink: "#1A1206", muted: "rgba(26, 18, 6, .72)" },
  { id: "coral", name: "Coral", from: "#FF8A80", to: "#C62847", ink: "#FFFFFF", muted: "rgba(255, 255, 255, .78)" },
  { id: "violet", name: "Violeta", from: "#9B7BFF", to: "#4C1D95", ink: "#FFFFFF", muted: "rgba(255, 255, 255, .78)" },
  { id: "cyan", name: "Cian", from: "#67E8F9", to: "#0E7490", ink: "#062A33", muted: "rgba(6, 42, 51, .72)" },
  { id: "emerald", name: "Esmeralda", from: "#6EE7B7", to: "#047857", ink: "#052E22", muted: "rgba(5, 46, 34, .72)" },
  { id: "midnight", name: "Medianoche", from: "#374151", to: "#0B0C0E", ink: "#FFFFFF", muted: "rgba(255, 255, 255, .72)" },
  { id: "blue", name: "Azul", from: "#60A5FA", to: "#1D4ED8", ink: "#FFFFFF", muted: "rgba(255, 255, 255, .78)" },
  { id: "rose", name: "Rosa", from: "#FDA4AF", to: "#9F1239", ink: "#FFFFFF", muted: "rgba(255, 255, 255, .78)" }
];

export const COVER_FONTS: CoverFont[] = [
  { id: "grotesk", name: "Space Grotesk", sample: "Aa", family: '"Space Grotesk", "Outfit", sans-serif' },
  { id: "manrope", name: "Manrope", sample: "Aa", family: '"Manrope", system-ui, sans-serif' },
  { id: "outfit", name: "Outfit", sample: "Aa", family: '"Outfit", "Manrope", sans-serif' },
  { id: "serif", name: "Georgia", sample: "Aa", family: 'Georgia, "Times New Roman", serif' },
  { id: "mono", name: "Mono", sample: "Aa", family: 'ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace' }
];

export function coverPalette(id: CoverPaletteId): CoverPalette {
  return COVER_PALETTES.find((item) => item.id === id) ?? COVER_PALETTES[0];
}

export function coverFontFamily(id: CoverFontId): string {
  return COVER_FONTS.find((item) => item.id === id)?.family ?? COVER_FONTS[0].family;
}

export async function prepareCoverFonts(): Promise<void> {
  if (!document.fonts) return;
  await Promise.all([
    document.fonts.load('700 64px "Manrope"'),
    document.fonts.load('700 64px "Space Grotesk"'),
    document.fonts.load('700 64px "Outfit"')
  ]).catch(() => undefined);
  await document.fonts.ready;
}

function wrapLines(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const words = text.replace(/\s+/g, " ").trim().split(" ").filter(Boolean);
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

function fitTitle(
  ctx: CanvasRenderingContext2D,
  text: string,
  family: string,
  maxWidth: number,
  maxLines: number
): { size: number; lines: string[]; lineHeight: number } {
  for (let size = 88; size >= 44; size -= 2) {
    ctx.font = `700 ${size}px ${family}`;
    const lines = wrapLines(ctx, text, maxWidth);
    if (lines.length <= maxLines && lines.every((line) => ctx.measureText(line).width <= maxWidth)) {
      return { size, lines, lineHeight: size * 1.08 };
    }
  }
  ctx.font = `700 44px ${family}`;
  return { size: 44, lines: wrapLines(ctx, text, maxWidth).slice(0, maxLines), lineHeight: 47.5 };
}

function fitLine(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string {
  if (ctx.measureText(text).width <= maxWidth) return text;
  let value = text;
  while (value.length > 1 && ctx.measureText(`${value}…`).width > maxWidth) {
    value = value.slice(0, -1);
  }
  return `${value.trimEnd()}…`;
}

function circle(ctx: CanvasRenderingContext2D, x: number, y: number, radius: number, color: string) {
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fillStyle = color;
  ctx.fill();
}

export function drawCommandCover(
  canvas: HTMLCanvasElement,
  design: CoverDesign,
  categoryLabel: string
): void {
  const width = canvas.width || COVER_WIDTH;
  const height = canvas.height || COVER_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const palette = coverPalette(design.palette);
  const family = coverFontFamily(design.font);
  const title = design.text.trim() || "Comando de la comunidad";
  const subtitle = design.subtitle.trim();
  const pad = 78;
  const centered = design.align === "center";
  const textX = centered ? width / 2 : pad;

  const background = ctx.createLinearGradient(0, 0, width, height);
  background.addColorStop(0, palette.from);
  background.addColorStop(1, palette.to);
  ctx.fillStyle = background;
  ctx.fillRect(0, 0, width, height);

  ctx.save();
  ctx.globalAlpha = 0.12;
  circle(ctx, width * 0.88, height * 0.12, 180, palette.ink);
  circle(ctx, width * 1.02, height * 0.92, 290, palette.ink);
  ctx.globalAlpha = 0.08;
  circle(ctx, width * 0.72, height * 0.8, 92, palette.ink);
  ctx.restore();

  ctx.save();
  ctx.globalAlpha = 0.18;
  ctx.strokeStyle = palette.ink;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(width * 0.62, 0);
  ctx.lineTo(width * 0.4, height);
  ctx.stroke();
  ctx.restore();

  const eyebrow = `${categoryLabel.toUpperCase()}  ·  GRIID COMANDOS`;
  ctx.font = `700 22px "Manrope", system-ui, sans-serif`;
  ctx.fillStyle = palette.muted;
  ctx.textAlign = centered ? "center" : "left";
  ctx.textBaseline = "top";
  ctx.fillText(eyebrow, textX, 72);

  const titleLayout = fitTitle(ctx, title, family, width - pad * 2 - 80, 3);
  ctx.font = `700 ${titleLayout.size}px ${family}`;
  ctx.fillStyle = palette.ink;
  ctx.textBaseline = "top";
  const subtitleSize = 30;
  const subtitleGap = subtitle ? 22 : 0;
  const blockHeight = titleLayout.lines.length * titleLayout.lineHeight;
  const totalHeight = blockHeight + (subtitle ? subtitleGap + subtitleSize : 0);
  let y = (height - totalHeight) / 2 + 8;

  ctx.shadowColor = "rgba(0, 0, 0, .12)";
  ctx.shadowBlur = 18;
  ctx.shadowOffsetY = 4;
  titleLayout.lines.forEach((line, index) => {
    ctx.fillText(line, textX, y + index * titleLayout.lineHeight);
  });
  ctx.shadowColor = "transparent";
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;

  if (subtitle) {
    y += blockHeight + subtitleGap;
    ctx.font = `500 ${subtitleSize}px "Manrope", system-ui, sans-serif`;
    ctx.fillStyle = palette.muted;
    ctx.fillText(fitLine(ctx, subtitle, width - pad * 2 - 80), textX, y);
  }

  ctx.save();
  ctx.globalAlpha = 0.4;
  ctx.strokeStyle = palette.ink;
  ctx.lineWidth = 2;
  ctx.beginPath();
  if (centered) {
    ctx.moveTo(width / 2 - 31, height - 88);
    ctx.lineTo(width / 2 + 31, height - 88);
  } else {
    ctx.moveTo(pad, height - 88);
    ctx.lineTo(pad + 62, height - 88);
  }
  ctx.stroke();
  ctx.restore();

  ctx.font = `700 19px "Manrope", system-ui, sans-serif`;
  ctx.fillStyle = palette.muted;
  ctx.fillText("GRIID · COMANDOS", textX, height - 68);
}

export async function renderCommandCover(design: CoverDesign, categoryLabel: string): Promise<Blob> {
  await prepareCoverFonts();
  const canvas = document.createElement("canvas");
  canvas.width = COVER_WIDTH;
  canvas.height = COVER_HEIGHT;
  drawCommandCover(canvas, design, categoryLabel);
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("No se pudo generar la portada."))),
      "image/jpeg",
      0.92
    );
  });
}
