/**
 * Convierte un enlace guardado por el backend a una ruta del SPA.
 *
 * Las notificaciones antiguas guardan `/v2/...`; el frontend vive en la raiz.
 * Quitar solo el prefijo mantiene `/v2/u/7` como `/u/7` y `/v2` como `/`.
 */
export function appPath(link?: string | null, fallback = "/"): string {
  if (!link) return fallback;
  const path = link.replace(/^\/v2(?=\/|$)/, "") || "/";
  return path.startsWith("/") ? path : `/${path}`;
}
