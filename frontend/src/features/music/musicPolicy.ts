import type { MusicTrack } from "../../lib/api";

export type LicenseBadge = { label: string; tone: "ok" | "credit" | "muted" };

/** Etiqueta legible de la licencia. No inventa permisos: los lee del backend. */
export function licenseBadge(track: MusicTrack | null | undefined): LicenseBadge {
  if (!track) return { label: "Sin licencia", tone: "muted" };
  if (track.allowed === false) {
    return { label: "No disponible para uso comercial", tone: "muted" };
  }
  const name = track.license?.name || track.license?.id || "";
  if (!name) return { label: "Licencia sin verificar", tone: "muted" };
  if (track.credit_required) return { label: `${name} · requiere crédito`, tone: "credit" };
  return { label: `${name} · uso comercial`, tone: "ok" };
}

/** Linea de credito exacta que entrego el proveedor, sin reescribirla. */
export function creditText(track: MusicTrack | null | undefined): string {
  if (!track || !track.credit_required) return "";
  return track.credit_line || "";
}

export function providerLabel(provider: string): string {
  if (provider === "uncommon_ear") return "Uncommon Ear";
  if (provider === "epidemic_sound") return "Epidemic Sound";
  return "Biblioteca no configurada";
}

/** Un preview no es el archivo original: la interfaz lo dice explicitamente. */
export function playbackHint(track: MusicTrack | null | undefined): string {
  if (!track) return "";
  if (!track.preview_available) return "El proveedor no ofrece reproducción para esta pista.";
  if (track.original_available) return "Reproduciendo una previsualización.";
  return "Solo hay previsualización; el archivo original no está disponible.";
}
