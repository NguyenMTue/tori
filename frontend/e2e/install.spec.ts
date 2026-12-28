import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

// The other specs block service workers, see playwright.config.ts.
test.use({ serviceWorkers: "allow" });

const worker = (page: Page) => page.evaluate(async () => (await navigator.serviceWorker.getRegistration())?.active?.scriptURL.split("/").pop());
const offer = (page: Page) => page.evaluate(() => {
  window.dispatchEvent(Object.assign(new Event("beforeinstallprompt", { cancelable: true }), { prompt: async () => { document.documentElement.dataset.asked = "yes"; } }));
});

test("the shop can be installed", async ({ page }) => {
  await page.goto("/");
  await expect.poll(() => worker(page)).toBe("shop-sw.js");
  const browser = await page.context().newCDPSession(page);
  const { errors, data } = await browser.send("Page.getAppManifest");
  expect(errors).toEqual([]);
  // Every test runs in a private window, where no site can be installed.
  const { installabilityErrors } = await browser.send("Page.getInstallabilityErrors");
  expect(installabilityErrors.filter(({ errorId }) => errorId !== "in-incognito")).toEqual([]);
  const manifest = JSON.parse(data!);
  expect(manifest).toMatchObject({ id: "/", start_url: "/", scope: "/", display: "standalone" });
  for (const { src } of manifest.icons) expect((await page.request.get(src)).headers()["content-type"]).toBe("image/png");
});

for (const [locale, title, again] of [
  ["vi", "Không kết nối được với Tori", "Thử lại"],
  ["en", "Cannot reach Tori", "Try again"],
]) for (const theme of ["light", "dark"]) test(`a shop page opened without a connection says so in ${locale}, ${theme}`, async ({ page, context }) => {
  await page.goto("/");
  await page.evaluate(([language, look]) => { localStorage.setItem("tori-locale", language); localStorage.setItem("tori-theme", look); }, [locale, theme]);
  await page.goto("/cart");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect.poll(() => worker(page)).toBe("shop-sw.js");
  const shown = await page.getByRole("heading", { level: 1 }).textContent();

  // The connection is lost in the middle of a page: the page stays, and the API gets no answer from a store.
  await context.setOffline(true);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(shown!);
  expect(await page.evaluate(() => fetch("/api/health").then(() => "answered", () => "failed"))).toBe("failed");

  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", locale);
  await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.screenshot({ path: test.info().outputPath("offline.png") });
  // Nothing is kept on the device: no page, price, cart or order.
  expect(await page.evaluate(() => caches.keys())).toEqual([]);
  await page.getByRole("button", { name: again }).click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
  // The page comes back by itself, at the same address.
  await context.setOffline(false);
  await expect(page.getByRole("heading", { level: 1, name: shown! })).toBeVisible();
  await expect(page).toHaveURL(/\/cart$/);
});

for (const [locale, install, hide] of [["vi", "Cài ứng dụng", "Ẩn lời mời cài"], ["en", "Install app", "Hide install offer"]]) test(`the shop offers to install only when the browser does, in ${locale}`, async ({ page }) => {
  await page.goto("/");
  await page.evaluate((language) => localStorage.setItem("tori-locale", language), locale);
  await page.goto("/cart");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const button = page.getByRole("button", { name: install });
  await expect(button).toHaveCount(0);
  await offer(page);
  await button.scrollIntoViewIfNeeded();
  await page.screenshot({ path: test.info().outputPath("offer.png") });
  expect((await new AxeBuilder({ page }).include(".site-footer").analyze()).violations).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await button.click();
  await expect(page.locator("html")).toHaveAttribute("data-asked", "yes");
  // The browser takes one answer per offer.
  await expect(button).toHaveCount(0);

  await offer(page);
  await page.getByRole("button", { name: hide }).click();
  await expect(button).toHaveCount(0);
  await expect(page.locator(".site-footer a").first()).toBeFocused();
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await offer(page);
  await expect(button).toHaveCount(0);
});

test.describe("on an iPhone", () => {
  test.use({ userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1" });

  test("a line says how to install, until it is hidden", async ({ page }) => {
    await page.goto("/cart");
    const hint = page.getByText("Thêm vào MH chính");
    await expect(hint).toBeVisible();
    await hint.scrollIntoViewIfNeeded();
    await page.screenshot({ path: test.info().outputPath("iphone.png") });
    await page.getByRole("button", { name: "Ẩn lời mời cài" }).click();
    await expect(hint).toHaveCount(0);
  });
});

test("an iPad, which calls itself a Mac, gets the same line; a Mac does not", async ({ browser }) => {
  const userAgent = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15";
  for (const [touches, lines] of [[5, 1], [0, 0]]) {
    const context = await browser.newContext({ userAgent });
    const page = await context.newPage();
    await page.addInitScript((count) => Object.defineProperty(navigator, "maxTouchPoints", { get: () => count }), touches);
    await page.goto("/cart");
    await expect(page.getByRole("contentinfo")).toBeVisible();
    await expect(page.getByText("Cài trên iPhone, iPad")).toHaveCount(lines);
    await context.close();
  }
});
