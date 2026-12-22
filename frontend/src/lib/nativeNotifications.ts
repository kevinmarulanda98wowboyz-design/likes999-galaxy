import { registerPlugin } from "@capacitor/core";
import { NATIVE_APP } from "./api";

export type NativePermission = "granted" | "denied" | "prompt" | "unsupported";
export type NativePermissionKey = "notifications" | "media" | "microphone";

export type NativePermissionStatus = {
  notifications: NativePermission;
  media: NativePermission | "partial";
  microphone: NativePermission;
  missing: NativePermissionKey[];
};

type NativePermissionsPlugin = {
  status(): Promise<NativePermissionStatus>;
  request(options?: { permissions?: NativePermissionKey[] }): Promise<NativePermissionStatus>;
  openSettings(): Promise<void>;
  notify(options: {
    id: number;
    title: string;
    body: string;
    link: string;
    kind?: string;
    sound: boolean;
  }): Promise<{ ok: boolean; id: number }>;
  getPending(): Promise<{ link?: string }>;
  addListener(
    eventName: "notificationAction",
    listener: (event: { link: string }) => void
  ): Promise<{ remove: () => Promise<void> }>;
};

const GriidPermissions = registerPlugin<NativePermissionsPlugin>("GriidPermissions");

const ALL_GRANTED: NativePermissionStatus = {
  notifications: "granted",
  media: "granted",
  microphone: "granted",
  missing: []
};

export async function nativePermissionStatus(): Promise<NativePermissionStatus> {
  if (!NATIVE_APP) return ALL_GRANTED;
  try {
    return await GriidPermissions.status();
  } catch {
    return ALL_GRANTED;
  }
}

export async function requestNativePermissions(
  permissions?: NativePermissionKey[]
): Promise<NativePermissionStatus> {
  if (!NATIVE_APP) return ALL_GRANTED;
  try {
    return await GriidPermissions.request(permissions ? { permissions } : undefined);
  } catch {
    return nativePermissionStatus();
  }
}

export async function openNativePermissionSettings(): Promise<void> {
  if (!NATIVE_APP) return;
  try {
    await GriidPermissions.openSettings();
  } catch {
    // El ajuste del sistema puede no existir en un WebView de escritorio.
  }
}

export async function nativeNotificationPermission(): Promise<NativePermission> {
  if (!NATIVE_APP) return "unsupported";
  const status = await nativePermissionStatus();
  return status.notifications;
}

export async function ensureNativeNotificationPermission(): Promise<boolean> {
  if (!NATIVE_APP) return false;
  const before = await nativePermissionStatus();
  if (before.notifications === "granted") return true;
  const after = await requestNativePermissions(["notifications"]);
  return after.notifications === "granted";
}

function soundEnabled(): boolean {
  try {
    return localStorage.getItem("griid.notify.sound") !== "off";
  } catch {
    return true;
  }
}

function notificationId(key: string): number {
  let hash = 0;
  for (let index = 0; index < key.length; index += 1) {
    hash = (hash * 31 + key.charCodeAt(index)) | 0;
  }
  return (Math.abs(hash) % 2147483646) + 1;
}

export async function showNativeNotification(
  key: string,
  title: string,
  body: string,
  link: string,
  kind = ""
): Promise<boolean> {
  if (!NATIVE_APP) return false;
  if ((await nativeNotificationPermission()) !== "granted") return false;
  try {
    await GriidPermissions.notify({
      id: notificationId(key),
      title: title || "GRIID",
      body: body || "",
      link,
      kind,
      sound: soundEnabled()
    });
    return true;
  } catch {
    return false;
  }
}

export async function listenNativeNotificationClicks(
  onOpen: (link: string) => void
): Promise<() => void> {
  if (!NATIVE_APP) return () => undefined;
  try {
    const handle = await GriidPermissions.addListener("notificationAction", (event) => {
      if (event.link) onOpen(event.link);
    });
    void GriidPermissions.getPending().then((pending) => {
      if (pending.link) onOpen(pending.link);
    }).catch(() => undefined);
    return () => {
      void handle.remove();
    };
  } catch {
    return () => undefined;
  }
}
