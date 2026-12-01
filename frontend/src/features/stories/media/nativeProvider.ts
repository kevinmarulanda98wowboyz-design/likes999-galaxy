/**
 * Proveedor Android (Capacitor). Habla con el plugin `GriidMedia`, que consulta
 * MediaStore: enumera fotos y videos, sus álbumes, miniaturas y duración sin
 * abrir el archivo completo. Si el puente no existe, declara la capacidad como
 * no disponible en vez de fingir una galería.
 */
import {
  permissionFromPlatform,
  sortRecent
} from "./paging.ts";
import type { Album, Capabilities, ListPage, ListQuery, MediaItem, MediaProvider, PermissionState } from "./types.ts";

type PluginResult<T> = T | { error?: string };

type Bridge = {
  isAvailable?: () => Promise<{ available: boolean }>;
  permission?: () => Promise<{ state: string }>;
  requestPermission?: () => Promise<{ state: string }>;
  albums?: () => Promise<{ albums: Album[] }>;
  list?: (options: { albumId?: string; cursor?: string | null; limit?: number }) => Promise<{
    items: MediaItem[];
    cursor?: string | null;
    hasMore?: boolean;
  }>;
  getFile?: (options: { id: string }) => Promise<{ base64: string; mime: string; name: string }>;
  copyToCache?: (options: { id: string }) => Promise<{ path: string; mime: string; name: string; size: number }>;
  release?: (options: { ids?: string[] }) => Promise<void>;
};

function bridge(): Bridge | null {
  const capacitor = (window as unknown as { Capacitor?: { isNativePlatform?: () => boolean; Plugins?: Record<string, unknown> } })
    .Capacitor;
  if (!capacitor?.isNativePlatform?.()) return null;
  return (capacitor.Plugins?.GriidMedia as Bridge) ?? null;
}

export function nativeBridgeAvailable(): boolean {
  return bridge() !== null;
}

export function createNativeProvider(): MediaProvider {
  const plugin = () => bridge();

  return {
    id: "native",
    capabilities(): Capabilities {
      if (!nativeBridgeAvailable()) {
        return {
          browse: false,
          albums: false,
          thumbnails: false,
          liveUpdates: false,
          reason: "La app nativa de GRIID no está instalada en este dispositivo."
        };
      }
      return { browse: true, albums: true, thumbnails: true, liveUpdates: true };
    },
    async permission(): Promise<PermissionState> {
      const api = plugin();
      if (!api?.permission) return "unsupported";
      const result = (await api.permission()) as PluginResult<{ state: string }>;
      return permissionFromPlatform((result as { state?: string })?.state);
    },
    async requestPermission(): Promise<PermissionState> {
      const api = plugin();
      if (!api?.requestPermission) return "unsupported";
      const result = (await api.requestPermission()) as PluginResult<{ state: string }>;
      return permissionFromPlatform((result as { state?: string })?.state);
    },
    async albums(): Promise<Album[]> {
      const api = plugin();
      if (!api?.albums) return [];
      const result = (await api.albums()) as PluginResult<{ albums: Album[] }>;
      return (result as { albums?: Album[] })?.albums ?? [];
    },
    async list(query: ListQuery): Promise<ListPage> {
      const api = plugin();
      if (!api?.list) return { items: [], cursor: null, hasMore: false };
      const result = (await api.list({ albumId: query.albumId, cursor: query.cursor, limit: query.limit })) as PluginResult<{
        items: MediaItem[];
        cursor?: string | null;
        hasMore?: boolean;
      }>;
      const items = (result as { items?: MediaItem[] })?.items ?? [];
      return {
        // El orden final lo decide el cliente: MediaStore puede devolver por bucket.
        items: sortRecent(items).map((item) => ({ ...item, seconds: item.kind === "video" ? item.seconds ?? null : null })),
        cursor: (result as { cursor?: string | null })?.cursor ?? null,
        hasMore: Boolean((result as { hasMore?: boolean })?.hasMore)
      };
    },
    async toFile(item: MediaItem): Promise<File> {
      const api = plugin();
      if (!api) throw new Error("La app nativa no está disponible.");
      const convert = (window as unknown as { Capacitor?: { convertFileSrc?: (path: string) => string } })
        .Capacitor?.convertFileSrc;
      // Preferido: el plugin copia a su almacenamiento privado y el WebView la
      // descarga por streaming. Base64 queda solo como respaldo de versiones viejas.
      if (api.copyToCache && convert) {
        const result = await api.copyToCache({ id: item.id });
        const response = await fetch(convert(result.path));
        const blob = await response.blob();
        return new File([blob], result.name || item.name, { type: result.mime || blob.type });
      }
      if (!api.getFile) throw new Error("La app nativa no puede leer esa pieza.");
      const result = await api.getFile({ id: item.id });
      const binary = atob(result.base64);
      const bytes = new Uint8Array(binary.length);
      for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
      return new File([bytes], result.name || item.name, { type: result.mime || (item.kind === "video" ? "video/mp4" : "image/jpeg") });
    },
    release(itemIds?: string[]): void {
      void plugin()?.release?.({ ids: itemIds });
    }
  };
}
