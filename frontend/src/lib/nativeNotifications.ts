import { LocalNotifications } from "@capacitor/local-notifications";
import { NATIVE_APP } from "./api";

export type NativePermission = "granted" | "denied" | "prompt" | "unsupported";

const CHANNEL_ID = "griid_activity";

function normalize(value: string | undefined): NativePermission {
  if (value === "granted" || value === "denied") return value;
  return value ? "prompt" : "unsupported";
}

export async function nativeNotificationPermission(): Promise<NativePermission> {
  if (!NATIVE_APP) return "unsupported";
  try {
    const status = await LocalNotifications.checkPermissions();
    return normalize(status.display);
  } catch {
    return "unsupported";
  }
}

export async function ensureNativeNotificationPermission(): Promise<boolean> {
  if (!NATIVE_APP) return false;
  try {
    let status = await LocalNotifications.checkPermissions();
    if (status.display !== "granted") {
      status = await LocalNotifications.requestPermissions();
    }
    if (status.display !== "granted") return false;
    await LocalNotifications.createChannel({
      id: CHANNEL_ID,
      name: "Mensajes y actividad",
      description: "Mensajes, seguidores, comentarios y avisos de GRIID",
      importance: 5,
      visibility: 1,
      sound: "default",
      vibration: true
    });
    return true;
  } catch {
    return false;
  }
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
  link: string
): Promise<boolean> {
  if (!NATIVE_APP) return false;
  try {
    const permission = await nativeNotificationPermission();
    if (permission !== "granted") return false;
    await LocalNotifications.schedule({
      notifications: [
        {
          id: notificationId(key),
          title: title || "GRIID",
          body: body || "",
          channelId: CHANNEL_ID,
          sound: soundEnabled() ? "default" : undefined,
          silent: !soundEnabled(),
          smallIcon: "ic_stat_griid",
          iconColor: "#F59E0B",
          extra: { link }
        }
      ]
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
    const handle = await LocalNotifications.addListener("localNotificationActionPerformed", (event) => {
      const link = event.notification.extra?.link;
      if (typeof link === "string" && link) onOpen(link);
    });
    return () => {
      void handle.remove();
    };
  } catch {
    return () => undefined;
  }
}
