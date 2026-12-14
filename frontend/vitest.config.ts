import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

const require = createRequire(import.meta.url);
const reactRealPath = fs.realpathSync(path.dirname(require.resolve("react/package.json")));
const reactDomRealPath = fs.realpathSync(path.dirname(require.resolve("react-dom/package.json")));

export default defineConfig({
  plugins: [react()],
  cacheDir: "../node_modules/.vite-evidence-tests",
  resolve: {
    preserveSymlinks: process.platform === "win32",
    dedupe: ["react", "react-dom"],
    alias: {
      react: reactRealPath,
      "react-dom": reactDomRealPath,
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/setupTests.ts"],
    globals: true,
    server: {
      deps: {
        inline: [/^react($|\/)/, /^react-dom($|\/)/, /^@testing-library\//],
      },
    },
  },
});
