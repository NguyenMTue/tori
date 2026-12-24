import { defineConfig } from "@playwright/test";

// e2e/start-stacks.sh starts one API, database and preview per worker; a larger --workers has no stack.
const workers = 4;
const previewPort = Number(process.env.TORI_E2E_PREVIEW_PORT ?? 18765);
const apiPort = Number(process.env.TORI_E2E_API_PORT ?? 18080);
// Set in each worker process before it loads this file.
const stack = Number(process.env.TEST_PARALLEL_INDEX ?? 0);
// 3D, motion and zoom tests missed their timeouts when four ran at once, so each size runs them one at a time.
const heavy = /\/(bench|content-policy|film|home|photo|shop)\.spec\.ts$/;
const desktop = { viewport: { width: 1440, height: 900 } };
const phone = { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true };

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  workers,
  forbidOnly: !!process.env.CI,
  // CI merges the blob reports of the shards, see the merge-reports job.
  reporter: process.env.CI ? [["blob"], ["dot"]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${previewPort + stack}`,
    browserName: "chromium",
    trace: "retain-on-failure",
  },
  // Shards split this order in halves, so each shard gets one of the one-worker projects.
  projects: [
    { name: "desktop-3d", testMatch: heavy, workers: 1, use: desktop },
    { name: "desktop", testIgnore: heavy, use: desktop },
    { name: "phone-3d", testMatch: heavy, workers: 1, use: phone },
    { name: "phone", testIgnore: heavy, use: phone },
  ],
  webServer: {
    command: "bash e2e/start-stacks.sh",
    env: { TORI_E2E_WORKERS: String(workers), TORI_E2E_API_PORT: String(apiPort), TORI_E2E_PREVIEW_PORT: String(previewPort) },
    wait: { stdout: /All e2e stacks are ready/ },
    timeout: 180_000,
    gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
  },
});
