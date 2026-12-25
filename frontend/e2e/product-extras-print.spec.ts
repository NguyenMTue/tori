import { expect, test, type ConsoleMessage, type Page } from "@playwright/test";

function trackErrors(page: Page) {
  const errors: string[] = [];
  const badResponses: string[] = [];
  page.on("console", (msg: ConsoleMessage) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("response", (response) => {
    if (response.status() === 401 || response.status() >= 500) {
      badResponses.push(`${response.status()} ${response.url()}`);
    }
  });
  return { errors, badResponses };
}

const fits = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

const sampleOrder = {
  id: "e0af9251-d199-4575-b2ca-59a20ae39ab2",
  state: "kept",
  revision: 1,
  placed_at: "2026-12-20T03:00:00Z",
  currency: "VND",
  total_minor: 14_790_000,
  fee_minor: 0,
  discount_minor: 0,
  appointment: null,
  pickup_store_id: null,
  pickup_earliest_at: null,
  can_book: false,
  workshop_management: false,
  lines: [
    {
      id: "line-1",
      sku: "TORI-GIANT-ESCAPE-DISC-2-3",
      unit_minor: 14_790_000,
      name: "Giant Escape Disc 2",
      options: { size: "M" },
      quantity: 1,
    },
  ],
  units: [],
  shipments: [],
  transfers: [],
  refunds: [],
  workshop: [],
  aftercare: { cancel_pickup: false, cancel_shipment_ids: [], return_units: [], return_claims: [] },
};

test("out-of-stock product shows in-stock similar models while in-stock skips the call", async ({ page }) => {
  const { errors, badResponses } = trackErrors(page);
  let similarCalls = 0;

  await page.route("**/api/products/*/similar*", async (route) => {
    similarCalls += 1;
    await route.fulfill({
      json: [
        {
          kind: "bike",
          slug: "trek-fx-2-gen-4",
          category: "city",
          category_name: "Thành phố",
          name: "Trek FX 2 Gen 4",
          brand: "Trek",
          demo: false,
          revision: 1,
          poster_path: "/cutouts/trek-fx-2-gen-4.webp",
          from_price_vnd: 13_500_000,
          from_price_usd_minor: null,
          price_converted: false,
          sizes: ["M", "L"],
          usd_rate: null,
          available: 3,
        },
      ],
    });
  });

  // First check in-stock bike: must not fetch /similar
  await page.goto("/bikes/giant-escape-disc-2");
  await expect(page.getByRole("heading", { name: "Giant Escape Disc 2", level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(similarCalls).toBe(0);

  // Second visit: mutate the real bike's variants to out-of-stock so sibling endpoints stay 200.
  await page.route("**/api/bikes/giant-escape-disc-2*", async (route) => {
    const response = await route.fetch();
    const json = await response.json();
    await route.fulfill({
      response,
      json: {
        ...json,
        variants: (json.variants as Record<string, unknown>[]).map((variant) => ({
          ...variant,
          available: 0,
          purchasable: false,
        })),
      },
    });
  });

  await page.reload();
  const section = page.getByRole("region", { name: "Mẫu tương tự đang còn hàng" });
  await expect(section).toBeVisible();
  await expect(section.getByRole("heading", { name: "Trek FX 2 Gen 4" })).toBeVisible();
  await expect(section).toContainText("Còn 3 sản phẩm");
  expect(similarCalls).toBe(1);
  expect(await fits(page)).toBe(true);
  expect(errors).toEqual([]);
  expect(badResponses).toEqual([]);
});

test("recently viewed records visits, removes one item, clears all, and survives blocked localStorage", async ({ page }) => {
  const { errors, badResponses } = trackErrors(page);

  await page.goto("/bikes/giant-escape-disc-2");
  await expect(page.getByRole("heading", { name: "Giant Escape Disc 2", level: 1 })).toBeVisible();
  await page.goto("/bikes/giant-defy-advanced-2");
  await expect(page.getByRole("heading", { name: "Giant Defy Advanced 2", level: 1 })).toBeVisible();

  const recentOnProduct = page.getByRole("region", { name: "Vừa xem" });
  await expect(recentOnProduct).toBeVisible();
  await expect(recentOnProduct.getByRole("heading", { name: "Giant Escape Disc 2" })).toBeVisible();

  await page.goto("/bikes");
  const recentOnList = page.getByRole("region", { name: "Vừa xem" });
  await expect(recentOnList.getByRole("heading", { name: "Giant Escape Disc 2" })).toBeVisible();
  await expect(recentOnList.getByRole("heading", { name: "Giant Defy Advanced 2" })).toBeVisible();

  await recentOnList.getByRole("button", { name: "Xóa Giant Escape Disc 2 khỏi vừa xem" }).click();
  await expect(recentOnList.getByRole("heading", { name: "Giant Escape Disc 2" })).toHaveCount(0);
  await expect(recentOnList.getByRole("heading", { name: "Giant Defy Advanced 2" })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("region", { name: "Vừa xem" }).getByRole("heading", { name: "Giant Defy Advanced 2" })).toBeVisible();

  await page.getByRole("region", { name: "Vừa xem" }).getByRole("button", { name: "Xóa tất cả" }).click();
  await expect(page.getByRole("region", { name: "Vừa xem" })).toHaveCount(0);
  expect(await fits(page)).toBe(true);
  expect(errors).toEqual([]);
  expect(badResponses).toEqual([]);

  // Block only the recently-viewed storage key so App() locale init still runs cleanly.
  const blockedPage = await page.context().newPage();
  const blockedErrors = trackErrors(blockedPage);
  await blockedPage.addInitScript(() => {
    const get = Storage.prototype.getItem;
    const set = Storage.prototype.setItem;
    const remove = Storage.prototype.removeItem;
    Storage.prototype.getItem = function (key: string) {
      if (key === "tori-recently-viewed") throw new DOMException("Blocked", "SecurityError");
      return get.call(this, key);
    };
    Storage.prototype.setItem = function (key: string, value: string) {
      if (key === "tori-recently-viewed") throw new DOMException("Blocked", "SecurityError");
      return set.call(this, key, value);
    };
    Storage.prototype.removeItem = function (key: string) {
      if (key === "tori-recently-viewed") throw new DOMException("Blocked", "SecurityError");
      return remove.call(this, key);
    };
  });
  await blockedPage.goto("/bikes/giant-escape-disc-2");
  await expect(blockedPage.getByRole("heading", { name: "Giant Escape Disc 2", level: 1 })).toBeVisible();
  expect(blockedErrors.errors).toEqual([]);
  expect(blockedErrors.badResponses).toEqual([]);
  await blockedPage.close();
});

for (const locale of ["vi", "en"] as const) {
  test(`order slip prints cleanly with bilingual non-tax-invoice notice (${locale})`, async ({ page }) => {
    const { errors, badResponses } = trackErrors(page);
    await page.addInitScript((value) => {
      try { localStorage.setItem("tori-locale", value); } catch { /* ignore */ }
      Object.assign(window, { __printed: 0 });
      window.print = () => { (window as unknown as { __printed: number }).__printed += 1; };
    }, locale);
    await page.route("**/api/me", (route) => route.fulfill({ json: { email: "buyer@example.test", role: "customer" } }));
    await page.route("**/api/orders/*/warranty", (route) => route.fulfill({ json: [] }));
    await page.route("**/api/orders/*/first-service", (route) => route.fulfill({ json: [] }));
    await page.route(`**/api/orders/${sampleOrder.id}`, (route) => route.fulfill({ json: sampleOrder }));

    await page.goto(`/orders/${sampleOrder.id}`);
    const notice = page.locator("[data-order-slip-notice]");
    await expect(notice).toBeVisible();
    await expect(notice).toContainText("không phải hóa đơn thuế / hóa đơn giá trị gia tăng (GTGT)");
    await expect(notice).toContainText("not a tax or VAT invoice");
    const lineItem = page.getByRole("listitem").filter({ hasText: /^1 × Giant Escape Disc 2/ });
    await expect(lineItem).toHaveText(locale === "vi" ? "1 × Giant Escape Disc 2 · Cỡ M" : "1 × Giant Escape Disc 2 · Size M");

    const printBtn = page.getByRole("button", { name: locale === "vi" ? "In phiếu đơn hàng" : "Print order slip" });
    await printBtn.click();
    expect(await page.evaluate(() => (window as unknown as { __printed: number }).__printed)).toBe(1);

    await page.emulateMedia({ media: "print" });
    await expect(page.locator(".order-print-head")).toBeVisible();
    await expect(page.locator(".site-header")).toBeHidden();
    await expect(page.locator(".site-footer")).toBeHidden();
    await expect(printBtn).toBeHidden();
    await expect(notice).toBeVisible();
    const printMeta = await lineItem.evaluate((el) => getComputedStyle(el, "::after").content);
    expect(printMeta).toContain("TORI-GIANT-ESCAPE-DISC-2-3");
    expect(printMeta).toContain(locale === "vi" ? "14.790.000" : "14,790,000");
    expect(await fits(page)).toBe(true);
    expect(errors).toEqual([]);
    expect(badResponses).toEqual([]);
  });
}

test("official product video only loads after click and respects reduced motion", async ({ page }) => {
  const { errors, badResponses } = trackErrors(page);
  const videoRequests: string[] = [];
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.hostname.includes("youtube-nocookie.com")) {
      videoRequests.push(url.toString());
      return route.fulfill({ contentType: "text/html", body: "<!doctype html><title>Video</title><body>Mock video</body>" });
    }
    if (url.pathname === "/api/bikes/giant-escape-disc-2") {
      const response = await route.fetch();
      const json = await response.json();
      return route.fulfill({
        response,
        json: {
          ...json,
          video: {
            provider: "youtube",
            embed_url: "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0",
            source_url: "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            title: "Giant Escape official overview",
            poster_path: null,
            rights_record: "Giant Bicycles official channel",
          },
        },
      });
    }
    return route.continue();
  });

  await page.goto("/bikes/giant-escape-disc-2");
  await expect(page.getByRole("heading", { name: "Giant Escape Disc 2", level: 1 })).toBeVisible();
  const trigger = page.getByRole("button", { name: /Video hãng/ });
  await expect(trigger).toBeVisible();
  // Before clicking: zero video/iframe elements and zero requests to YouTube.
  await expect(page.locator("iframe, video")).toHaveCount(0);
  expect(videoRequests).toEqual([]);

  await trigger.click();
  const iframe = page.locator("iframe");
  await expect(iframe).toBeVisible();
  const src = await iframe.getAttribute("src");
  expect(src).toContain("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0");
  expect(src).not.toContain("autoplay=1");
  expect(videoRequests.length).toBe(1);
  expect(await fits(page)).toBe(true);

  await page.getByRole("button", { name: "Quay lại ảnh" }).click();
  await expect(page.locator("iframe, video")).toHaveCount(0);
  expect(errors).toEqual([]);
  expect(badResponses).toEqual([]);
});

test("self-hosted official product video mounts only after click and unmounts cleanly", async ({ page }) => {
  const { errors, badResponses } = trackErrors(page);
  const selfVideoRequests: string[] = [];
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/videos/mock-escape.mp4") {
      selfVideoRequests.push(url.pathname);
      return route.fulfill({ status: 200, contentType: "video/mp4", path: "src/film/film-phone.mp4" });
    }
    if (url.pathname === "/api/bikes/giant-escape-disc-2") {
      const response = await route.fetch();
      const json = await response.json();
      return route.fulfill({
        response,
        json: {
          ...json,
          video: {
            provider: "self",
            embed_url: "/videos/mock-escape.mp4",
            source_url: "/videos/mock-escape.mp4",
            title: "Escape maker clip",
            poster_path: null,
            rights_record: "Maker press kit",
          },
        },
      });
    }
    return route.continue();
  });

  await page.goto("/bikes/giant-escape-disc-2");
  await expect(page.getByRole("heading", { name: "Giant Escape Disc 2", level: 1 })).toBeVisible();
  await expect(page.locator("video, iframe")).toHaveCount(0);
  expect(selfVideoRequests).toEqual([]);

  await page.getByRole("button", { name: /Video hãng/ }).click();
  const videoEl = page.locator(".product-video video");
  await expect(videoEl).toBeVisible();
  await expect(videoEl.locator("source")).toHaveAttribute("src", "/videos/mock-escape.mp4");
  expect(await fits(page)).toBe(true);

  await page.getByRole("button", { name: "Quay lại ảnh" }).click();
  await expect(page.locator("video, iframe")).toHaveCount(0);
  expect(errors).toEqual([]);
  expect(badResponses).toEqual([]);
});
