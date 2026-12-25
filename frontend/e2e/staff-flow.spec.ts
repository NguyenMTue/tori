import { expect, test, type Page } from "@playwright/test";

const orderId = "fc9aa5b0-6da9-4daf-8a83-56dace17bf45";
const order = { id: orderId, state: "kept", currency: "VND", payment_reviews: [], operator_store_id: null, shipments: [], transfers: [], units: [], pickup: null, returns: [] };
const stores = [{ id: 1, name_vi: "Hà Nội", name_en: "Hanoi" }, { id: 2, name_vi: "Đà Nẵng", name_en: "Da Nang" }];

async function desk(page: Page, locale: string, answers: Record<string, unknown>) {
  await page.addInitScript((value) => localStorage.setItem("tori-locale", value), locale);
  const all: Record<string, unknown> = { "/api/me": { email: "admin@example.test", role: "admin" }, "/api/admin/desk-stores": stores, "/api/admin/warranty-requests": [], [`/api/admin/orders/${orderId}`]: order, [`/api/admin/orders/${orderId}/warranty`]: [], ...answers };
  await page.route((url) => url.pathname in all, (route) => route.fulfill({ json: all[new URL(route.request().url()).pathname] }));
}

for (const locale of ["vi", "en"]) {
  const vi = locale === "vi";

  test(`an order leads back to the search, the filter and the page it was opened from in ${locale}`, async ({ page }) => {
    const asked: string[] = [];
    await desk(page, locale, {});
    await page.route((url) => url.pathname === "/api/admin/orders", (route) => {
      asked.push(new URL(route.request().url()).search);
      return route.fulfill({ json: Array.from({ length: 25 }, (_, index) => ({ id: index ? `${orderId.slice(0, -2)}${index + 10}` : orderId, state: "kept", currency: "VND", payment_reviews: [] })) });
    });
    await page.goto("/admin/orders");
    const search = page.getByRole("searchbox");
    const status = page.getByLabel(vi ? "Trạng thái" : "Status");
    await search.fill("0901");
    await search.press("Enter");
    await status.selectOption("kept");
    await page.getByRole("button", { name: vi ? "Trang sau" : "Next page" }).click();
    await expect.poll(() => asked.at(-1)).toBe("?offset=25&q=0901&state=kept");
    await page.getByRole("link", { name: new RegExp(orderId) }).click();
    await page.getByRole("link", { name: vi ? "← Đơn hàng" : "← Orders" }).click();
    await expect(status).toHaveValue("kept");
    await expect(search).toHaveValue("0901");
    await expect.poll(() => asked.at(-1)).toBe("?offset=25&q=0901&state=kept");
    await expect(page.getByRole("button", { name: vi ? "Trang trước" : "Previous page" })).toBeEnabled();
    await page.getByRole("link", { name: new RegExp(orderId) }).click();
    await expect(status).toHaveCount(0);
    await page.goBack();
    await expect(status).toHaveValue("kept");
    // A new filter starts at the first page again.
    await status.selectOption("closed");
    await expect.poll(() => asked.at(-1)).toBe("?offset=0&q=0901&state=closed");
  });
}
