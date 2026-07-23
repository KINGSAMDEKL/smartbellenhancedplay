import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

// The SPA is served under /app so it can coexist with the legacy templates
// during migration. The backend API stays at /api and WebSockets at /ws.
export default defineConfig({
  base: "/app/",
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      // Proxy REST + WebSocket traffic to the FastAPI backend in dev.
      "/api": { target: "http://localhost:8000", changeOrigin: true },
      "/ws": { target: "ws://localhost:8000", ws: true, changeOrigin: true },
      "/sounds": { target: "http://localhost:8000", changeOrigin: true },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
    chunkSizeWarningLimit: 1200,
  },
});
