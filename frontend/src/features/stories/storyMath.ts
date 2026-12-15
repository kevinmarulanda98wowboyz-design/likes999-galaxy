/**
 * Geometría y texto del estudio de historias (M121). Lógica pura: la usan el
 * editor, el visor y las pruebas de Node.
 */

export const STORY_MAX_FRAGMENT_SECONDS = 30;
export const STORY_MIN_FRAGMENT_SECONDS = 3;
export const STORY_DEFAULT_FRAGMENT_SECONDS = 15;

export type StoryMusicSelection = {
  track_id: string;
  title: string;
  artists: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number | null;
  preview_url: string;
  preview_available: boolean;
};

/** Progreso legible de una cola de historias; nunca inventa un total. */
export function queueProgress(done: number, total: number): string {
  const safeTotal = Math.max(0, Math.trunc(total));
  if (safeTotal === 0) return "";
  const safeDone = Math.min(Math.max(0, Math.trunc(done)), safeTotal);
  return `${safeDone} de ${safeTotal}`;
}

export function formatSeconds(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const total = Math.max(0, Math.round(value));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** Ventana válida dentro de la pista. El servidor la vuelve a recortar. */
export function clampSegment(
  duration: number | null,
  start: number,
  end: number,
  max = STORY_MAX_FRAGMENT_SECONDS,
  min = STORY_MIN_FRAGMENT_SECONDS
): { start: number; end: number } {
  const total = duration && duration > 0 ? duration : null;
  const safeMax = Math.max(min, Math.min(max, total ?? max));
  let from = Number.isFinite(start) ? Math.max(0, start) : 0;
  if (total) from = Math.min(from, Math.max(0, total - min));
  let to = Number.isFinite(end) ? end : from + STORY_DEFAULT_FRAGMENT_SECONDS;
  if (to <= from) to = from + Math.min(STORY_DEFAULT_FRAGMENT_SECONDS, safeMax);
  if (to - from > safeMax) to = from + safeMax;
  if (total) to = Math.min(to, total);
  if (to - from < min) {
    to = Math.min(total ?? from + min, from + min);
    from = Math.max(0, to - min);
  }
  return { start: Math.round(from * 10) / 10, end: Math.round(to * 10) / 10 };
}

/** Mueve la ventana sin cambiar su duración, dentro de la pista. */
export function slideSegment(
  duration: number | null,
  start: number,
  end: number,
  delta: number
): { start: number; end: number } {
  const length = Math.max(0, end - start);
  const total = duration && duration > 0 ? duration : length;
  const nextStart = Math.min(Math.max(0, start + delta), Math.max(0, total - length));
  return { start: round(nextStart), end: round(nextStart + length) };
}

function round(value: number): number {
  return Math.round(value * 10) / 10;
}

/**
 * ``aspect-ratio`` CSS de una imagen real. Sin dimensiones no se inventa una
 * proporción: el componente mide al cargar.
 */
export function aspectRatio(width: number | null, height: number | null): string | null {
  if (!width || !height || width <= 0 || height <= 0) return null;
  return `${Math.round(width)} / ${Math.round(height)}`;
}

/** Fondo difuminado: la misma imagen, ampliada, sin CDN ni color inventado. */
export function backdropStyle(url: string): { backgroundImage: string } | undefined {
  const clean = (url || "").trim();
  if (!clean) return undefined;
  return { backgroundImage: `url("${clean.replace(/"/g, "%22")}")` };
}

export type StoryMediaTransform = { scale: number; x: number; y: number };

export const STORY_MEDIA_MIN_SCALE = 0.5;
export const STORY_MEDIA_MAX_SCALE = 3;
export const DEFAULT_STORY_MEDIA: StoryMediaTransform = { scale: 1, x: 0, y: 0 };

/** Limita zoom y desplazamiento a valores que el lienzo y el export comparten. */
export function clampStoryMedia(input?: Partial<StoryMediaTransform> | null): StoryMediaTransform {
  const scale = Number(input?.scale);
  const x = Number(input?.x);
  const y = Number(input?.y);
  return {
    scale: Number.isFinite(scale)
      ? Math.min(STORY_MEDIA_MAX_SCALE, Math.max(STORY_MEDIA_MIN_SCALE, scale))
      : 1,
    x: Number.isFinite(x) ? Math.min(0.75, Math.max(-0.75, x)) : 0,
    y: Number.isFinite(y) ? Math.min(0.75, Math.max(-0.75, y)) : 0
  };
}

export function isDefaultStoryMedia(media?: StoryMediaTransform | null): boolean {
  const value = clampStoryMedia(media);
  return value.scale === 1 && value.x === 0 && value.y === 0;
}

/** Transformación CSS para el contenedor del medio; el fondo difuminado queda detrás. */
export function storyMediaStyle(media?: StoryMediaTransform | null): { transform?: string } {
  const value = clampStoryMedia(media);
  if (isDefaultStoryMedia(value)) return {};
  return {
    transform: `translate(${(value.x * 100).toFixed(2)}%, ${(value.y * 100).toFixed(2)}%) scale(${value.scale.toFixed(4)})`
  };
}

export function musicTagLabel(music: StoryMusicSelection | null): string {
  if (!music) return "";
  const title = music.title.trim() || "Pista sin título";
  const artists = music.artists.trim();
  return artists ? `${title} · ${artists}` : title;
}

/** Un fragmento elegido cuenta como "música puesta" solo con pista y ventana. */
export function hasPlayableSelection(music: StoryMusicSelection | null): boolean {
  return Boolean(music && music.track_id && music.end_seconds > music.start_seconds);
}

export function canPublishStory(input: {
  mediaKey: string;
  uploading: boolean;
  publishing: boolean;
  musicConfigured: boolean;
  music: StoryMusicSelection | null;
}): boolean {
  if (!input.mediaKey || input.uploading || input.publishing) return false;
  // Si el editor permitió elegir música, el backend la revalida; sin
  // proveedor configurado no se publica una historia con música a medias.
  if (input.music && !input.musicConfigured) return false;
  return true;
}
