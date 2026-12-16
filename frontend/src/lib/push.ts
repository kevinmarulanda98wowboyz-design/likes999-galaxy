import { api, type Notification as AppNotification } from "./api";
import { appPath } from "./navigation";

const ICON = `${import.meta.env.BASE_URL}assets/stitch/griid-app-icon-1024.png`;
const BADGE = `${import.meta.env.BASE_URL}assets/stitch/griid-mark.png`;

export type PushState = {
  supported: boolean;
  permission: NotificationPermission | "unsupported";
  subscribed: boolean;
  serverEnabled: boolean;
  publicKey: string;
};

export type PushResult = { ok: boolean; message: string; state: PushState };

function unsupportedState(): PushState {
  return {
    supported: false,
    permission: "unsupported",
    subscribed: false,
    serverEnabled: false,
    publicKey: ""
  };
}

export function pushSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    "Notification" in window &&
    "serviceWorker" in navigator &&
    "PushManager" in window
  );
}

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = window.atob(base64);
  const output = new Uint8Array(new ArrayBuffer(raw.length));
  for (let index = 0; index < raw.length; index += 1) {
    output[index] = raw.charCodeAt(index);
  }
  return output;
}

async function registration(): Promise<ServiceWorkerRegistration | null> {
  if (!pushSupported()) return null;
  try {
    await navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`, {
      scope: import.meta.env.BASE_URL
    });
    return await navigator.serviceWorker.ready;
  } catch {
    return null;
  }
}

async function currentSubscription(): Promise<PushSubscription | null> {
  const reg = await registration();
  if (!reg) return null;
  try {
    return await reg.pushManager.getSubscription();
  } catch {
    return null;
  }
}

export async function getPushState(): Promise<PushState> {
  if (!pushSupported()) return unsupportedState();
  let subscribed = false;
  let serverEnabled = false;
  let publicKey = "";
  try {
    const sub = await currentSubscription();
    subscribed = Boolean(sub);
  } catch {
    subscribed = false;
  }
  try {
    const key = await api.pushKey();
    serverEnabled = Boolean(key.enabled);
    publicKey = key.public_key || "";
  } catch {
    serverEnabled = false;
  }
  return {
    supported: true,
    permission: Notification.permission,
    subscribed,
    serverEnabled,
    publicKey
  };
}

export async function isPushSubscribed(): Promise<boolean> {
  if (!pushSupported()) return false;
  return Boolean(await currentSubscription());
}

export async function enablePush(): Promise<PushResult> {
  if (!pushSupported()) {
    return {
      ok: false,
      message: "Este navegador no admite notificaciones push.",
      state: unsupportedState()
    };
  }
  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    return {
      ok: false,
      message: "El permiso de notificaciones quedó bloqueado. Actívalo en los ajustes del navegador.",
      state: await getPushState()
    };
  }
  const key = await api.pushKey();
  if (!key.enabled || !key.public_key) {
    return {
      ok: false,
      message: "El servidor todavía no tiene las claves de push configuradas.",
      state: await getPushState()
    };
  }
  const reg = await registration();
  if (!reg) {
    return {
      ok: false,
      message: "No se pudo registrar el service worker de GRIID.",
      state: await getPushState()
    };
  }
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(key.public_key)
    });
  }
  const raw = sub.toJSON();
  if (!raw.endpoint || !raw.keys?.p256dh || !raw.keys?.auth) {
    return {
      ok: false,
      message: "El navegador devolvió una suscripción incompleta.",
      state: await getPushState()
    };
  }
  await api.pushSubscribe({
    endpoint: raw.endpoint,
    p256dh: raw.keys.p256dh,
    auth: raw.keys.auth
  });
  return {
    ok: true,
    message: "Notificaciones activadas en este dispositivo.",
    state: await getPushState()
  };
}

export async function disablePush(): Promise<void> {
  if (!pushSupported()) return;
  const sub = await currentSubscription();
  if (!sub) return;
  try {
    await api.pushUnsubscribe({ endpoint: sub.endpoint });
  } catch {
    // La suscripción local se borra igualmente.
  }
  await sub.unsubscribe();
}

export async function syncPushSubscription(): Promise<void> {
  if (!pushSupported() || Notification.permission !== "granted") return;
  const sub = await currentSubscription();
  if (!sub) return;
  const raw = sub.toJSON();
  if (!raw.endpoint || !raw.keys?.p256dh || !raw.keys?.auth) return;
  try {
    await api.pushSubscribe({
      endpoint: raw.endpoint,
      p256dh: raw.keys.p256dh,
      auth: raw.keys.auth
    });
  } catch {
    // Si la sesión aún no está lista, el siguiente montaje lo reintenta.
  }
}

export function showLocalNotification(
  item: AppNotification,
  onOpen: () => void
): boolean {
  if (!("Notification" in window) || Notification.permission !== "granted") return false;
  try {
    const notice = new Notification(item.title || "GRIID", {
      body: item.body || "",
      icon: ICON,
      badge: BADGE,
      tag: item.id,
      data: { link: appPath(item.link, "/notificaciones") },
      silent: false
    });
    notice.onclick = () => {
      window.focus();
      onOpen();
      notice.close();
    };
    return true;
  } catch {
    return false;
  }
}
