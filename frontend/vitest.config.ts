import { defineConfig } from "vitest/config";

// Separate from vite.config.ts: the unit tests need none of its plugins.
export default defineConfig({
  resolve: { tsconfigPaths: true },
  test: { environment: "node", include: ["src/**/*.test.{ts,mjs}"] },
});
