import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { installTranslationGuard } from "./lib/translationGuard";
import { installZoomGuard } from "./lib/zoomGuard";
import "./styles/tokens/tokens.css";
import "./styles/theme.css";

installTranslationGuard();
installZoomGuard();

if ("serviceWorker" in navigator) {
  void navigator.serviceWorker
    .register(`${import.meta.env.BASE_URL}sw.js`, { scope: import.meta.env.BASE_URL })
    .catch(() => undefined);
}

const bootStarted = Date.now();

function BootReady() {
  useEffect(() => {
    const wait = Math.max(0, 500 - (Date.now() - bootStarted));
    const timer = window.setTimeout(() => {
      if (document.documentElement.dataset.bootError === "true") return;
      document.documentElement.dataset.ready = "true";
      window.dispatchEvent(new Event("griid:app-mounted"));
    }, wait);
    return () => window.clearTimeout(timer);
  }, []);
  return null;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
    <BootReady />
  </StrictMode>
);
