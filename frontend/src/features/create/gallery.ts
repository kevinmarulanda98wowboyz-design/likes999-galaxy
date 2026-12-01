/**
 * Estado de la galeria de publicacion. Funciones puras: el componente solo
 * guarda la lista y delega aqui el orden, la portada y los limites, de modo que
 * la regla se puede probar sin montar React.
 */

export type GalleryItem = {
  id: string;
  file: File;
};

export const MAX_PHOTOS = 10;

export function makeItemId(index: number): string {
  return `photo-${Date.now()}-${index}`;
}

export function addFiles(items: GalleryItem[], files: File[]): GalleryItem[] {
  const free = MAX_PHOTOS - items.length;
  if (free <= 0) return items;
  const accepted = files.filter((file) => file.type.startsWith("image/")).slice(0, free);
  return [
    ...items,
    ...accepted.map((file, index) => ({ id: makeItemId(items.length + index), file }))
  ];
}

export function removeAt(items: GalleryItem[], id: string): GalleryItem[] {
  return items.filter((item) => item.id !== id);
}

/** Mueve un elemento a otra posicion, conservando el resto del orden. */
export function moveTo(items: GalleryItem[], id: string, target: number): GalleryItem[] {
  const from = items.findIndex((item) => item.id === id);
  if (from < 0) return items;
  const clamped = Math.max(0, Math.min(target, items.length - 1));
  if (clamped === from) return items;
  const next = [...items];
  const [moved] = next.splice(from, 1);
  next.splice(clamped, 0, moved);
  return next;
}

/** Lleva la foto a la primera posicion: es la portada de la publicacion. */
export function setCover(items: GalleryItem[], id: string): GalleryItem[] {
  return moveTo(items, id, 0);
}

export function orderedIds(items: GalleryItem[]): string[] {
  return items.map((item) => item.id);
}

export function canAddMore(items: GalleryItem[]): boolean {
  return items.length < MAX_PHOTOS;
}
