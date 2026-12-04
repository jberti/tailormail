import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const apiClient = fileURLToPath(new URL("../packages/api-client/src/index.ts", import.meta.url));

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@tailormail/api-client": apiClient } },
  server: { fs: { allow: [".."] }, proxy: { "/api": "http://127.0.0.1:8000", "/u": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"] },
});
