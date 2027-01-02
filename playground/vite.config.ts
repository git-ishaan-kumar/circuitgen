import { fileURLToPath } from "node:url";
import { defineConfig, searchForWorkspaceRoot } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "/playground/",
  plugins: [react()],
  server: {
    fs: {
      allow: [
        searchForWorkspaceRoot(process.cwd()),
        fileURLToPath(new URL("../src/circuitgen/desktop/examples/catalog.json", import.meta.url)),
      ],
    },
    proxy: {
      "/api": "http://127.0.0.1:8000",
    },
  },
});
