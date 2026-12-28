import { expect, test, type Page } from "@playwright/test";

/** The browser's own default text size, which rem sizes and em media queries follow. */
async function doubleText(page: Page) {
  const browser = await page.context().newCDPSession(page);
  await browser.send("Page.enable");
  await browser.send("Page.setFontSizes", { fontSizes: { standard: 32, fixed: 26 } });
}

/** The controls outside the window, left or right. */
const cut = (page: Page, controls: string) => page.locator(controls).evaluateAll((all) => all
  .filter((control) => control.checkVisibility({ visibilityProperty: true }))
  .filter((control) => { const { left, right } = control.getBoundingClientRect(); return left < -1 || right > document.documentElement.clientWidth + 1; })
  .map((control) => control.getAttribute("aria-label") ?? control.textContent));
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test("with text at 200% the header, the product and the cart stay inside the window", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await doubleText(page);
  await page.goto("/bikes/trek-marlin-6-gen-3");
  await page.getByRole("button", { name: "Thêm vào giỏ", exact: true }).click();
  await expect(page.getByText("Đã thêm vào giỏ hàng.")).toBeVisible();
  expect(await cut(page, ".site-header :is(a, button, select)")).toEqual([]);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  // A specification keeps room to be read.
  expect((await page.locator(".product-facts dd").first().boundingBox())!.width).toBeGreaterThan(100);
  await page.getByRole("button", { name: /^Giỏ hàng/ }).press("Enter");
  await expect(page.getByRole("dialog").getByRole("listitem")).toBeVisible();
  await expect.poll(() => cut(page, ".cart-tray :is(a, button)")).toEqual([]);
  await page.goto("/cart");
  await expect(page.locator(".cart-line")).toBeVisible();
  expect(await cut(page, ".site-header :is(a, button, select), .cart-page :is(a, button), .cart-summary dd")).toEqual([]);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
});

test("at 400% zoom no buying bar stays over the page", async ({ page }) => {
  // 1280 by 1024 at 400%.
  await page.setViewportSize({ width: 320, height: 256 });
  await page.goto("/bikes/trek-marlin-6-gen-3");
  await expect(page.locator(".product-buy.on-wheel")).toHaveCSS("position", "static");
  await page.getByRole("button", { name: "Thêm vào giỏ", exact: true }).click();
  await expect(page.getByText("Đã thêm vào giỏ hàng.")).toBeVisible();
  await page.goto("/cart");
  await expect(page.locator(".cart-checkout")).toHaveCSS("position", "static");
  expect(await sideways(page)).toBeLessThanOrEqual(0);
});
