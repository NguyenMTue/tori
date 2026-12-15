import { defineConfig } from "@playwright/test";

const apiPort = process.env.TORI_E2E_API_PORT ?? "18080";
const webPort = process.env.TORI_E2E_WEB_PORT ?? "18765";
const apiOrigin = `http://127.0.0.1:${apiPort}`;
const webOrigin = `http://127.0.0.1:${webPort}`;

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  forbidOnly: !!process.env.CI,
  use: {
    baseURL: webOrigin,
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
      url: `${apiOrigin}/api/health`,
      env: { TORI_E2E_API_PORT: apiPort, APP_ORIGIN: webOrigin },
      timeout: 120_000,
      gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
    },
    {
      command: `pnpm exec vite preview --host 127.0.0.1 --port ${webPort} --strictPort`,
      env: { TORI_API_ORIGIN: apiOrigin },
      url: webOrigin,
    },
  ],
});
