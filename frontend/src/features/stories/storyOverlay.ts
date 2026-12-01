/**
 * Modelo puro de los elementos que se dibujan encima de una historia.
 * Sin DOM: la geometría se expresa en fracciones del lienzo 9:16 para que
 * la vista previa y el resultado publicado coincidan en cualquier pantalla.
 */
export type OverlayAlign = "left" | "center" | "right";

export type OverlayItem = {
  id: string;
  kind: "text" | "sticker";
  text: string;
  /** Posición del centro del elemento, 0..1 sobre el ancho y el alto. */
  x: number;
  y: number;
  /** Tamaño relativo sobre el alto del lienzo (0.03..0.18). */
  size: number;
  color: OverlayColor;
  align: OverlayAlign;
  bold: boolean;
  z: number;
};

/** Paleta del lienzo: blanco/negro más los acentos de marca. */
export const OVERLAY_COLORS = ["#ffffff", "#05070a", "#ffc174", "#f59e0b", "#54ddfc", "#ef4444"] as const;
export type OverlayColor = (typeof OVERLAY_COLORS)[number];

export const STICKERS = ["🔥", "👑", "🎯", "💥", "🛡️", "⭐", "🏆", "😂", "👀", "💀", "🎮", "📸"] as const;

export const MIN_SIZE = 0.03;
export const MAX_SIZE = 0.18;
export const MAX_TEXT = 120;
export const MAX_OVERLAYS = 12;

const ALIGNS: OverlayAlign[] = ["left", "center", "right"];

export function clamp(value: number, min: number, max: number): number {
  if (!Number.isFinite(value)) return min;
  return Math.min(max, Math.max(min, value));
}

function nextZ(items: OverlayItem[]): number {
  return items.reduce((top, item) => Math.max(top, item.z), 0) + 1;
}

export function addText(items: OverlayItem[], text: string): OverlayItem[] {
  const clean = text.replace(/\s+/g, " ").trim().slice(0, MAX_TEXT);
  if (!clean || items.length >= MAX_OVERLAYS) return items;
  return [
    ...items,
    {
      id: `text-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      kind: "text",
      text: clean,
      x: 0.5,
      y: 0.5,
      size: 0.07,
      color: "#ffffff",
      align: "center",
      bold: true,
      z: nextZ(items)
    }
  ];
}

export function addSticker(items: OverlayItem[], sticker: string): OverlayItem[] {
  if (!sticker || items.length >= MAX_OVERLAYS) return items;
  return [
    ...items,
    {
      id: `sticker-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      kind: "sticker",
      text: sticker.slice(0, 8),
      x: 0.5,
      y: 0.62,
      size: 0.1,
      color: "#ffffff",
      align: "center",
      bold: false,
      z: nextZ(items)
    }
  ];
}

export function updateOverlay(
  items: OverlayItem[],
  id: string,
  patch: Partial<Omit<OverlayItem, "id" | "kind">>
): OverlayItem[] {
  return items.map((item) => {
    if (item.id !== id) return item;
    const next = { ...item, ...patch };
    return {
      ...next,
      x: clamp(next.x, 0.05, 0.95),
      y: clamp(next.y, 0.05, 0.95),
      size: clamp(next.size, MIN_SIZE, MAX_SIZE),
      align: ALIGNS.includes(next.align) ? next.align : item.align
    };
  });
}

export function moveOverlay(items: OverlayItem[], id: string, x: number, y: number): OverlayItem[] {
  // El arrastre no debe cambiar el tamaño ni el orden: solo la posición.
  return updateOverlay(items, id, { x, y });
}

export function removeOverlay(items: OverlayItem[], id: string): OverlayItem[] {
  return items.filter((item) => item.id !== id);
}

/** Trae el elemento al frente o lo envía detrás del resto. */
export function raiseOverlay(items: OverlayItem[], id: string, direction: "front" | "back"): OverlayItem[] {
  const ordered = [...items].sort((left, right) => left.z - right.z);
  const index = ordered.findIndex((item) => item.id === id);
  if (index < 0) return items;
  const [target] = ordered.splice(index, 1);
  if (direction === "front") ordered.push(target);
  else ordered.unshift(target);
  return ordered.map((item, position) => ({ ...item, z: position + 1 }));
}

/** Orden de pintado real (menor `z` primero). */
export function paintOrder(items: OverlayItem[]): OverlayItem[] {
  return [...items].sort((left, right) => left.z - right.z);
}

const URL_PATTERN = /^https?:\/\/[^\s<>"']{3,}$/i;

/** Un enlace solo se acepta si es http(s) absoluto; nunca `javascript:`. */
export function normalizeLink(raw: string): string | null {
  const value = raw.trim();
  if (!value) return null;
  return URL_PATTERN.test(value) ? value : null;
}

/** Mención de GRIID: `@usuario` con 3..24 caracteres alfanuméricos o `_`. */
export function normalizeMention(raw: string): string | null {
  const value = raw.trim().replace(/^@/, "");
  return /^[a-zA-Z0-9_]{3,24}$/.test(value) ? `@${value}` : null;
}

/** Ajuste de texto en líneas para el lienzo; pura para poder probarla. */
export function wrapLines(text: string, maxCharsPerLine: number): string[] {
  const limit = Math.max(1, Math.floor(maxCharsPerLine));
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    if (candidate.length <= limit) {
      current = candidate;
      continue;
    }
    if (current) lines.push(current);
    current = word.length > limit ? word.slice(0, limit) : word;
  }
  if (current) lines.push(current);
  return lines;
}
