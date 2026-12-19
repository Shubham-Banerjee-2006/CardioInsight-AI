/// <reference types="vitest" />
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = process.env.VITE_DEV_BACKEND ?? "http://127.0.0.1:8000";

// When the API is not running the dev proxy would answer with an empty HTTP 500, which the UI could only show
// as "Something went wrong". Answer with a clear 503 + JSON body instead.
const proxy = {
  "/api": {
    target: backend,
    changeOrigin: false,
    configure: (p: import("http-proxy").Server) => {
      p.on("error", (_err, _req, res) => {
        const r = res as import("http").ServerResponse;
        if (!r.headersSent) {
          r.writeHead(503, { "Content-Type": "application/json" });
        }
        r.end(JSON.stringify({ detail: `The API server is not running at ${backend}. Start the backend (uvicorn app.main:app --port 8000) and try again.` }));
      });
    },
  },
};

export default defineConfig({
  plugins: [react()],
  // fileURLToPath (not URL.pathname) so paths with spaces / Windows drive letters resolve correctly.
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { port: 5173, proxy },
  preview: { port: 4173, proxy },
  build: { sourcemap: false, chunkSizeWarningLimit: 900 },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"], css: false, include: ["src/**/*.test.{ts,tsx}"] },
});
