import { nativeBridgeAvailable, createNativeProvider } from "./nativeProvider.ts";
import { createWebProvider } from "./webProvider.ts";
import type { MediaProvider } from "./types.ts";

export * from "./types.ts";
export * from "./paging.ts";

/**
 * Elige el proveedor: nativo cuando existe la app Android con el plugin,
 * web en cualquier otro caso. La UI consulta `capabilities()` y muestra el
 * estado real, sin prometer una galería que la plataforma no da.
 */
export function currentProvider(): MediaProvider {
  return nativeBridgeAvailable() ? createNativeProvider() : createWebProvider();
}
