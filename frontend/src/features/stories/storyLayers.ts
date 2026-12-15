/**
 * Modelo de capas de una historia.
 *
 * Las coordenadas son fracciones del lienzo (0..1), la escala es relativa y la
 * rotacion va en radianes. Editor, exportador y visor usan exactamente esta
 * geometria; no hay `left/top` que se desincronice del gesto.
 */

export type StoryLayerKind = "text" | "sticker" | "time" | "location";
export type StoryAlign = "left" | "center" | "right";

type StoryLayerBase = {
  id: string;
  x: number;
  y: number;
  scale: number;
  rotate: number;
};

export type TextLayer = StoryLayerBase & {
  kind: "text";
  text: string;
  style: 0 | 1 | 2;
  highlight: number;
  align: StoryAlign;
};

export type StickerLayer = StoryLayerBase & {
  kind: "sticker";
  sticker: string;
};

export type TimeLayer = StoryLayerBase & { kind: "time" };

export type LocationLayer = StoryLayerBase & {
  kind: "location";
  label: string;
};

export type StoryLayer = TextLayer | StickerLayer | TimeLayer | LocationLayer;

export const MAX_LAYERS = 20;
export const MAX_TEXT = 240;
export const MIN_SCALE = 0.35;
export const MAX_SCALE = 4;
export const MIN_X = -0.2;
export const MAX_X = 1.2;

export const HIGHLIGHTS = [
  "none",
  "rgba(0,0,0,.62)",
  "#FFFFFF",
  "#E5605A",
  "#8B5CF6",
  "linear-gradient(135deg,#F6C86B,#E5605A)",
  "linear-gradient(135deg,#4FB8E8,#8B5CF6)"
] as const;

export const TEXT_STYLES = ["sans", "serif", "mono"] as const;

export const STICKERS = {
  reacciones: ["❤️", "🔥", "😂", "😮", "👏", "💯", "✨", "🙌"],
  ff: ["🎮", "🔫", "🏆", "⚡", "🎯", "🛡️", "🚁", "💎"],
  formas: ["📍", "🕐", "🌡️", "#️⃣", "➡️", "⭐"]
} as const;

export function clamp(value: number, min: number, max: number): number {
  if (!Number.isFinite(value)) return min;
  return Math.min(max, Math.max(min, value));
}

export function round(value: number, digits = 3): number {
  const factor = 10 ** digits;
  return Math.round(value * factor) / factor;
}

