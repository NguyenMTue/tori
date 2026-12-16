import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  forbidOnly: !!process.env.CI,
  use: {
    baseURL: "http://127.0.0.1:18765",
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
      env: { APP_ORIGIN: "http://127.0.0.1:18765" },
      url: "http://127.0.0.1:18080/api/health",
      timeout: 120_000,
      gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
    },
    {
      command: "pnpm exec vite preview --host 127.0.0.1 --port 18765 --strictPort",
      env: { TORI_API_ORIGIN: "http://127.0.0.1:18080" },
      url: "http://127.0.0.1:18765",
    },
  ],
});
