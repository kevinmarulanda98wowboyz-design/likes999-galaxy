import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import legacy from "@vitejs/plugin-legacy";

// El bundle legacy tambien se publica en la web: la APK carga la web remota y
// algunos WebView Android antiguos no ejecutan modulos ES.
const legacyBuild = process.env.LIKES999_LEGACY !== "0";

export default defineConfig({
  // En web se sirve bajo /v2/; la APK (Capacitor) monta `dist` en la raíz.
  base: process.env.LIKES999_BASE ?? "/v2/",
  define: {
    "import.meta.env.VITE_ROUTER_BASE": JSON.stringify(process.env.LIKES999_ROUTER_BASE ?? "/v2")
  },
  plugins: [
    react(),
    ...(legacyBuild
      ? [
          legacy({
            targets: ["Android >= 5", "chrome >= 49", "safari >= 12"],
            renderLegacyChunks: true,
            polyfills: true,
            modernPolyfills: true
          })
        ]
      : [])
  ],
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
