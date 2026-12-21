import "./lib/polyfills";
import { StrictMode } from "react";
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

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);

const bootStarted = Date.now();
let bootRevealed = false;

const revealApp = () => {
  if (bootRevealed) return;
  bootRevealed = true;
  const wait = Math.max(0, 500 - (Date.now() - bootStarted));
  window.setTimeout(() => {
    document.documentElement.dataset.ready = "true";
    window.dispatchEvent(new Event("griid:app-mounted"));
  }, wait);
};

requestAnimationFrame(() => {
  if (document.fonts?.ready) {
    document.fonts.ready.then(revealApp, revealApp);
  } else {
    revealApp();
  }
});
window.setTimeout(revealApp, 8000);