function idFor(prefix: string): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `${prefix}-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function base(x = 0.5, y = 0.5): StoryLayerBase {
  return { id: idFor("layer"), x, y, scale: 1, rotate: 0 };
}

export function addTextLayer(layers: StoryLayer[], text: string): StoryLayer[] {
  const clean = text.replace(/\s+/g, " ").trim().slice(0, MAX_TEXT);
  if (!clean || layers.length >= MAX_LAYERS) return layers;
  return [
    ...layers,
    {
      ...base(0.12, 0.44),
      kind: "text",
      text: clean,
      style: 0,
      highlight: 0,
      align: "left"
    }
  ];
}

export function addStickerLayer(layers: StoryLayer[], sticker: string): StoryLayer[] {
  if (!sticker || layers.length >= MAX_LAYERS) return layers;
  return [...layers, { ...base(0.5, 0.6), kind: "sticker", sticker: sticker.slice(0, 16) }];
}

export function addTimeLayer(layers: StoryLayer[]): StoryLayer[] {
  if (layers.length >= MAX_LAYERS) return layers;
  return [...layers, { ...base(0.5, 0.14), kind: "time" }];
}

export function addLocationLayer(layers: StoryLayer[], label: string): StoryLayer[] {
  const clean = label.replace(/\s+/g, " ").trim().slice(0, 80);
  if (!clean || layers.length >= MAX_LAYERS) return layers;
  return [...layers, { ...base(0.5, 0.82), kind: "location", label: clean }];
}

export function updateLayer(
  layers: StoryLayer[],
  id: string,
  patch: Partial<Pick<StoryLayerBase, "x" | "y" | "scale" | "rotate">>
): StoryLayer[] {
  return layers.map((layer) => {
    if (layer.id !== id) return layer;
    return {
      ...layer,
      x: round(clamp(patch.x ?? layer.x, MIN_X, MAX_X)),
      y: round(clamp(patch.y ?? layer.y, MIN_X, MAX_X)),
      scale: round(clamp(patch.scale ?? layer.scale, MIN_SCALE, MAX_SCALE)),
      rotate: round(clamp(patch.rotate ?? layer.rotate, -Math.PI * 2, Math.PI * 2))
    };
  });
}

export function cycleHighlight(layers: StoryLayer[], id: string): StoryLayer[] {
  return layers.map((layer) =>
    layer.id === id && layer.kind === "text"
      ? { ...layer, highlight: (layer.highlight + 1) % HIGHLIGHTS.length }
      : layer
  );
}

export function cycleStyle(layers: StoryLayer[], id: string): StoryLayer[] {
  return layers.map((layer) =>
    layer.id === id && layer.kind === "text"
      ? { ...layer, style: ((layer.style + 1) % TEXT_STYLES.length) as 0 | 1 | 2 }
      : layer
  );
}

export function cycleAlign(layers: StoryLayer[], id: string): StoryLayer[] {
  const next: Record<StoryAlign, StoryAlign> = {
    left: "center",
    center: "right",
    right: "left"
  };
  return layers.map((layer) =>
    layer.id === id && layer.kind === "text" ? { ...layer, align: next[layer.align] } : layer
  );
}

export function setText(layers: StoryLayer[], id: string, text: string): StoryLayer[] {
  const clean = text.replace(/\s+/g, " ").slice(0, MAX_TEXT);
  return layers.map((layer) =>
    layer.id === id && layer.kind === "text" ? { ...layer, text: clean } : layer
  );
}

export function removeLayer(layers: StoryLayer[], id: string): StoryLayer[] {
  return layers.filter((layer) => layer.id !== id);
}

export function raiseLayer(layers: StoryLayer[], id: string, direction: "front" | "back"): StoryLayer[] {
  const index = layers.findIndex((layer) => layer.id === id);
  if (index < 0) return layers;
  const next = [...layers];
  const [target] = next.splice(index, 1);
  if (direction === "front") next.push(target);
  else next.unshift(target);
  return next;
}

/** Convierte datos del servidor en capas seguras; descarta basura y acota. */
export function normalizeLayers(raw: unknown): StoryLayer[] {
  if (!Array.isArray(raw)) return [];
  const layers: StoryLayer[] = [];
  const seen = new Set<string>();
  for (const entry of raw.slice(0, MAX_LAYERS)) {
    if (!entry || typeof entry !== "object") continue;
    const value = entry as Record<string, unknown>;
    const id = String(value.id || "").slice(0, 64);
    if (!id || seen.has(id)) continue;
    const kind = String(value.kind || "");
    const geometry = {
      id,
      x: round(clamp(Number(value.x ?? 0.5), MIN_X, MAX_X)),
      y: round(clamp(Number(value.y ?? 0.5), MIN_X, MAX_X)),
      scale: round(clamp(Number(value.scale ?? 1), MIN_SCALE, MAX_SCALE)),
      rotate: round(clamp(Number(value.rotate ?? 0), -Math.PI * 2, Math.PI * 2))
    };
    if (kind === "text") {
      const text = String(value.text || "").replace(/\s+/g, " ").trim().slice(0, MAX_TEXT);
      if (!text) continue;
      layers.push({
        ...geometry,
        kind,
        text,
        style: Math.min(2, Math.max(0, Math.trunc(Number(value.style ?? 0)))) as 0 | 1 | 2,
        highlight: Math.min(
          HIGHLIGHTS.length - 1,
          Math.max(0, Math.trunc(Number(value.highlight ?? 0)))
        ),
        align: value.align === "left" || value.align === "right" ? value.align : "center"
      });
    } else if (kind === "sticker") {
      const sticker = String(value.sticker || "").slice(0, 16);
      if (sticker) layers.push({ ...geometry, kind, sticker });
    } else if (kind === "time") {
      layers.push({ ...geometry, kind });
    } else if (kind === "location") {
      const label = String(value.label || "").replace(/\s+/g, " ").trim().slice(0, 80);
      if (label) layers.push({ ...geometry, kind, label });
    }
    seen.add(id);
  }
  return layers;
}

/** Transformacion comun del editor y del visor. */
export function layerTransform(layer: StoryLayer, width: number, height: number): string {
  return `translate(${layer.x * width}px, ${layer.y * height}px) rotate(${layer.rotate}rad) scale(${layer.scale})`;
}
