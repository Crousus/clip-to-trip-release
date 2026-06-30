import { defineConfig } from "vite";

// Built assets land under static/dist/ and are referenced as /static/dist/...
// so FastAPI's existing /static mount serves them with no extra config.
//
// In dev, Vite serves on :5173 with HMR and proxies /api to FastAPI on :8765.
export default defineConfig({
  base: "/static/dist/",
  build: {
    outDir: "static/dist",
    emptyOutDir: true,
    assetsDir: "assets",
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": "http://127.0.0.1:8765",
    },
  },
});
