import { expect, test } from "@playwright/test";

const order = "e0af9251-d199-4575-b2ca-59a20ae39ab2";
const frame = {
  part: { vi: "Khung xe", en: "Frame" }, term: 60, condition: { vi: "Cần phiếu bảo hành.", en: "Needs the warranty card." },
  source_url: "https://giant.vn/bao-hanh", read_on: "2026-12-23", vietnam: true,
};

for (const colorScheme of ["light", "dark"] as const) {
  test("product pages show the maker's terms with the source, or say none " + colorScheme, async ({ page }) => {
    const vi = colorScheme === "dark";
    await page.addInitScript((v) => localStorage.setItem("tori-locale", v ? "vi" : "en"), vi);
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    const warranty = page.getByRole("region", { name: vi ? "Bảo hành." : "Warranty." });
    await page.goto("/bikes/giant-escape-disc-2");
    await expect(warranty.getByText(vi ? "5 năm" : "5 years")).toBeVisible();
    await expect(warranty.getByRole("link", { name: "giant.vn" })).toHaveAttribute("href", "https://giant.vn/bao-hanh");
    await expect(warranty.getByText(vi ? /đọc ngày/ : /read on/)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.goto("/gear/sahoo-le-saddle-bag");
    await expect(warranty.getByText(vi ? "Chưa ghi nhận bảo hành, hãy hỏi cửa hàng." : "No recorded warranty, ask the store.")).toBeVisible();
  });

  test("an order dates the warranty only from a known handover and term " + colorScheme, async ({ page }) => {
    const vi = colorScheme === "dark";
    await page.addInitScript((v) => localStorage.setItem("tori-locale", v ? "vi" : "en"), vi);
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.route(`**/api/orders/${order}`, (route) => route.fulfill({ json: {
      id: order, state: "kept", revision: 4, currency: "VND", total_minor: 100, fee_minor: 0, discount_minor: 0,
      appointment: null, pickup_store_id: null, can_book: false, lines: [], units: [], shipments: [], workshop: [], transfers: [], refunds: [],
      aftercare: { cancel_pickup: false, cancel_shipment_ids: [], return_units: [], return_claims: [] },
    } }));
    const unit = { line_id: "bike", name: "Giant Escape Disc 2", size: "M", saved_with_order: true };
    await page.route(`**/api/orders/${order}/warranty`, (route) => route.fulfill({ json: [
      { ...unit, unit_id: "one", ordinal: 1, received_at: "2026-12-20T03:00:00Z", terms: [
        { ...frame, ends_on: "2031-12-20" }, { ...frame, part: { vi: "Phuộc", en: "Fork" }, term: 12, ends_on: null },
      ] },
      { ...unit, unit_id: "two", ordinal: 2, received_at: null, terms: [{ ...frame, ends_on: null }] },
    ] }));
    await page.goto(`/orders/${order}`);
    await expect(page.getByText(vi ? "Khung xe: đến 20 thg 12, 2031" : "Frame: until Dec 20, 2031")).toBeVisible();
    await expect(page.getByText(vi ? /Phuộc: chưa xác định ngày hết hạn/ : /Fork: end date unknown/)).toBeVisible();
    await expect(page.getByText(vi ? "Món 2 · Chưa ghi nhận ngày bàn giao" : "Unit 2 · No handover date recorded")).toBeVisible();
    await page.getByText(vi ? "Điều kiện bảo hành" : "Warranty terms").press("Enter");
    await expect(page.getByRole("link", { name: "giant.vn" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });
}
