/**
 * Autoguardado del editor en IndexedDB. Guarda el archivo y las capas para
 * recuperar el borrador si se cierra la pestaña. Sin red y sin datos de otros.
 */

import type { StoryAudio } from "./storyMusic";
import type { StoryLayer } from "./storyLayers";
import type { StoryMediaTransform } from "./storyMath";

const DB_NAME = "griid-story-drafts";
const STORE = "drafts";
const VERSION = 1;

export type StoryDraft = {
  id: string;
  file: Blob | null;
  fileName: string;
  fileType: string;
  kind: "image" | "video";
  album: string;
  layers: StoryLayer[];
  audio: StoryAudio | null;
  media?: StoryMediaTransform;
  updatedAt: number;
};

function openDb(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === "undefined") return Promise.resolve(null);
  return new Promise((resolve) => {
    const request = indexedDB.open(DB_NAME, VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE, { keyPath: "id" });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => resolve(null);
  });
}

export async function saveDraft(draft: StoryDraft): Promise<void> {
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    const tx = db.transaction(STORE, "readwrite");
    const store = tx.objectStore(STORE);
    const current = store.get(draft.id);
    current.onsuccess = () => {
      const previous = current.result as StoryDraft | undefined;
      store.put({ ...previous, ...draft, file: draft.file ?? previous?.file ?? null });
    };
    tx.oncomplete = () => resolve();
    tx.onerror = () => resolve();
    tx.onabort = () => resolve();
  });
  db.close();
}

export async function loadDraft(id: string): Promise<StoryDraft | null> {
  const db = await openDb();
  if (!db) return null;
  const value = await new Promise<StoryDraft | null>((resolve) => {
    const tx = db.transaction(STORE, "readonly");
    const request = tx.objectStore(STORE).get(id);
    request.onsuccess = () => resolve((request.result as StoryDraft) ?? null);
    request.onerror = () => resolve(null);
  });
  db.close();
  return value;
}

export async function loadLatestDraft(): Promise<StoryDraft | null> {
  const db = await openDb();
  if (!db) return null;
  const value = await new Promise<StoryDraft | null>((resolve) => {
    const tx = db.transaction(STORE, "readonly");
    const request = tx.objectStore(STORE).getAll();
    request.onsuccess = () => {
      const rows = (request.result as StoryDraft[]) ?? [];
      rows.sort((left, right) => right.updatedAt - left.updatedAt);
      resolve(rows[0] ?? null);
    };
    request.onerror = () => resolve(null);
  });
  db.close();
  return value;
}

export async function clearDraft(id: string): Promise<void> {
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).delete(id);
    tx.oncomplete = () => resolve();
    tx.onerror = () => resolve();
  });
  db.close();
}

export async function clearDrafts(): Promise<void> {
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).clear();
    tx.oncomplete = () => resolve();
    tx.onerror = () => resolve();
  });
  db.close();
}
