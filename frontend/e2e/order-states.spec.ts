import { expect, test, type Page } from "@playwright/test";

const id = "e0af9251-d199-4575-b2ca-59a20ae39ab2";
const parcel = { id: "parcel", store_id: 1, status: "shipped", promised_on: "2026-12-26", tracking: "VN1", cash_delivery_attempts: 0 };
const cash = { method: "cash_delivery", state: "cash_due", amount_minor: 850000, currency: "VND" };
const customerOrder = {
  id, state: "kept", payment_status: "unpaid", revision: 1, currency: "VND", total_minor: 850000, fee_minor: 0, discount_minor: 0,
  appointment: null, pickup_store_id: null, pickup_earliest_at: null, can_book: false, workshop_management: false,
  lines: [], units: [], shipments: [], transfers: [], refunds: [], workshop: [],
  aftercare: { cancel_pickup: false, cancel_shipment_ids: [], return_units: [], return_claims: [] },
};
const deskOrder = {
  id, state: "kept", payment_reviews: [], operator_store_id: 1, pickup: null,
  shipments: [], transfers: [], units: [], returns: [],
};
const locales = ["vi", "en"] as const;

async function open(page: Page, locale: (typeof locales)[number], path: string, json: object) {
  await page.addInitScript((value) => localStorage.setItem("tori-locale", value), locale);
  if (path.startsWith("/admin")) await page.route("**/api/me", (route) => route.fulfill({ json: { email: "staff@example.test", role: "staff" } }));
  await page.route("**/api/**/warranty", (route) => route.fulfill({ json: [] }));
  await page.route(`**/api${path}`, (route) => route.fulfill({ json }));
  await page.goto(path);
}

for (const locale of locales) test(`the desk reads what an inspection does to an exchange in ${locale}`, async ({ page }) => {
  const claim = { id: "claim", unit_id: "unit", status: "approved", reason: "Small", condition: null, verified_issue: null, inspection_reason: null,
    exchange: { sku: "HELMET-L", options: {}, reserved: true, expires_at: "2099-01-01T00:00:00Z" } };
  await open(page, locale, `/admin/orders/${id}`, { ...deskOrder, returns: [claim] });
  await expect(page.locator(".admin-panel ul > li")).toHaveText(locale === "vi" ? [
    "“Có thể bán” và “Chưa sử dụng”: vẫn đổi hàng, món mới tiếp tục được giữ nếu tiếp nhận trước khi hết hạn giữ.",
    "“Hư hỏng”, “Có lỗi”, “Sai sản phẩm” hoặc “Không vừa”, trừ khi chọn “Không đủ điều kiện”: không đổi nữa, chuyển thành trả hàng và hoàn tiền. Món mới không còn được giữ.",
    "“Không đủ điều kiện”, dù tình trạng nào: không đổi và không hoàn tiền. Món mới không còn được giữ.",
  ] : [
    "“saleable” and “unused”: the exchange goes on and the new item stays held if you receive the item before the hold ends.",
    "“damaged”, “faulty”, “wrong” or “wrong fit”, unless “ineligible” is chosen: no exchange. It becomes a return with a refund, and the new item is no longer held.",
    "“ineligible”, in either condition: no exchange and no refund. The new item is no longer held.",
  ]);
});

for (const locale of locales) test(`an unpaid cash order says so to customer and desk in ${locale}`, async ({ page }) => {
  await open(page, locale, `/orders/${id}`, { ...customerOrder, shipments: [parcel], cash });
  await expect(page.getByText(locale === "vi" ? "Chưa thanh toán. Hãy trả 850.000 ₫ tiền mặt khi nhận hàng." : "Not paid yet. Pay ₫850,000 in cash when you receive the order.")).toBeVisible();
  await open(page, locale, `/admin/orders/${id}`, { ...deskOrder, shipments: [parcel], cash });
  await expect(page.getByText(locale === "vi" ? "Chưa thanh toán · Cần thu 850.000 ₫" : "Unpaid · Collect ₫850,000")).toBeVisible();
  await expect(page.getByText(locale === "vi" ? "Trang này không ghi nhận được tiền mặt" : "This page cannot record cash")).toBeVisible();
  await expect(page.getByRole("button", { name: locale === "vi" ? "Xác nhận đã giao" : "Mark delivered" })).toHaveCount(0);
});

