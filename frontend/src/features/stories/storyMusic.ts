/**
 * Musica de historias sin backend propio.
 *
 * iTunes Search API es el proveedor principal (CORS, catalogo grande, preview
 * de 30 s). Deezer queda como respaldo. Los resultados se cachean 24 h en
 * memoria y en localStorage para que la segunda busqueda sea instantanea.
 */

export type MusicProvider = "itunes" | "deezer";

export type StoryTrack = {
  id: string;
  title: string;
  artist: string;
  artwork: string;
  previewUrl: string;
  store: string;
  provider: MusicProvider;
  durationMs: number;
};

export type StoryAudio = {
  provider: MusicProvider;
  trackId: string;
  previewUrl: string;
  startMs: number;
  title: string;
  artist: string;
  artwork: string;
  store: string;
};

export type MusicSearchResult = {
  tracks: StoryTrack[];
  provider: MusicProvider;
  cached: boolean;
};

export const STORY_AUDIO_CLIP_MS = 15_000;
export const MUSIC_CACHE_TTL_MS = 24 * 60 * 60 * 1000;
const CACHE_PREFIX = "griid.story.music.v1:";
const memory = new Map<string, { at: number; result: MusicSearchResult }>();

function cacheKey(query: string): string {
  return `${CACHE_PREFIX}${query.trim().toLowerCase()}`;
}

function readCache(query: string): MusicSearchResult | null {
  const key = cacheKey(query);
  const hit = memory.get(key);
  if (hit && Date.now() - hit.at < MUSIC_CACHE_TTL_MS) {
    return { ...hit.result, cached: true };
  }
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { at: number; result: MusicSearchResult };
    if (!parsed || Date.now() - parsed.at >= MUSIC_CACHE_TTL_MS) {
      window.localStorage.removeItem(key);
      return null;
    }
    memory.set(key, parsed);
    return { ...parsed.result, cached: true };
  } catch {
    return null;
  }
}

function writeCache(query: string, result: MusicSearchResult) {
  const key = cacheKey(query);
  const payload = { at: Date.now(), result };
  memory.set(key, payload);
  try {
    window.localStorage.setItem(key, JSON.stringify(payload));
  } catch {
    // Sin almacenamiento la cache en memoria sigue funcionando.
  }
}

async function fetchJson<T>(url: string): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(url, { signal: controller.signal, credentials: "omit" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return (await response.json()) as T;
  } finally {
    window.clearTimeout(timer);
  }
}

function itunesTracks(data: unknown): StoryTrack[] {
  const results = (data as { results?: Array<Record<string, unknown>> })?.results ?? [];
  return results
    .filter((item) => typeof item.previewUrl === "string" && item.previewUrl)
    .map((item) => ({
      id: String(item.trackId ?? item.collectionId ?? ""),
      title: String(item.trackName ?? "Pista sin título"),
      artist: String(item.artistName ?? "Artista no informado"),
      artwork: String(item.artworkUrl100 ?? "").replace("100x100", "300x300"),
      previewUrl: String(item.previewUrl),
      store: String(item.trackViewUrl ?? ""),
      provider: "itunes" as const,
      durationMs: 30_000
    }))
    .filter((item) => item.id && item.previewUrl);
}

async function searchItunes(query: string): Promise<StoryTrack[]> {
  const url = `https://itunes.apple.com/search?term=${encodeURIComponent(query)}&media=music&limit=25&country=ES`;
  return itunesTracks(await fetchJson<unknown>(url));
}

function deezerTracks(data: unknown): StoryTrack[] {
  const results = (data as { data?: Array<Record<string, unknown>> })?.data ?? [];
  return results
    .filter((item) => typeof item.preview === "string" && item.preview)
    .map((item) => {
      const artist = item.artist as { name?: string } | undefined;
      const album = item.album as { cover_medium?: string } | undefined;
      return {
        id: String(item.id ?? ""),
        title: String(item.title ?? "Pista sin título"),
        artist: String(artist?.name ?? "Artista no informado"),
        artwork: String(album?.cover_medium ?? ""),
        previewUrl: String(item.preview),
        store: String(item.link ?? ""),
        provider: "deezer" as const,
        durationMs: 30_000
      };
    })
    .filter((item) => item.id && item.previewUrl);
}

async function searchDeezer(query: string): Promise<StoryTrack[]> {
  const url = `https://api.deezer.com/search?q=${encodeURIComponent(query)}&limit=25`;
  return deezerTracks(await fetchJson<unknown>(url));
}

/** Busca primero en iTunes; si falla o no hay resultados, cae a Deezer. */
export async function searchStoryTracks(query: string): Promise<MusicSearchResult> {
  const clean = query.trim();
  if (clean.length < 3) return { tracks: [], provider: "itunes", cached: false };
  const cached = readCache(clean);
  if (cached) return cached;
  try {
    const tracks = await searchItunes(clean);
    if (tracks.length) {
      const result: MusicSearchResult = { tracks, provider: "itunes", cached: false };
      writeCache(clean, result);
      return result;
    }
  } catch {
    // El respaldo decide; no se inventa un resultado.
  }
  try {
    const tracks = await searchDeezer(clean);
    const result: MusicSearchResult = { tracks, provider: "deezer", cached: false };
    writeCache(clean, result);
    return result;
  } catch {
    return { tracks: [], provider: "deezer", cached: false };
  }
}

export function audioFromTrack(track: StoryTrack, startMs = 0): StoryAudio {
  return {
    provider: track.provider,
    trackId: track.id,
    previewUrl: track.previewUrl,
    startMs: Math.max(0, Math.min(30_000 - STORY_AUDIO_CLIP_MS, Math.round(startMs))),
    title: track.title,
    artist: track.artist,
    artwork: track.artwork,
    store: track.store
  };
}

export function audioWindowMs(audio: StoryAudio | null | undefined): { start: number; end: number } {
  const start = Math.max(0, Math.min(30_000, Number(audio?.startMs) || 0));
  return { start, end: Math.min(30_000, start + STORY_AUDIO_CLIP_MS) };
}

export function formatMs(ms: number): string {
  const total = Math.max(0, Math.round(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export function trackLabel(track: Pick<StoryTrack, "title" | "artist"> | null | undefined): string {
  if (!track) return "";
  return track.artist ? `${track.title} · ${track.artist}` : track.title;
}
