import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles/tokens/tokens.css";
import "./styles/theme.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);

const announceMount = () => window.dispatchEvent(new Event("griid:app-mounted"));
requestAnimationFrame(() => {
  if (document.fonts?.ready) {
    document.fonts.ready.then(announceMount, announceMount);
  } else {
    announceMount();
  }
});
