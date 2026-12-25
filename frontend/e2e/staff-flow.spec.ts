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

  test(`a trade-in quote and a warranty answer say beside the button what happened in ${locale}`, async ({ page }) => {
    const bike = { id: "t1", store_id: 1, bike: "Old bike", condition: "Scratched", status: "requested", credit_vnd: null, note: null, order_id: null, requested_at: "2030-01-01T03:00:00Z", revision: 1, photo_ids: [], usable: false, customer_email: "a@example.test" };
    const unit = { unit_id: "u1", name: "Escape", sku: "E-1", size: "M", ordinal: 1, serial: "S-1", can_record_serial: false, delivered_at: "2030-01-01T03:00:00Z", terms: [], can_request: false, next_steps: ["accepted", "refused"], requests: [{ id: "w1", status: "requested", description: "Brake noise", requested_at: "2030-01-02T03:00:00Z", note: null }] };
    let refuse = true;
    await desk(page, locale, { "/api/admin/trade-ins": Array.from({ length: 6 }, (_, index) => ({ ...bike, id: `t${index}` })), [`/api/admin/orders/${orderId}/warranty`]: [unit] });
    await page.route(/\/(trade-ins\/t5\/quote|warranty-requests\/w1)$/, (route) => refuse
      ? route.fulfill({ status: 409, json: { detail: { code: route.request().url().endsWith("quote") ? "trade_in_credit_required" : "reason_required" } } })
      : route.fulfill({ json: { ...bike, status: "quoted", credit_vnd: 1, proposed_vnd: null } }));
    const done = page.getByRole("main").getByRole("status").filter({ hasText: vi ? "Đã lưu." : "Saved." });
    await page.goto("/admin/trade-ins");
    const last = page.getByRole("article").nth(5);
    const quote = last.getByRole("button", { name: vi ? "Gửi báo giá" : "Send quote" });
    await quote.click();
    await expect(last.getByRole("alert")).toHaveText(vi ? "Hãy nhập số tiền thu cũ." : "Enter the credit amount.");
    await expect(last.getByRole("alert")).toBeInViewport();
    refuse = false;
    await quote.click();
    await expect(done).toBeFocused();
    refuse = true;
    await page.goto(`/admin/orders/${orderId}`);
    const answer = page.locator("form").filter({ has: page.getByRole("button", { name: vi ? "Từ chối" : "Refuse" }) });
    await answer.getByRole("button", { name: vi ? "Từ chối" : "Refuse" }).click();
    await expect(answer.getByRole("alert")).toHaveText(vi ? "Hãy ghi lý do để khách biết." : "Write the reason for the customer.");
    refuse = false;
    await answer.getByRole("button", { name: vi ? "Từ chối" : "Refuse" }).click();
    await expect(done).toBeFocused();
  });

  test(`the list of visits names the contact and an open warranty request opens at the request in ${locale}`, async ({ page }) => {
    const visit = { id: "0a1b2c3d-6da9-4daf-8a83-56dace17bf45", name: "Kiểm tra", name_en: "Assessment", name_vi: "Kiểm tra", store_id: 1, service_code: "repair-assessment", revision: 1, state: "booked", starts_at: "2030-01-03T03:00:00Z", ends_at: "2030-01-03T03:30:00Z" };
    const unit = { unit_id: "u1", name: "Escape", sku: "E-1", size: "M", ordinal: 1, serial: "S-1", can_record_serial: false, delivered_at: "2030-01-01T03:00:00Z", terms: [], can_request: false, next_steps: ["accepted"], requests: [{ id: "w1", status: "requested", description: "Brake noise", requested_at: "2030-01-02T03:00:00Z", note: null }] };
    await desk(page, locale, {
      "/api/admin/workshop/assessments": [{ ...visit, contact: "0901234567" }, { ...visit, id: "1a1b2c3d-6da9-4daf-8a83-56dace17bf45", contact: null }],
      "/api/admin/orders": [], "/api/admin/warranty-requests": [{ id: "w1", order_id: orderId, name: "Escape", status: "requested", requested_at: "2030-01-02T03:00:00Z" }],
      [`/api/admin/orders/${orderId}/warranty`]: [unit],
      [`/api/admin/orders/${orderId}`]: { ...order, units: Array.from({ length: 40 }, (_, index) => ({ id: `u${index}`, last_event_id: 0, owned_bike: null, name: "Bell", sku: `B-${index}`, size: null, finish: null, disposition: "active", shipment_id: null })) },
    });
    await page.goto("/admin/workshop/assessments");
    await expect(page.getByRole("button", { name: /0901234567/ })).toBeVisible();
    // Without a contact the number of the booking still tells two visits apart.
    await expect(page.getByRole("button", { name: /1a1b2c3d/ })).toBeVisible();
    await page.goto("/admin/orders");
    await page.getByRole("link", { name: "Escape" }).click();
    const request = page.getByRole("heading", { name: vi ? /^Yêu cầu bảo hành/ : /^Warranty request/ });
    await expect(request).toBeInViewport();
    await expect(request).toBeFocused();
  });

  test(`the order says why a step was refused in ${locale}`, async ({ page }) => {
    let code = "goods_needed_by_booking";
    await desk(page, locale, { [`/api/admin/orders/${orderId}`]: { ...order, pickup: { store_id: 1, starts_at: "2030-01-03T01:00:00Z", state: "booked" } } });
    await page.route("**/collect", (route) => route.fulfill({ status: 409, json: { detail: { code } } }));
    await page.goto(`/admin/orders/${orderId}`);
    const collect = page.getByRole("button", { name: vi ? "Xác nhận đã nhận hàng" : "Mark collected" });
    for (const [next, text] of [
      ["goods_needed_by_booking", vi ? "Lịch hẹn xưởng còn cần món hàng trong đơn này. Hãy hoàn tất lịch hẹn trước." : "A workshop booking still needs an item of this order. Finish the booking first."],
      ["pickup_not_ready", vi ? "Bước này đã được ghi nhận hoặc không còn làm được. Hãy tải lại đơn để xem trạng thái mới." : "This step was already recorded or is no longer possible. Reload the order to see its new state."],
      ["order_refunded", vi ? "Đơn này đã được hoàn tiền. Đừng giao hàng." : "This order was refunded. Do not hand over the items."],
      ["something_new", vi ? "Không thể xác nhận thay đổi. Hãy tải lại đơn." : "Could not confirm the change. Reload the order."],
    ]) {
      code = next;
      await collect.click();
      await expect(page.getByRole("alert").filter({ hasText: text })).toBeVisible();
    }
  });
}
