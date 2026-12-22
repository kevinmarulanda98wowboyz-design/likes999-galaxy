import { useCallback, useEffect, useState } from "react";
import { fetchAppUpdate, installAppUpdate, type AppUpdate } from "../../lib/appUpdate";
import { NATIVE_APP } from "../../lib/api";
import { useSwipeDismiss } from "../../lib/swipeDismiss";
import styles from "./UpdateBanner.module.css";

const DISMISS_KEY = "griid:update:dismissed";

export function UpdateBanner() {
  const [update, setUpdate] = useState<AppUpdate | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!NATIVE_APP) return;
    let active = true;
    const controller = new AbortController();
    const check = async (attempt = 0) => {
      const next = await fetchAppUpdate(controller.signal);
      if (!active) return;
      if (!next) {
        // En Android el puente puede registrarse después del primer render.
        if (attempt < 4) window.setTimeout(() => void check(attempt + 1), 1200);
        return;
      }
      let dismissed = 0;
      try {
        dismissed = Number(localStorage.getItem(DISMISS_KEY) || 0);
      } catch {
        dismissed = 0;
      }
      if (!next.mandatory && dismissed >= next.versionCode) return;
      setUpdate(next);
    };
    void check();
    const timer = window.setInterval(() => void check(), 30 * 60 * 1000);
    const onVisible = () => {
      if (document.visibilityState === "visible") void check();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      active = false;
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);

  const dismiss = useCallback(() => {
    if (!update) return;
    try {
      localStorage.setItem(DISMISS_KEY, String(update.versionCode));
    } catch {
      /* sin almacenamiento: se oculta solo en esta sesión */
    }
    setUpdate(null);
  }, [update]);

  const swipe = useSwipeDismiss({ onDismiss: dismiss, disabled: !update || update.mandatory });

  if (!update) return null;

  const install = async () => {
    setBusy(true);
    setError("");
    try {
      await installAppUpdate(update);
    } catch {
      setError("No se pudo iniciar la descarga. Abre griid.online para descargar el APK.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className={`${styles.banner} ${swipe.dragging ? styles.dragging : ""}`.trim()}
      style={swipe.style}
      role="alert"
      aria-live="polite"
      {...swipe.handlers}
      onClickCapture={swipe.onClickCapture}
    >
      <div className={styles.copy}>
        <strong>Actualización disponible · {update.versionName}</strong>
        <span>{update.notes || "Hay una versión nueva de GRIID lista para instalar."}</span>
        {error ? <span className={styles.error}>{error}</span> : null}
      </div>
      <div className={styles.actions}>
        <button type="button" className={styles.install} disabled={busy} onClick={() => void install()}>
          {busy ? "Descargando…" : "Descargar actualización"}
        </button>
        {!update.mandatory ? (
          <button type="button" className={styles.dismiss} onClick={dismiss} aria-label="Ahora no">
            Ahora no
          </button>
        ) : null}
      </div>
    </div>
  );
}
