import { PushNotifications, type PushNotificationSchema } from "@capacitor/push-notifications";
import { NATIVE_APP, api } from "./api";
import { CURRENT_VERSION_NAME } from "./appUpdate";
import { appPath } from "./navigation";
import { playMessageSound } from "./messageSound";

const TOKEN_KEY = "griid.push.fcm.token";
let currentToken = "";
let listenersReady: Promise<void> | null = null;

function storedToken(): string {
  if (currentToken) return currentToken;
  try {
    currentToken = window.localStorage.getItem(TOKEN_KEY) || "";
  } catch {
    currentToken = "";
  }
  return currentToken;
}

function saveToken(token: string): void {
  currentToken = token;
  try {
    window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    // Sin almacenamiento el token se reenvía en esta sesión igualmente.
  }
}

async function sendToken(token: string): Promise<void> {
  if (!token) return;
  try {
    await api.pushDevice({
      token,
      platform: "android",
      app_version: CURRENT_VERSION_NAME
    });
  } catch {
    // La sesión puede no estar lista todavía; syncNativePush lo reintenta.
  }
}

async function attachListeners(onOpen: (link: string) => void): Promise<void> {
  await PushNotifications.addListener("registration", (event) => {
    if (!event.value) return;
    saveToken(event.value);
    void sendToken(event.value);
  });
  await PushNotifications.addListener("registrationError", () => {
    // Sin google-services.json o sin red no hay token; los avisos locales siguen.
  });
  await PushNotifications.addListener("pushNotificationReceived", (notification: PushNotificationSchema) => {
    const data = notification.data as Record<string, unknown> | undefined;
    playMessageSound(data?.kind === "mensaje" ? "chat" : "notification");
    window.dispatchEvent(new CustomEvent("griid:push-received", { detail: notification.data || {} }));
  });
  await PushNotifications.addListener("pushNotificationActionPerformed", (event) => {
    const data = event.notification?.data as Record<string, unknown> | undefined;
    const link = typeof data?.link === "string" ? data.link : event.notification?.link;
    if (link) onOpen(appPath(link, "/notificaciones"));
  });
}

export async function startNativePush(onOpen: (link: string) => void): Promise<void> {
  if (!NATIVE_APP) return;
  if (!listenersReady) {
    listenersReady = attachListeners(onOpen).catch(() => undefined);
  }
  await listenersReady;
}

type NativePermissionPlugin = {
  fcmReady?: () => Promise<{ ready?: boolean }>;
};

function withTimeout<T>(promise: Promise<T>, ms: number, fallback: T): Promise<T> {
  return new Promise((resolve) => {
    const timer = window.setTimeout(() => resolve(fallback), ms);
    promise.then(
      (value) => {
        window.clearTimeout(timer);
        resolve(value);
      },
      () => {
        window.clearTimeout(timer);
        resolve(fallback);
      }
    );
  });
}

async function nativeFcmReady(): Promise<boolean> {
  try {
    const plugins = (window as unknown as {
      Capacitor?: { Plugins?: Record<string, NativePermissionPlugin> };
    }).Capacitor?.Plugins;
    const plugin = plugins?.GriidPermissions;
    if (typeof plugin?.fcmReady !== "function") return false;
    // En APK viejas el puente no conoce el método y la promesa no se resuelve.
    const result = await withTimeout(plugin.fcmReady(), 1200, { ready: false });
    return Boolean(result?.ready);
  } catch {
    return false;
  }
}

export async function fcmConfigured(): Promise<boolean> {
  if (!NATIVE_APP) return false;
  try {
    const key = await api.pushKey();
    return Boolean(key.fcm_client_enabled) && (await nativeFcmReady());
  } catch {
    return false;
  }
}

export async function registerNativePush(): Promise<{
  ok: boolean;
  remote: boolean;
  message: string;
}> {
  if (!NATIVE_APP) return { ok: false, remote: false, message: "Solo disponible en la app." };
  try {
    const status = await PushNotifications.checkPermissions();
    if (status.receive !== "granted") {
      const requested = await PushNotifications.requestPermissions();
      if (requested.receive !== "granted") {
        return { ok: false, remote: false, message: "Permiso de notificaciones denegado." };
      }
    }
    const remote = await fcmConfigured();
    if (!remote) {
      return {
        ok: true,
        remote: false,
        message: "Avisos locales activos. Actualiza la app para recibirlos también con la app cerrada."
      };
    }
    await PushNotifications.register();
    const token = storedToken();
    if (token) await sendToken(token);
    return {
      ok: true,
      remote: true,
      message: "Notificaciones activadas, incluso con la app cerrada."
    };
  } catch {
    return {
      ok: true,
      remote: false,
      message: "Avisos locales activos. El push remoto no está disponible en esta instalación."
    };
  }
}

export async function syncNativePush(): Promise<void> {
  if (!NATIVE_APP) return;
  try {
    const status = await PushNotifications.checkPermissions();
    if (status.receive !== "granted") return;
    const token = storedToken();
    if (token) {
      await sendToken(token);
      return;
    }
    if (await fcmConfigured()) {
      await PushNotifications.register();
    }
  } catch {
    // La app sigue funcionando con avisos locales y el sondeo en pantalla.
  }
}

export async function unregisterNativePush(): Promise<void> {
  if (!NATIVE_APP) return;
  const token = storedToken();
  if (token) {
    try {
      await api.pushDeviceRemove({ token });
    } catch {
      // El token se borra igualmente del dispositivo.
    }
  }
  if (await fcmConfigured()) {
    try {
      await PushNotifications.unregister();
    } catch {
      // Si Firebase no está configurado no hay nada que desregistrar.
    }
  }
  currentToken = "";
  try {
    window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Sin almacenamiento no queda nada persistido.
  }
}
