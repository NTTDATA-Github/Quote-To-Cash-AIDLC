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
    // VITE_GRAPHQL_URL is pinned too: a few domains (approvals, Orders per FE-19) always
    // call the real GraphQL client regardless of VITE_DATA_SOURCE, and their tests stub
    // `fetch` directly — but `graphqlRequest` reads this at call time regardless, so it
    // must be a defined string even though the stub never actually dials it. Without this,
    // those tests silently render empty (`graphqlRequest` throws before `fetch` is called,
    // and react-query swallows the rejection into `error` state with nothing on the
    // console) whenever no local, gitignored `ui/.env` happens to define it.
    env: { VITE_DATA_SOURCE: "fixtures", VITE_GRAPHQL_URL: "http://127.0.0.1:8000/graphql" },
  },
});
