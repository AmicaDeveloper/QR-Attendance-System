import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the dev server proxies /api to the Django server, so the browser sees a single origin
// (same as production, where Vercel rewrites /api to the Render service).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.VITE_DEV_API_TARGET || "http://localhost:8000", changeOrigin: false } },
  },
  build: { sourcemap: false, chunkSizeWarningLimit: 700, cssMinify: false },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.js"],
    css: false,
    restoreMocks: true,
    testTimeout: 25000,
    fileParallelism: false,
  },
});
