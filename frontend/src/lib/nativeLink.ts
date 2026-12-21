import { NATIVE_APP } from "./api.ts";

export const SSO_CODE_EVENT = "griid:sso-code";

type LinkPayload = { code?: string; url?: string };

type LinkPlugin = {
  getPending: () => Promise<LinkPayload>;
  addListener: (
    event: "ssoCode",
    callback: (payload: LinkPayload) => void
  ) => Promise<unknown>;
};

let started = false;

function linkPlugin(): LinkPlugin | null {
  if (!NATIVE_APP) return null;
  const plugins = (window as unknown as {
    Capacitor?: { Plugins?: { GriidLink?: LinkPlugin } };
  }).Capacitor?.Plugins;
  return plugins?.GriidLink ?? null;
}

function applyCode(payload: LinkPayload | null | undefined) {
  const code = String(payload?.code || "").trim();
  if (!code) return;
  try {
    localStorage.setItem(
      "sso:pending",
      JSON.stringify({ code, redirect: "", at: Date.now() })
    );
  } catch {
    /* sin almacenamiento: el evento en memoria sigue funcionando */
  }
  window.dispatchEvent(
    new CustomEvent(SSO_CODE_EVENT, { detail: { code, url: payload?.url || "" } })
  );
}

export function startNativeLinkListener() {
  if (!NATIVE_APP || started) return;
  started = true;
  let attempts = 0;
  const connect = () => {
    const plugin = linkPlugin();
    if (!plugin) {
      if (attempts++ < 12) window.setTimeout(connect, 800);
      return;
    }
    if (typeof plugin.addListener === "function") {
      try {
        const subscription = plugin.addListener("ssoCode", applyCode);
        if (subscription && typeof subscription.catch === "function") {
          subscription.catch(() => undefined);
        }
      } catch {
        /* el puente puede no soportar listeners en esta versión */
      }
    }
    if (typeof plugin.getPending === "function") {
      try {
        const pending = plugin.getPending();
        if (pending && typeof pending.then === "function") {
          pending.then(applyCode).catch(() => undefined);
        }
      } catch {
        /* sin enlace pendiente */
      }
    }
  };
  connect();
}
