import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";

export type RemoteAnnouncement = {
  enabled: boolean;
  message: string;
  tone: "info" | "success" | "warning";
  href: string;
};

export type RemoteConfig = {
  version: number;
  features: Record<string, boolean>;
  copy: Record<string, string>;
  theme: Record<string, string>;
  announcement: RemoteAnnouncement;
  links: Record<string, string>;
  update: { min_version_code: number; message: string };
  updated_at?: number;
};

export const DEFAULT_REMOTE_CONFIG: RemoteConfig = {
  version: 1,
  features: {
    stories: true,
    video: true,
    chat: true,
    wallet: true,
    tournaments: true,
    community_tools: true
  },
  copy: {
    "brand.tagline": "TU COMUNIDAD FREE FIRE",
    "nav.inicio": "Inicio",
    "nav.explorar": "Explorar",
    "nav.crear": "Crear",
    "nav.comunidad": "Comunidad",
    "nav.vip": "VIP",
    "home.season": "Temporada 38 • Activa"
  },
  theme: {},
  announcement: { enabled: false, message: "", tone: "info", href: "" },
  links: {
    support: "/soporte",
    vip: "/planes/vip",
    download: "https://griid.online/v2/downloads/griid-galaxy.apk",
    terms: "/derechos"
  },
  update: { min_version_code: 0, message: "" }
};

const CACHE_KEY = "griid.remote-config.v1";
const CACHE_MAX_AGE = 5 * 60 * 1000;

function mergeConfig(base: RemoteConfig, incoming: Partial<RemoteConfig> | null | undefined): RemoteConfig {
  if (!incoming || typeof incoming !== "object") return base;
  return {
    ...base,
    ...incoming,
    features: { ...base.features, ...(incoming.features || {}) },
    copy: { ...base.copy, ...(incoming.copy || {}) },
    theme: { ...base.theme, ...(incoming.theme || {}) },
    links: { ...base.links, ...(incoming.links || {}) },
    announcement: { ...base.announcement, ...(incoming.announcement || {}) },
    update: { ...base.update, ...(incoming.update || {}) }
  };
}

function readCache(): RemoteConfig | null {
  try {
    const raw = window.localStorage.getItem(CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { at?: number; config?: Partial<RemoteConfig> };
    if (!parsed.config || !parsed.at || Date.now() - parsed.at > CACHE_MAX_AGE) return null;
    return mergeConfig(DEFAULT_REMOTE_CONFIG, parsed.config);
  } catch {
    return null;
  }
}

function writeCache(config: RemoteConfig) {
  try {
    window.localStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), config }));
  } catch {
    // Storage can be blocked; the in-memory value is still valid.
  }
}

type RemoteConfigValue = {
  config: RemoteConfig;
  copy: (key: string, fallback: string) => string;
  feature: (key: string, fallback?: boolean) => boolean;
  refresh: () => Promise<void>;
};

const RemoteConfigContext = createContext<RemoteConfigValue>({
  config: DEFAULT_REMOTE_CONFIG,
  copy: (_key, fallback) => fallback,
  feature: (_key, fallback = true) => fallback,
  refresh: async () => undefined
});

export function RemoteConfigProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<RemoteConfig>(() => readCache() ?? DEFAULT_REMOTE_CONFIG);
  const lastFetch = useMemo(() => ({ at: 0 }), []);

  const refresh = useCallback(async () => {
    lastFetch.at = Date.now();
    try {
      const next = mergeConfig(DEFAULT_REMOTE_CONFIG, await api.appConfig());
      setConfig(next);
      writeCache(next);
    } catch {
      // Keep the last known configuration; defaults already rendered.
    }
  }, [lastFetch]);

  useEffect(() => {
    void refresh();
    const onFocus = () => {
      if (Date.now() - lastFetch.at > 30_000) void refresh();
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible" && Date.now() - lastFetch.at > 30_000) void refresh();
    };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [refresh]);

  useEffect(() => {
    const root = document.documentElement;
    const applied: string[] = [];
    for (const [key, value] of Object.entries(config.theme)) {
      if (!/^--[a-z0-9-]+$/.test(key) || typeof value !== "string") continue;
      root.style.setProperty(key, value);
      applied.push(key);
    }
    return () => {
      for (const key of applied) root.style.removeProperty(key);
    };
  }, [config.theme]);

  const value = useMemo<RemoteConfigValue>(() => ({
    config,
    copy: (key, fallback) => config.copy[key] || fallback,
    feature: (key, fallback = true) => config.features[key] ?? fallback,
    refresh
  }), [config, refresh]);

  return <RemoteConfigContext.Provider value={value}>{children}</RemoteConfigContext.Provider>;
}

export function useRemoteConfig(): RemoteConfigValue {
  return useContext(RemoteConfigContext);
}

export function RemoteAnnouncementBanner() {
  const { config } = useRemoteConfig();
  const { enabled, message, tone, href } = config.announcement;
  if (!enabled || !message.trim()) return null;
  const body = href ? <a href={href}>{message}</a> : <span>{message}</span>;
  return (
    <div className={`griid-remote-announcement is-${tone || "info"}`} role="status" data-testid="remote-announcement">
      {body}
    </div>
  );
}
