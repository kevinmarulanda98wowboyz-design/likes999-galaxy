/**
 * "Quema" los elementos del editor dentro de la imagen publicada.
 * Solo aplica a fotos: el backend guarda el video tal cual y no transcodifica,
 * así que en video el editor no ofrece superposiciones (se avisa en la UI).
 */
import { paintOrder, wrapLines, type OverlayItem } from "./storyOverlay";

export const CANVAS_WIDTH = 1080;
export const CANVAS_HEIGHT = 1920;

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.decoding = "async";
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("No se pudo leer la imagen."));
    image.src = src;
  });
}

type BakeInput = {
  src: string;
  overlays: OverlayItem[];
  /** Filtro CSS del preview (efectos); `""` si no hay. */
  filter?: string;
};

export async function bakeOverlays({ src, overlays, filter = "" }: BakeInput): Promise<File> {
  const image = await loadImage(src);
  const canvas = document.createElement("canvas");
  canvas.width = CANVAS_WIDTH;
  canvas.height = CANVAS_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("El navegador no permite componer la imagen.");

  // Fondo: la misma imagen ampliada y difuminada que muestra la vista previa.
  ctx.save();
  ctx.filter = "blur(28px) brightness(0.45)";
  ctx.drawImage(image, -80, -80, CANVAS_WIDTH + 160, CANVAS_HEIGHT + 160);
  ctx.restore();

  // Contenido: `object-fit: contain`, igual que `StoryCanvas`.
  const scale = Math.min(CANVAS_WIDTH / image.width, CANVAS_HEIGHT / image.height);
  const width = image.width * scale;
  const height = image.height * scale;
  const dx = (CANVAS_WIDTH - width) / 2;
  const dy = (CANVAS_HEIGHT - height) / 2;
  if (filter) ctx.filter = filter;
  ctx.drawImage(image, dx, dy, width, height);
  ctx.filter = "none";

  for (const item of paintOrder(overlays)) {
    const fontSize = Math.round(item.size * CANVAS_HEIGHT);
    ctx.save();
    ctx.font = `${item.bold ? 700 : 500} ${fontSize}px "Space Grotesk", "Outfit", system-ui, sans-serif`;
    ctx.textBaseline = "middle";
    ctx.textAlign = item.align === "left" ? "left" : item.align === "right" ? "right" : "center";
    ctx.fillStyle = item.color;
    ctx.shadowColor = "rgba(0,0,0,0.55)";
    ctx.shadowBlur = Math.round(fontSize * 0.25);
    const x = item.x * CANVAS_WIDTH;
    const baseY = item.y * CANVAS_HEIGHT;
    const maxChars = Math.max(6, Math.floor((CANVAS_WIDTH * 0.86) / (fontSize * 0.62)));
    const lines = item.kind === "sticker" ? [item.text] : wrapLines(item.text, maxChars);
    const lineHeight = fontSize * 1.18;
    const startY = baseY - ((lines.length - 1) * lineHeight) / 2;
    lines.forEach((line, index) => {
      ctx.fillText(line, x, startY + index * lineHeight);
    });
    ctx.restore();
  }

  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
  if (!blob) throw new Error("No se pudo generar la imagen final.");
  const name = src.startsWith("blob:") ? "historia.jpg" : "historia.jpg";
  return new File([blob], name, { type: "image/jpeg" });
}
