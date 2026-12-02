import type { CapacitorConfig } from "@capacitor/cli";

/**
 * APK de GRIID: envuelve el mismo bundle que sirve la web (`/v2/`).
 * - `appId` es el identificador real de la app (no credenciales).
 * - `androidScheme: https` mantiene el origen seguro que exigen la sesión y el CSRF.
 * - `server.url` solo se usa en desarrollo (`LIKES999_CAP_SERVER`); en producción
 *   la APK carga los assets locales.
 */
const serverUrl = process.env.LIKES999_CAP_SERVER;

const config: CapacitorConfig = {
  appId: "online.griid.storiestest",
  appName: "GRIID Stories Test",
  webDir: "dist",
  android: {
    allowMixedContent: false,
    webContentsDebuggingEnabled: false
  },
  // La APK sirve sus assets en https://localhost. El backend no comparte origen
  // ni envía cabeceras CORS, así que `api.ts` usa la URL absoluta del backend y
  // CapacitorHttp ejecuta la petición de forma nativa (sin CORS), con el tarro
  // de cookies gestionado por la propia app. Nada de esto toca el backend.
  server: serverUrl ? { url: serverUrl, cleartext: false } : undefined,
  plugins: {
    SplashScreen: { launchAutoHide: true },
    CapacitorHttp: { enabled: true },
    CapacitorCookies: { enabled: true }
  }
};

export default config;
