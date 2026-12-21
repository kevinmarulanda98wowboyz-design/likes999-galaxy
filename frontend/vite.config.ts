import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

const iife = process.env.LIKES999_IIFE === "1";

// Vite coloca el bundle IIFE en <head>; sin defer se ejecuta antes de que
// exista #root y React falla con "target container is not a DOM element".
const deferIife: Plugin = {
  name: "griid-iife-defer",
  apply: "build",
  transformIndexHtml: {
    order: "post",
    handler(html) {
      return html.replace(
        /<script type="module" crossorigin src="([^"]+)"><\/script>/,
        '<script defer src="$1"></script>'
      );
    }
  }
};

export default defineConfig({
  // En web se sirve bajo /v2/; la APK (Capacitor) monta `dist` en la raíz.
  base: process.env.LIKES999_BASE ?? "/v2/",
  define: {
    "import.meta.env.VITE_ROUTER_BASE": JSON.stringify(process.env.LIKES999_ROUTER_BASE ?? "/v2")
  },
  plugins: [react(), ...(iife ? [deferIife] : [])],
  server: {
    allowedHosts: true,
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8001",
      "/static": "http://127.0.0.1:8001",
      "/cuenta": "http://127.0.0.1:8001"
    }
  },
  preview: {
    port: 4173,
    proxy: {
      "/api": "http://127.0.0.1:8001",
      "/static": "http://127.0.0.1:8001",
      "/cuenta": "http://127.0.0.1:8001"
    }
  },
  build: {
    outDir: "dist",
    assetsDir: "assets",
    sourcemap: false,
    // La APK puede correr sobre WebViews antiguos de Android; no enviar
    // sintaxis que solo entienden los navegadores más recientes.
    target: iife ? "es2015" : "es2017",
    rollupOptions: iife
      ? { output: { format: "iife", inlineDynamicImports: true } }
      : {
          output: {
            manualChunks(id) {
              if (!id.includes("node_modules")) return undefined;
              if (id.includes("react-router")) return "router-vendor";
              if (id.includes("@tanstack")) return "query-vendor";
              if (id.includes("react-dom") || /[\\/]react[\\/]/.test(id)) return "react-vendor";
              if (id.includes("zustand")) return "state-vendor";
              return "vendor";
            }
          }
        }
  }
});
