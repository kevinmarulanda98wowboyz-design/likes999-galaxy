import { apiRequest, NATIVE_APP } from "./api";

export type AppUpdate = {
  versionCode: number;
  versionName: string;
  url: string;
  notes?: string;
  mandatory?: boolean;
};

export const CURRENT_VERSION_CODE = Number(import.meta.env.VITE_APP_VERSION_CODE || 0);
export const CURRENT_VERSION_NAME = String(import.meta.env.VITE_APP_VERSION_NAME || "dev");

type UpdaterPlugin = {
  getInfo?: () => Promise<{ versionCode: number; versionName: string }>;
  install: (options: { url: string; versionName?: string }) => Promise<unknown>;
};

let currentVersion: { versionCode: number; versionName: string } | null = null;

function updaterPlugin(): UpdaterPlugin | null {
  if (!NATIVE_APP) return null;
  const plugins = (window as unknown as {
    Capacitor?: { Plugins?: { GriidUpdater?: UpdaterPlugin } };
  }).Capacitor?.Plugins;
  return plugins?.GriidUpdater ?? null;
}

async function readCurrentVersion(): Promise<{ versionCode: number; versionName: string }> {
  if (currentVersion) return currentVersion;
  const plugin = updaterPlugin();
  if (plugin?.getInfo) {
    try {
      const info = await plugin.getInfo();
      if (Number.isFinite(Number(info.versionCode)) && Number(info.versionCode) > 0) {
        currentVersion = {
          versionCode: Number(info.versionCode),
          versionName: String(info.versionName || info.versionCode)
        };
        return currentVersion;
      }
    } catch {
      /* cae al valor compilado */
    }
  }
  const fallback = { versionCode: CURRENT_VERSION_CODE, versionName: CURRENT_VERSION_NAME };
  // No se cachea un cero: el puente nativo puede tardar en registrarse y el
  // siguiente intento debe volver a preguntar por la versión instalada.
  if (fallback.versionCode > 0) currentVersion = fallback;
  return fallback;
}

export async function fetchAppUpdate(signal?: AbortSignal): Promise<AppUpdate | null> {
  const current = await readCurrentVersion();
  if (current.versionCode <= 0) return null;
  try {
    const data = await apiRequest<AppUpdate>(`/v2/app-update.json?ts=${Date.now()}`, {
      root: true,
      cache: "no-store",
      signal
    });
    if (!data || !Number.isFinite(Number(data.versionCode))) return null;
    if (Number(data.versionCode) <= current.versionCode) return null;
    if (typeof data.url !== "string" || !data.url.startsWith("https://")) return null;
    return {
      ...data,
      versionCode: Number(data.versionCode),
      versionName: String(data.versionName || data.versionCode)
    };
  } catch {
    return null;
  }
}

export async function installAppUpdate(update: AppUpdate): Promise<void> {
  const plugin = updaterPlugin();
  if (plugin) {
    await plugin.install({ url: update.url, versionName: update.versionName });
    return;
  }
  window.open(update.url, "_blank", "noopener,noreferrer");
}
