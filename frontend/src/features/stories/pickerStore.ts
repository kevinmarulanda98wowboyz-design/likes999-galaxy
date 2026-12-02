/**
 * Selección de medios compartida entre el selector y el editor.
 * Vive en memoria (los `File` no se pueden serializar) y sobrevive a la
 * navegación entre `/crear/historia` y `/crear/historia/editar`.
 */
export type PickedItem = {
  id: string;
  file: File;
  kind: "image" | "video";
  url: string;
  /** Duración real del video en segundos; `null` si aún no se conoce. */
  seconds: number | null;
  /** Álbum de origen (`""` cuando la plataforma no expone álbumes). */
  album: string;
};

export const MAX_STORY_ITEMS = 10;

let items: PickedItem[] = [];
const listeners = new Set<() => void>();

function emit() {
  listeners.forEach((listener) => listener());
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getItems(): PickedItem[] {
  return items;
}

export function kindOf(file: File): "image" | "video" {
  return file.type.startsWith("video") ? "video" : "image";
}

export function setItems(next: PickedItem[]) {
  items = next.slice(0, MAX_STORY_ITEMS);
  emit();
}

export function addFiles(files: File[], album = ""): { added: number; rejected: number } {
  const usable = files.filter(
    (file) => file.size > 0 && (file.type.startsWith("image/") || file.type.startsWith("video/"))
  );
  const room = MAX_STORY_ITEMS - items.length;
  const accepted = usable.slice(0, Math.max(0, room)).map((file) => ({
    id: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2, 8)}`,
    file,
    kind: kindOf(file),
    url: URL.createObjectURL(file),
    seconds: null,
    album
  }));
  if (accepted.length) {
    items = [...items, ...accepted];
    emit();
  }
  return { added: accepted.length, rejected: usable.length - accepted.length };
}

export function removeItem(id: string) {
  const target = items.find((item) => item.id === id);
  if (target) URL.revokeObjectURL(target.url);
  items = items.filter((item) => item.id !== id);
  emit();
}

export function updateItem(id: string, patch: Partial<Omit<PickedItem, "id">>) {
  items = items.map((item) => (item.id === id ? { ...item, ...patch } : item));
  emit();
}

export function clearItems() {
  items.forEach((item) => URL.revokeObjectURL(item.url));
  items = [];
  emit();
}

export function albums(): string[] {
  return Array.from(new Set(items.map((item) => item.album).filter(Boolean)));
}

/**
 * Selección de la galería nativa: se guarda solo la lista de ids para que
 * volver del editor no la pierda. Nunca guarda archivos ni rutas.
 */
const DEVICE_KEY = "griid.story.device-selection";

export function getDeviceSelection(): string[] {
  try {
    const raw = window.sessionStorage.getItem(DEVICE_KEY);
    const parsed = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === "string") : [];
  } catch {
    return [];
  }
}

export function setDeviceSelection(ids: string[]) {
  try {
    window.sessionStorage.setItem(DEVICE_KEY, JSON.stringify(ids.slice(0, MAX_STORY_ITEMS)));
  } catch {
    /* sin almacenamiento: la selección vive solo en esta pantalla */
  }
}

export function clearDeviceSelection() {
  try {
    window.sessionStorage.removeItem(DEVICE_KEY);
  } catch {
    /* nada que limpiar */
  }
}
