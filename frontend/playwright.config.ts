import { defineConfig } from "@playwright/test";

// Tests with "@3d" in their title draw 3D scenes and miss their timeouts next to other workers, so CI runs them in a job
// of their own: TORI_E2E_GROUP=3d runs only those with one worker, TORI_E2E_GROUP=rest runs all others, unset runs everything.
const group = process.env.TORI_E2E_GROUP;
// e2e/start-stacks.sh starts one API, database and preview per worker; a larger --workers has no stack.
const workers = group === "3d" ? 1 : 4;
const previewPort = Number(process.env.TORI_E2E_PREVIEW_PORT ?? 18765);
const apiPort = Number(process.env.TORI_E2E_API_PORT ?? 18080);
// Set in each worker process before it loads this file.
const stack = Number(process.env.TEST_PARALLEL_INDEX ?? 0);

const screens = [
  { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
  { name: "phone", use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
];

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
    // CI has no graphics card: draw in software on purpose, not as a fallback that Chromium may refuse.
    launchOptions: { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] },
  },
  projects: [
    // Tests that need motion ask for it with test.use.
    ...(group === "3d" ? [] : screens.map(({ name, use }) => ({ name, grepInvert: /@3d/, use: { ...use, reducedMotion: "reduce" as const } }))),
    // Software drawing on a shared machine can stall once; a real fault fails twice.
    ...(group === "rest" ? [] : screens.map(({ name, use }) => ({ name: `${name}-3d`, grep: /@3d/, retries: 1, use }))),
  ],
  webServer: {
    command: "bash e2e/start-stacks.sh",
    env: { TORI_E2E_WORKERS: String(workers), TORI_E2E_API_PORT: String(apiPort), TORI_E2E_PREVIEW_PORT: String(previewPort) },
    wait: { stdout: /All e2e stacks are ready/ },
    timeout: 180_000,
    gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
  },
});
