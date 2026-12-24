import { defineConfig } from "@playwright/test";

const previewPort = Number(process.env.TORI_E2E_PREVIEW_PORT ?? 18765);
const apiPort = Number(process.env.TORI_E2E_API_PORT ?? 18080);
const baseURL = `http://127.0.0.1:${previewPort}`;
const apiOrigin = `http://127.0.0.1:${apiPort}`;

export default defineConfig({
  testDir: "./e2e",
  // Every worker shares the one API and database below, so tests must not depend on data another test changes.
  fullyParallel: true,
  workers: 4,
  forbidOnly: !!process.env.CI,
  // CI merges the blob reports of the shards, see the merge-reports job.
  reporter: process.env.CI ? [["blob"], ["dot"]] : "list",
  use: {
    baseURL,
    browserName: "chromium",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
  ],
  webServer: [
    {
      command: "bash e2e/start-api.sh",
      env: { APP_ORIGIN: baseURL, TORI_E2E_API_PORT: String(apiPort) },
      url: `${apiOrigin}/api/health`,
      timeout: 120_000,
      gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
    },
    {
      command: `pnpm exec vite preview --host 127.0.0.1 --port ${previewPort} --strictPort`,
      env: { TORI_API_ORIGIN: apiOrigin },
      url: baseURL,
    },
  ],
});
