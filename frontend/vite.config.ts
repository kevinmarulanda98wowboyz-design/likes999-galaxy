import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  // En web se sirve bajo /v2/; la APK (Capacitor) monta `dist` en la raíz.
  base: process.env.LIKES999_BASE ?? "/v2/",
  define: {
    "import.meta.env.VITE_ROUTER_BASE": JSON.stringify(process.env.LIKES999_ROUTER_BASE ?? "/v2")
  },
  plugins: [react()],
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
    target: "es2017",
    rollupOptions: {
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
