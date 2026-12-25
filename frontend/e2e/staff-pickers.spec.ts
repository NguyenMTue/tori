import { expect, test, type Page, type TestInfo } from "@playwright/test";

const orderId = "fc9aa5b0-6da9-4daf-8a83-56dace17bf45";
const order = { id: orderId, state: "kept", currency: "VND", payment_reviews: [], operator_store_id: null, shipments: [], transfers: [], units: [], pickup: null, returns: [] };
const stores = [{ id: 1, name_vi: "Hà Nội", name_en: "Hanoi" }, { id: 2, name_vi: "Đà Nẵng", name_en: "Da Nang" }];

async function desk(page: Page, locale: string, answers: Record<string, unknown>) {
  await page.addInitScript((value) => localStorage.setItem("tori-locale", value), locale);
  const all: Record<string, unknown> = { "/api/me": { email: "admin@example.test", role: "admin" }, "/api/admin/desk-stores": stores, "/api/admin/warranty-requests": [], [`/api/admin/orders/${orderId}`]: order, [`/api/admin/orders/${orderId}/warranty`]: [], ...answers };
  await page.route((url) => url.pathname in all, (route) => route.fulfill({ json: all[new URL(route.request().url()).pathname] }));
}

async function look(page: Page, info: TestInfo, name: string) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({ path: info.outputPath(`${name}.png`) });
}

for (const locale of ["vi", "en"]) {
  const vi = locale === "vi";
  test(`a part of a repair quote is picked from the shelf in ${locale}`, async ({ page }, info) => {
    const visit = { id: "0a1b2c3d-6da9-4daf-8a83-56dace17bf45", name: "Kiểm tra", store_id: 1, service_code: "repair-assessment", revision: 1, state: "completed", starts_at: "2030-01-03T03:00:00Z", ends_at: "2030-01-03T03:30:00Z", contact: "0901234567" };
    const chain = { variant_id: 41, sku: "KMC-X11", name: vi ? "Xích KMC" : "KMC chain", options: {}, lot: "L7", available: 3, fit_evidence_id: 9, fits: "TORI-CITY-M" };
    await page.emulateMedia({ colorScheme: vi ? "light" : "dark" });
    await desk(page, locale, { "/api/admin/workshop/assessments": [visit] });
    const searches: string[] = [];
    await page.route("**/api/admin/repair-parts/**", (route) => {
      const url = new URL(route.request().url());
      searches.push(`${url.pathname}?${url.searchParams.get("q")}`);
      return route.fulfill({ json: "kmc".startsWith(url.searchParams.get("q")!) ? [chain] : [] });
    });
    let sent: { lines: unknown[] } | undefined;
    await page.route(`**/api/admin/bookings/${visit.id}/*`, (route) => {
      if (route.request().method() === "POST") sent = route.request().postDataJSON();
      return route.fulfill({ status: 404, json: { detail: { code: "repair_quote_not_found" } } });
    });
    await page.goto("/admin/workshop/assessments");
    await page.getByRole("button", { name: /0a1b2c3d|0901234567/ }).click();
    await page.getByRole("button", { name: vi ? "Thêm phụ tùng" : "Add part" }).click();
    const picker = page.getByRole("combobox", { name: vi ? "Tìm phụ tùng tại cửa hàng này" : "Find a part in this store" });
    await picker.fill("zzz");
    await expect(page.getByText(vi ? "Không có phụ tùng còn hàng nào khớp." : "No part in stock matches.")).toBeVisible();
    await picker.fill("kmc");
    await expect(page.getByRole("option", { name: /KMC-X11.*L7.*TORI-CITY-M/ })).toBeVisible();
    await look(page, info, "part-open");
    await picker.press("ArrowDown");
    await picker.press("Enter");
    const variant = page.getByLabel(vi ? "Mã biến thể chính xác" : "Exact variant ID");
    await expect(variant).toHaveValue("41");
    await expect(page.getByRole("status").filter({ hasText: "KMC-X11" })).toBeVisible();
    await look(page, info, "part-picked");
    expect(searches).toContain("/api/admin/repair-parts/1?kmc");
    await page.getByLabel(vi ? "Lý do cho phạm vi" : "Reason for scope").fill("Chain");
    await page.getByRole("button", { name: vi ? "Gửi phiên bản mới" : "Send new version" }).click();
    await expect.poll(() => sent?.lines).toEqual([{ kind: "part", description: chain.name, amount_vnd: 0, minutes: 0, part: { variant_id: 41, lot: "L7", quantity: 1 }, fit_evidence_id: 9 }]);
    // A typed code still works, and then the picked name no longer stands beside it.
    await variant.fill("42");
    await expect(page.getByRole("status").filter({ hasText: "KMC-X11" })).toHaveCount(0);
  });
}
