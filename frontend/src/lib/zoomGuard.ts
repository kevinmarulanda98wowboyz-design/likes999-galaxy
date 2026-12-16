const ZOOM_KEYS = new Set(["+", "-", "="]);

function blockZoomShortcut(event: KeyboardEvent): void {
  if (!(event.ctrlKey || event.metaKey)) return;
  if (ZOOM_KEYS.has(event.key)) event.preventDefault();
}

function blockCtrlWheel(event: WheelEvent): void {
  if (event.ctrlKey || event.metaKey) event.preventDefault();
}

function isCustomZoomSurface(target: EventTarget | null): boolean {
  return target instanceof Element && Boolean(target.closest("[data-pinch-zoom]"));
}

function blockGesture(event: Event): void {
  if (isCustomZoomSurface(event.target)) return;
  event.preventDefault();
}

/**
 * iOS Safari ignora `user-scalable=no`; sus eventos `gesture*` siguen
 * ampliando la pagina. Solo los lienzos marcados con `data-pinch-zoom`
 * conservan la pinza propia; el resto de la app no amplia.
 */
let installed = false;

export function installZoomGuard(): void {
  if (installed || typeof document === "undefined") return;
  installed = true;

  document.addEventListener("keydown", blockZoomShortcut, { capture: true });
  document.addEventListener("wheel", blockCtrlWheel, { passive: false });
  for (const name of ["gesturestart", "gesturechange", "gestureend"]) {
    document.addEventListener(name, blockGesture, { passive: false });
  }
}
