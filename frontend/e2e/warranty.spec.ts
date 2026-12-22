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

for (const colorScheme of ["light", "dark"] as const) {
  test("staff record and correct a frame serial " + colorScheme, async ({ page }) => {
    const vi = colorScheme === "dark";
    await page.addInitScript((v) => localStorage.setItem("tori-locale", v ? "vi" : "en"), vi);
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.route("**/api/me", (route) => route.fulfill({ json: { email: "staff@example.test", role: "staff" } }));
    await page.route(`**/api/admin/orders/${order}`, (route) => route.fulfill({ json: {
      id: order, state: "kept", payment_reviews: [], operator_store_id: 1, shipments: [], transfers: [], returns: [], pickup: null, units: [],
    } }));
    const unit = { unit_id: "one", line_id: "bike", ordinal: 1, name: "Giant Escape Disc 2", size: "M", received_at: "2026-12-20T03:00:00Z",
      saved_with_order: true, terms: [], serial: null as string | null, can_record_serial: true, requests: [] };
    await page.route(`**/api/admin/orders/${order}/warranty`, (route) => route.fulfill({ json: [unit] }));
    const sent: object[] = [];
    await page.route(`**/api/admin/orders/${order}/units/one/serial`, (route) => {
      sent.push(route.request().postDataJSON());
      if (sent.length === 2) return route.fulfill({ status: 409, json: { detail: { code: "serial_taken" } } });
      unit.serial = String(route.request().postDataJSON().serial);
      return route.fulfill({ json: { serial: unit.serial } });
    });
    await page.goto(`/admin/orders/${order}`);
    const field = page.getByLabel(vi ? "Số khung trên xe" : "Serial on the frame");
    await field.fill("K1234");
    await field.press("Enter");
    await expect(page.getByText(vi ? "Đã lưu." : "Saved.")).toBeVisible();
    await field.fill("K1235");
    await page.getByLabel(vi ? "Lý do sửa" : "Reason for the correction").fill("Typo");
    await page.getByRole("button", { name: vi ? "Sửa số khung" : "Correct serial" }).click();
    await expect(page.getByText(vi ? /đã thuộc về một xe khác/ : /already belongs to another bike/)).toBeVisible();
    expect(sent).toEqual([{ serial: "K1234", previous: null, reason: null }, { serial: "K1235", previous: "K1234", reason: "Typo" }]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });

  test("a customer reads the frame serial on my bikes " + colorScheme, async ({ page }) => {
    const vi = colorScheme === "dark";
    await page.addInitScript((v) => localStorage.setItem("tori-locale", v ? "vi" : "en"), vi);
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    const bike = { order_id: order, sku: "TORI-GIANT-ESCAPE-DISC-2-3", ordinal: 1, name: "Giant Escape Disc 2", active: false,
      size: "M", finish: "Asphalt Green", revision: 2, lot: "B12", received_at: "2026-12-01", media: null, events: [], notices: [], returns: [] };
    await page.route("**/api/me/bikes", (route) => route.fulfill({ json: [
      { ...bike, bike_unit_id: "one", serial: "K1234" }, { ...bike, bike_unit_id: "two", serial: null },
    ] }));
    await page.goto("/me/bikes");
    await expect(page.getByText(vi ? "Số khung: K1234" : "Frame serial: K1234")).toBeVisible();
    await expect(page.getByText(vi ? "Số khung: chưa ghi nhận" : "Frame serial: not recorded")).toBeVisible();
  });
}
