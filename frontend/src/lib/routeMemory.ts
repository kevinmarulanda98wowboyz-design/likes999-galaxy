const LAST_ROUTE_KEY = "griid:last-route:v1";
const SCROLL_KEY_PREFIX = "griid:scroll-path:v1:";
const MAX_ROUTE_AGE_MS = 30 * 24 * 60 * 60 * 1000;

const TRANSIENT_PREFIXES = ["/entrar", "/registro", "/recuperar", "/r/", "/login-tactico"];

function localStore(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function routePath(pathname: string, search = "", hash = ""): string {
  const path = `${pathname}${search}${hash}`;
  if (!path.startsWith("/") || path.startsWith("//") || path.length > 600) return "";
  return path;
}

function pathnameOf(path: string): string {
  return path.split(/[?#]/, 1)[0] || "/";
}

export function isRestorableRoute(path: string): boolean {
  const normalized = routePath(path);
  if (!normalized) return false;
  const pathname = pathnameOf(normalized);
  return !TRANSIENT_PREFIXES.some((prefix) =>
    prefix.endsWith("/") ? pathname.startsWith(prefix) : pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
}

export function rememberLastRoute(path: string): void {
  const normalized = routePath(path);
  if (!isRestorableRoute(normalized)) return;
  try {
    localStore()?.setItem(LAST_ROUTE_KEY, JSON.stringify({ path: normalized, savedAt: Date.now() }));
  } catch {
    // Storage can be unavailable in private mode; resuming is best-effort.
  }
}

export function readLastRoute(now = Date.now()): string | null {
  try {
    const raw = localStore()?.getItem(LAST_ROUTE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { path?: unknown; savedAt?: unknown };
    if (typeof parsed.path !== "string" || typeof parsed.savedAt !== "number") return null;
    if (now - parsed.savedAt > MAX_ROUTE_AGE_MS) {
      localStore()?.removeItem(LAST_ROUTE_KEY);
      return null;
    }
    return isRestorableRoute(parsed.path) ? parsed.path : null;
  } catch {
    return null;
  }
}

export function scrollKey(path: string): string {
  return `${SCROLL_KEY_PREFIX}${encodeURIComponent(routePath(path))}`;
}

export function rememberRouteScroll(path: string, y: number): void {
  const normalized = routePath(path);
  if (!normalized) return;
  const value = Math.max(0, Math.min(10_000_000, Math.round(y)));
  try {
    localStore()?.setItem(scrollKey(normalized), String(value));
  } catch {
    // Scroll memory is optional.
  }
}

export function readRouteScroll(path: string): number {
  const normalized = routePath(path);
  if (!normalized) return 0;
  try {
    const value = Number(localStore()?.getItem(scrollKey(normalized)) || 0);
    return Number.isFinite(value) ? Math.max(0, value) : 0;
  } catch {
    return 0;
  }
}

let pendingScrollPath: string | null = null;

export function requestScrollRestore(path: string): void {
  const normalized = routePath(path);
  pendingScrollPath = normalized || null;
}

export function consumeScrollRestore(path: string): boolean {
  const normalized = routePath(path);
  if (!normalized || pendingScrollPath !== normalized) return false;
  pendingScrollPath = null;
  return true;
}
