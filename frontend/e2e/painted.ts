import { expect, type Page } from "@playwright/test";

/**
 * Wait for the page's first frame. Chromium refuses a screenshot before it, and text checks and fill() pass without one
 * (microsoft/playwright#44327). An observer, because page.clock replaces performance.getEntriesByType with an empty list.
 */
export async function painted(page: Page) {
  await expect.poll(() => page.evaluate(() => new Promise<number>((resolve) => {
    new PerformanceObserver((list) => resolve(list.getEntries().length)).observe({ type: "paint", buffered: true });
  })), "the page's first paint").toBeGreaterThan(0);
}
