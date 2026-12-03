import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The app always calls `/api/...`. In development this proxy forwards that to
// the FastAPI server (`python -m saakshi.api.main` on port 8000, via uvicorn);
// in production `python -m saakshi.serve` serves the build and strips the prefix.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": {
        // The API runs on 127.0.0.1:8000 when started on its own
        // (uvicorn saakshi.api.main:app); `python -m saakshi.serve` needs no proxy.
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test/setup.ts",
    css: false,
  },
});