for (const locale of locales) test(`a missed cash delivery says what comes next in ${locale}`, async ({ page }) => {
  await open(page, locale, `/orders/${id}`, { ...customerOrder, cash, shipments: [{ ...parcel, cash_delivery_attempts: 1 }] });
  await expect(page.getByText(locale === "vi" ? "Lần giao đầu không gặp bạn. Chúng tôi sẽ giao thêm một lần nữa." : "We missed you on the first visit. We will try once more.")).toBeVisible();
  for (const [status, customer, desk] of locale === "vi"
    ? [["returning", "Đang chuyển về cửa hàng", "Đang chuyển về cửa hàng"], ["returned", "Đã về cửa hàng", "Đã về cửa hàng"]]
    : [["returning", "Going back to the store", "going back to the store"], ["returned", "Back at the store", "back at the store"]]) {
    const shipments = [{ ...parcel, status, cash_delivery_attempts: 2 }];
    await open(page, locale, `/orders/${id}`, { ...customerOrder, cash: { ...cash, state: "void" }, shipments });
    await expect(page.getByText(locale === "vi" ? "Bạn không cần trả gì cho đơn này." : "You do not need to pay anything for this order.", { exact: true })).toBeVisible();
    await expect(page.getByRole("listitem").filter({ hasText: customer })).toContainText(locale === "vi" ? "Bạn không phải trả tiền." : "You have nothing to pay.");
    await open(page, locale, `/admin/orders/${id}`, { ...deskOrder, cash: { ...cash, state: "void" }, shipments });
    await expect(page.getByText(desk)).toBeVisible();
  }
});

for (const locale of locales) test(`workshop services are named in the page's language in ${locale}`, async ({ page }) => {
  const booking = { id: "visit", order_id: null, name: "Repair Assessment", name_en: "Repair Assessment", name_vi: "Đánh giá sửa chữa", service_code: "quick-check", store_id: 1,
    store_name_en: "Tori Hanoi", store_name_vi: "Tori Hà Nội", revision: 1, state: "booked", starts_at: "2099-06-01T03:00:00Z", ends_at: "2099-06-01T03:30:00Z" };
  const name = page.getByRole("heading", { name: locale === "vi" ? "Đánh giá sửa chữa" : "Repair Assessment" });
  await page.route("**/api/bookings/visit", (route) => route.fulfill({ json: booking }));
  await page.route("**/api/admin/desk-stores", (route) => route.fulfill({ json: [{ id: 1, name_vi: "Hà Nội", name_en: "Hanoi" }] }));
  await page.route("**/api/admin/workshop-calendar/1/*", (route) => route.fulfill({ json: { revision: 1, intervals: [], bookings: [booking] } }));
  await open(page, locale, "/workshop/bookings/visit", booking);
  await expect(name).toBeVisible();
  await open(page, locale, "/admin/workshop-calendar", {});
  await expect(name).toBeVisible();
});

for (const locale of locales) test(`a collected order does not show its booked slot as the collection time in ${locale}`, async ({ page }) => {
  const pickup = { store_id: 1, starts_at: "2026-12-26T02:00:00Z", state: "collected" };
  await open(page, locale, `/orders/${id}`, { ...customerOrder, appointment: pickup });
  await expect(page.getByText(locale === "vi" ? "Đã nhận hàng" : "Collected", { exact: true })).toBeVisible();
  await open(page, locale, `/admin/orders/${id}`, { ...deskOrder, pickup });
  await expect(page.getByText(locale === "vi" ? "Đã nhận hàng" : "collected", { exact: true })).toBeVisible();
});

for (const locale of locales) test(`delivery dates are in the page's format in ${locale}`, async ({ page }) => {
  const date = locale === "vi" ? "26 thg 12, 2026" : "Dec 26, 2026";
  const aftercare = { ...customerOrder.aftercare, cancel_shipment_ids: ["parcel"] };
  await open(page, locale, `/orders/${id}`, { ...customerOrder, aftercare, shipments: [{ ...parcel, status: "preparing" }] });
  await expect(page.getByText(date)).toHaveCount(2);
  await open(page, locale, `/admin/orders/${id}`, { ...deskOrder, shipments: [parcel] });
  await expect(page.getByText(date)).toBeVisible();
});
