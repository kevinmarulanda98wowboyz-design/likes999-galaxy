import { Component, StrictMode, useEffect, type ErrorInfo, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { installTranslationGuard } from "./lib/translationGuard";
import { installZoomGuard } from "./lib/zoomGuard";
import { primeMessageSound } from "./lib/messageSound";
import "./styles/tokens/tokens.css";
import "./styles/theme.css";

installTranslationGuard();
installZoomGuard();
window.addEventListener("pointerdown", primeMessageSound, { once: true });

if ("serviceWorker" in navigator) {
  void navigator.serviceWorker
    .register(`${import.meta.env.BASE_URL}sw.js`, { scope: import.meta.env.BASE_URL })
    .catch(() => undefined);
}

type BootBoundaryState = { error: Error | null };

class BootBoundary extends Component<{ children: ReactNode }, BootBoundaryState> {
  state: BootBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): BootBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    const text = `${error.name}: ${error.message}\n${error.stack || ""}\n${info.componentStack || ""}`;
    try {
      localStorage.setItem("griid_last_error", text);
    } catch {
      /* storage may be blocked */
    }
    try {
      document.documentElement.dataset.bootError = "true";
      document.documentElement.dataset.ready = "false";
    } catch {
      /* ignore */
    }
    console.error("[GRIID boot]", text);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <pre
        style={{
          margin: 0,
          minHeight: "100vh",
          padding: 16,
          background: "#050505",
          color: "#ffd76a",
          font: "12px/1.45 monospace",
          whiteSpace: "pre-wrap",
          wordBreak: "break-word"
        }}
      >
        {"Error de inicio\n\n"}
        {this.state.error.name}: {this.state.error.message}
        {"\n\n"}
        {this.state.error.stack}
      </pre>
    );
  }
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
    <BootBoundary>
      <App />
    </BootBoundary>
    <BootReady />
  </StrictMode>
);
