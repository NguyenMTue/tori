import { expect, test } from "@playwright/test";

const earlier = "fc9aa5b0-6da9-4daf-8a83-56dace17bf45";
const later = "fc9aa5b0-6da9-4daf-8a83-56dace17bf46";
const pending = "fc9aa5b0-6da9-4daf-8a83-56dace17bf47";

for (const [locale, colorScheme] of [["vi", "light"], ["en", "dark"]] as const) {
  test(`pickup queue and stock levels in ${locale} ${colorScheme}`, async ({ page }, testInfo) => {
    const vi = locale === "vi";
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.addInitScript((language) => localStorage.setItem("tori-locale", language), locale);
    await page.route("**/api/me", (route) => route.fulfill({ json: { email: "staff@example.test", role: "staff" } }));
    await page.route("**/api/admin/desk-stores", (route) => route.fulfill({ json: [{ id: 1, name_vi: "Hà Nội", name_en: "Hanoi" }] }));
    await page.route((url) => url.pathname === "/api/admin/pickup-queue/1", (route) => route.fulfill({ json: {
      day: "2030-01-03", items: [
        { order_id: earlier, step: "collect", sku: "TEST-A", quantity: 2, state: "booked", due_at: "2030-01-03T01:00:00Z" },
        { order_id: later, step: "collect", sku: "TEST-B", quantity: 1, state: "booked", due_at: "2030-01-03T03:00:00Z" },
        { order_id: pending, step: "receive", sku: "TEST-C", quantity: 1, state: "in_transit", due_at: null },
      ],
    } }));
    await page.route(`**/api/admin/orders/${earlier}`, (route) => route.fulfill({ json: {
      id: earlier, state: "kept", payment_reviews: [], operator_store_id: 1, shipments: [], transfers: [], units: [], returns: [],
      pickup: { store_id: 1, starts_at: "2030-01-03T01:00:00Z", state: "booked" },
    } }));
    await page.route((url) => url.pathname === "/api/admin/stock-balances/1", (route) => {
      const level = new URL(route.request().url()).searchParams.get("level");
      const items = [
        { sku: "TEST-A", sellable: 0, level: "zero" },
        { sku: "TEST-B", sellable: 2, level: "low" },
        { sku: "TEST-C", sellable: null, level: "unrecorded" },
      ];
      return route.fulfill({ json: { low_threshold: 2, items: level ? items.filter((item) => item.level === level) : items } });
    });
    await page.route((url) => url.pathname === "/api/admin/stock/1", (route) => route.fulfill({ json: [
      { sku: "TEST-B", lot: "TEST-LOT", on_hand: 3, held: 1, revision: 2 },
    ] }));

    const fitsViewport = () => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.goto("/admin/pickup-queue");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(vi ? "Hàng chờ nhận tại cửa hàng" : "Pickup queue");
    const links = page.getByRole("link", { name: new RegExp(vi ? "Mở đơn hàng" : "Open order") });
    await expect(links).toHaveText([earlier, later, pending].map((id) => `${vi ? "Mở đơn hàng" : "Open order"} ${id}`));
    await expect(page.getByText("TEST-A")).toBeVisible();
    await expect(page.getByText("× 2", { exact: false })).toBeVisible();
    await fitsViewport();
    await page.screenshot({ path: testInfo.outputPath("pickup-queue.png"), fullPage: true });
    await links.first().focus();
    await links.first().press("Enter");
    await expect(page.getByRole("button", { name: vi ? "Xác nhận đã nhận hàng" : "Mark collected" })).toBeVisible();

    await page.getByRole("link", { name: vi ? "Kho hàng" : "Inventory" }).click();
    await expect(page.getByText(vi ? "Hết hàng có thể bán · 0" : "Zero sellable stock · 0", { exact: true })).toBeVisible();
    await expect(page.getByRole("listitem").getByText(vi ? "Chưa ghi nhận" : "Unrecorded", { exact: true })).toBeVisible();
    await fitsViewport();
    await page.screenshot({ path: testInfo.outputPath("stock-balances.png"), fullPage: true });
    await page.getByLabel(vi ? "Mức tồn kho" : "Stock level").selectOption("low");
    await expect(page.getByText(vi ? "Sắp hết hàng · 2" : "Low stock · 2", { exact: true })).toBeVisible();
    await expect(page.getByText("TEST-A", { exact: true })).toHaveCount(0);
    const lot = page.getByRole("button", { name: vi ? "Xem lô TEST-B" : "View lots TEST-B" });
    await lot.focus();
    await lot.press("Enter");
    await expect(page.getByLabel(vi ? "Lọc lô theo SKU" : "Filter lots by SKU")).toBeFocused();
    await expect(page.getByRole("heading", { name: "TEST-B · TEST-LOT" })).toBeVisible();
  });
}
