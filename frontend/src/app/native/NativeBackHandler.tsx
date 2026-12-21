import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { NATIVE_APP } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { isRootPath, parentPath } from "./backNavigation";

/**
 * Android hardware back: never closes the app from an internal screen.
 * It walks history, falls back to the logical parent, and only Home/auth
 * screens require a second press to exit.
 */
export function NativeBackHandler() {
  const navigate = useNavigate();
  const location = useLocation();
  const { push } = useToast();
  const lastBackAt = useRef(0);

  useEffect(() => {
    if (!NATIVE_APP) return;
    let active = true;
    let remove: (() => void) | undefined;

    void import("@capacitor/app").then(({ App }) => {
      if (!active) return;
      void App.addListener("backButton", ({ canGoBack }) => {
        const active = document.activeElement as HTMLElement | null;
        if (active && (active.tagName === "INPUT" || active.tagName === "TEXTAREA" || active.isContentEditable)) {
          active.blur();
          return;
        }

        const historyIndex = (window.history.state as { idx?: number } | null)?.idx ?? 0;
        const atRoot = isRootPath(location.pathname);

        if (atRoot) {
          const now = Date.now();
          if (now - lastBackAt.current < 2000) {
            void App.exitApp();
            return;
          }
          lastBackAt.current = now;
          push("Presiona atrás otra vez para salir.", "info");
          return;
        }

        if (canGoBack || historyIndex > 0) {
          navigate(-1);
          return;
        }

        navigate(parentPath(location.pathname), { replace: true });
      }).then((listener) => {
        remove = () => void listener.remove();
      }).catch(() => {
        // Si el plugin no está disponible, no se bloquea el resto de la app.
      });
    }).catch(() => {
      // El manejador nativo es opcional en builds sin el plugin.
    });

    return () => {
      active = false;
      remove?.();
    };
  }, [location.pathname, navigate, push]);

  return null;
}
