/**
 * Proveedor web: el navegador no expone la galería. Solo hay dos capacidades
 * reales: elegir archivos con el diálogo del sistema y, en Chromium de
 * escritorio, enumerar una carpeta con permiso explícito del usuario.
 * La cuadrícula muestra únicamente lo elegido; nunca contenido inventado.
 */
import { canBrowseFolders, readFolder } from "../deviceGallery.ts";
import { mergePages, PAGE_SIZE, sortRecent } from "./paging.ts";
import type { Album, Capabilities, ListPage, ListQuery, MediaItem, MediaProvider, PermissionState } from "./types.ts";

let folderItems: MediaItem[] = [];
const urls = new Map<string, string>();
const files = new Map<string, File>();

export function setFolderItems(entries: { file: File; album: string }[]): MediaItem[] {
  folderItems = sortRecent(
    entries.map((entry, index) => {
      const id = `folder:${entry.album}:${entry.file.name}:${entry.file.lastModified}:${index}`;
      const url = URL.createObjectURL(entry.file);
      urls.set(id, url);
      files.set(id, entry.file);
      return {
        id,
        kind: entry.file.type.startsWith("video") ? "video" : "image",
        uri: url,
        thumbUri: url,
        name: entry.file.name,
        modified: entry.file.lastModified,
        seconds: null,
        album: entry.album,
        width: 0,
        height: 0
      } satisfies MediaItem;
    })
  );
  return folderItems;
}

export function fileFor(id: string): File | null {
  return files.get(id) ?? null;
}

export function createWebProvider(): MediaProvider {
  return {
    id: "web",
    capabilities(): Capabilities {
      const folders = canBrowseFolders();
      return {
        browse: folders,
        albums: folders,
        thumbnails: true,
        liveUpdates: false,
        reason: folders
          ? undefined
          : "Este navegador no permite leer la galería. Elige los archivos con el botón del dispositivo."
      };
    },
    async permission(): Promise<PermissionState> {
      return canBrowseFolders() ? "prompt" : "unsupported";
    },
    async requestPermission(): Promise<PermissionState> {
      if (!canBrowseFolders()) return "unsupported";
      try {
        const entries = await readFolder();
        setFolderItems(entries);
        return entries.length ? "granted" : "denied";
      } catch (reason) {
        const message = reason instanceof Error ? reason.message : "";
        return /abort|cancel/i.test(message) ? "prompt" : "denied";
      }
    },
    async albums(): Promise<Album[]> {
      const names = Array.from(new Set(folderItems.map((item) => item.album).filter(Boolean)));
      return names.map((name) => ({
        id: name,
        name,
        count: folderItems.filter((item) => item.album === name).length
      }));
    },
    async list(query: ListQuery): Promise<ListPage> {
      const source = query.albumId ? folderItems.filter((item) => item.album === query.albumId) : folderItems;
      const offset = query.cursor ? Number.parseInt(query.cursor, 10) || 0 : 0;
      const limit = query.limit ?? PAGE_SIZE;
      const slice = source.slice(offset, offset + limit);
      const next = offset + slice.length;
      return {
        items: mergePages([], slice),
        cursor: next < source.length ? String(next) : null,
        hasMore: next < source.length
      };
    },
    async toFile(item: MediaItem): Promise<File> {
      const file = files.get(item.id);
      if (!file) throw new Error("Esa pieza ya no está disponible: elige la carpeta otra vez.");
      return file;
    },
    release(itemIds?: string[]): void {
      if (!itemIds) {
        urls.forEach((url) => URL.revokeObjectURL(url));
        urls.clear();
        files.clear();
        folderItems = [];
        return;
      }
      for (const id of itemIds) {
        const url = urls.get(id);
        if (url) URL.revokeObjectURL(url);
        urls.delete(id);
        files.delete(id);
      }
      folderItems = folderItems.filter((item) => !itemIds.includes(item.id));
    }
  };
}
