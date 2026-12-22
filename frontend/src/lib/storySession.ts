const OPEN_STORY_KEY = "griid:story-open:v1";
const OPEN_STORY_TTL_MS = 10 * 60 * 1000;

type OpenStory = {
  authorId: number;
  storyId: number;
  savedAt: number;
};

function localStore(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function rememberOpenStory(authorId: number, storyId: number): void {
  if (!Number.isFinite(authorId) || !Number.isFinite(storyId)) return;
  const value: OpenStory = { authorId, storyId, savedAt: Date.now() };
  try {
    localStore()?.setItem(OPEN_STORY_KEY, JSON.stringify(value));
  } catch {
    // Reabrir la historia es best-effort.
  }
}

export function readOpenStory(now = Date.now()): { authorId: number; storyId: number } | null {
  try {
    const raw = localStore()?.getItem(OPEN_STORY_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<OpenStory>;
    if (
      typeof parsed.authorId !== "number" ||
      typeof parsed.storyId !== "number" ||
      typeof parsed.savedAt !== "number" ||
      now - parsed.savedAt > OPEN_STORY_TTL_MS
    ) {
      localStore()?.removeItem(OPEN_STORY_KEY);
      return null;
    }
    return { authorId: parsed.authorId, storyId: parsed.storyId };
  } catch {
    return null;
  }
}

export function forgetOpenStory(): void {
  try {
    localStore()?.removeItem(OPEN_STORY_KEY);
  } catch {
    // Sin almacenamiento no hay nada que borrar.
  }
}
