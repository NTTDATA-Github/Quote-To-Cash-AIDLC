/// <reference types="vitest" />
import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: { port: 5173 },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    // Pinned regardless of `.env` (which a dev session may point at `graphql` to work
    // against the real backend) — tests exercise the fixture stores, not a live API.
    env: { VITE_DATA_SOURCE: "fixtures" },
  },
});
