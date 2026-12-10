import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // Keep Vite's cache inside the POC, even when node_modules is shared or linked.
  cacheDir: ".vite-cache",
  server: {
    port: 5177,
    proxy: { "/api": "http://127.0.0.1:8077" },
  },
});
