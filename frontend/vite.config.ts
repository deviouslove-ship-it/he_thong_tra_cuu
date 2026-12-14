import { createRequire } from "node:module";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backendTarget = process.env.VITE_BACKEND_PROXY_TARGET ?? "http://127.0.0.1:8000";
const require = createRequire(import.meta.url);
const reactDomRequire = createRequire(require.resolve("react-dom/package.json"));

export default defineConfig({
  plugins: [react()],
  // On Windows the shared pnpm tree can be a read-only directory junction.
  // Resolve React DOM's private dependency from the package that owns it.
  resolve: process.platform === "win32" ? {
    preserveSymlinks: true,
    alias: { scheduler: reactDomRequire.resolve("scheduler") },
  } : undefined,
  server: {
    host: "127.0.0.1",
    port: 1420,
    strictPort: true,
    proxy: {
      "/api": backendTarget,
      "/health": backendTarget,
    },
  },
  preview: {
    host: "127.0.0.1",
    port: 1420,
    proxy: {
      "/api": backendTarget,
      "/health": backendTarget,
    },
  },
  build: {
    target: "es2022",
    sourcemap: true,
  },
});
