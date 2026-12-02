/**
 * Acceso a la galería real del dispositivo.
 *
 * La web no tiene una API de galería: el estándar solo permite elegir
 * archivos con `<input type="file">`. Chromium de escritorio añade la
 * File System Access API, que permite **enumerar** una carpeta con permiso
 * explícito del usuario; ahí sí se pueden pintar álbumes reales.
 * En Android/iOS esa API no existe, así que el selector usa el diálogo del
 * sistema y la cuadrícula solo muestra lo que el usuario eligió.
 */
const IMAGE = /^image\//;
const VIDEO = /^video\//;

type DirectoryHandleLike = {
  name: string;
  values(): AsyncIterableIterator<{
    kind: "file" | "directory";
    name: string;
    getFile?: () => Promise<File>;
    values?: () => AsyncIterableIterator<unknown>;
  }>;
};

export function canBrowseFolders(): boolean {
  return typeof (window as unknown as { showDirectoryPicker?: unknown }).showDirectoryPicker === "function";
}

export type FolderEntry = { file: File; album: string };

/** Lee hasta `limit` archivos de una carpeta elegida por el usuario. */
export async function readFolder(limit = 120): Promise<FolderEntry[]> {
  const picker = (window as unknown as { showDirectoryPicker?: (options?: unknown) => Promise<DirectoryHandleLike> })
    .showDirectoryPicker;
  if (!picker) throw new Error("La plataforma no permite abrir carpetas.");
  const root = await picker({ mode: "read" });
  const result: FolderEntry[] = [];

  const walk = async (dir: DirectoryHandleLike, album: string, depth: number) => {
    for await (const entry of dir.values()) {
      if (result.length >= limit) return;
      if (entry.kind === "file" && entry.getFile) {
        const file = await entry.getFile();
        if (IMAGE.test(file.type) || VIDEO.test(file.type)) result.push({ file, album });
      } else if (entry.kind === "directory" && depth < 2 && entry.values) {
        await walk(entry as unknown as DirectoryHandleLike, album ? `${album}/${entry.name}` : entry.name, depth + 1);
      }
    }
  };

  await walk(root, "", 0);
  return result;
}

/** Duración real de un video local, en segundos. `null` si no se puede medir. */
export function videoSeconds(url: string): Promise<number | null> {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    video.preload = "metadata";
    video.muted = true;
    video.playsInline = true;
    video.src = url;
    video.onloadedmetadata = () => {
      const value = Number.isFinite(video.duration) ? Math.round(video.duration) : null;
      video.src = "";
      resolve(value);
    };
    video.onerror = () => {
      video.src = "";
      resolve(null);
    };
  });
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds)) return "";
  const safe = Math.max(0, Math.round(seconds));
  return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
}
