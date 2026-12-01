/** Lógica pura del listado: paginado, orden y selección. */
import type { MediaItem } from "./types.ts";

export const PAGE_SIZE = 60;

/** Más reciente primero; empate por nombre para que el orden sea estable. */
export function sortRecent(items: MediaItem[]): MediaItem[] {
  return [...items].sort((left, right) => {
    if (right.modified !== left.modified) return right.modified - left.modified;
    return left.name.localeCompare(right.name);
  });
}

/** Une páginas sin duplicados y sin perder el orden de llegada. */
export function mergePages(current: MediaItem[], incoming: MediaItem[]): MediaItem[] {
  const seen = new Set(current.map((item) => item.id));
  return [...current, ...incoming.filter((item) => !seen.has(item.id))];
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return "";
  const safe = Math.round(seconds);
  return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
}

/** Alterna una pieza respetando el máximo y el orden de selección. */
export function toggleSelection(selected: string[], id: string, max: number): string[] {
  if (selected.includes(id)) return selected.filter((entry) => entry !== id);
  if (selected.length >= max) return selected;
  return [...selected, id];
}

/** Posición 1..N de una pieza seleccionada; `0` si no lo está. */
export function selectionOrder(selected: string[], id: string): number {
  const index = selected.indexOf(id);
  return index < 0 ? 0 : index + 1;
}

/** Un permiso parcial solo se reporta como tal si además hay algo visible. */
export function permissionFromPlatform(raw: string | null | undefined): "granted" | "partial" | "denied" | "prompt" | "unsupported" {
  switch ((raw || "").toLowerCase()) {
    case "granted":
    case "limited":
      return raw?.toLowerCase() === "limited" ? "partial" : "granted";
    case "partial":
    case "partial_access":
      return "partial";
    case "denied":
    case "restricted":
      return "denied";
    case "prompt":
    case "unknown":
      return "prompt";
    default:
      return "unsupported";
  }
}
