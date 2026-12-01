/** Contrato de acceso a medios, independiente de la plataforma. */
export type MediaKind = "image" | "video";

export type MediaItem = {
  id: string;
  kind: MediaKind;
  /** URI reproducible (`content://` en Android, `blob:` en web). */
  uri: string;
  /** Miniatura ya optimizada; nunca el archivo completo. */
  thumbUri: string;
  name: string;
  /** Milisegundos desde epoch. */
  modified: number;
  /** Segundos reales de video; `null` en imágenes o si no se conoce. */
  seconds: number | null;
  album: string;
  width: number;
  height: number;
};

export type Album = { id: string; name: string; count: number };

export type PermissionState = "granted" | "partial" | "denied" | "prompt" | "unsupported";

export type Capabilities = {
  /** Enumera la galería del dispositivo (MediaStore / File System Access). */
  browse: boolean;
  /** Álbumes/colecciones reales. */
  albums: boolean;
  /** Miniatura separada del original. */
  thumbnails: boolean;
  /** Notificación de cambios del dispositivo. */
  liveUpdates: boolean;
  /** Motivo legible cuando `browse` es false. */
  reason?: string;
};

export type ListQuery = { albumId?: string; cursor?: string | null; limit?: number };
export type ListPage = { items: MediaItem[]; cursor: string | null; hasMore: boolean };

export interface MediaProvider {
  readonly id: "native" | "web";
  capabilities(): Capabilities;
  permission(): Promise<PermissionState>;
  requestPermission(): Promise<PermissionState>;
  albums(): Promise<Album[]>;
  list(query: ListQuery): Promise<ListPage>;
  /** Materializa una pieza como `File` para subirla (no se usa al pintar). */
  toFile(item: MediaItem): Promise<File>;
  /** Libera miniaturas/cachés del proveedor. */
  release(itemIds?: string[]): void;
}
