import { expect, test, type Page } from "@playwright/test";

const slot = "2099-06-01T08:00:00+07:00";
const stores = [{ id: 1, code: "hanoi", name_vi: "Tori Hà Nội", name_en: "Tori Hanoi" }, { id: 2, code: "hcmc", name_vi: "Tori TP. HCM", name_en: "Tori HCMC" }];
const visit = (code: string, extra: object) => ({ id: "visit", state: "booked", service_code: code, name: code, revision: 1, store_id: 2, store_name_en: "Tori HCMC", store_name_vi: "Tori TP. HCM", starts_at: slot, ends_at: "2099-06-01T08:30:00+07:00", ...extra });

/** Only the API answers given here; every other request fails, so nothing reaches the network. */
async function mock(page: Page, baseURL: string | undefined, answer: (path: string, method: string, body: unknown, headers: Record<string, string>) => object | undefined) {
  await page.addInitScript(() => { localStorage.setItem("tori-locale", "en"); });
  await page.route("**/*", (route) => new URL(route.request().url()).origin === baseURL ? route.fallback() : route.abort());
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    let body: unknown;
    try { body = request.postDataJSON(); } catch { body = request.postDataBuffer(); }
    const found = answer(path, request.method(), body, request.headers());
    return found ? route.fulfill(found) : route.fulfill({ status: 404, json: { detail: { code: "not_found" } } });
  });
}

test("books a free test ride for a bike a store has on the floor", async ({ page, baseURL }, testInfo) => {
  const bike = { variant_id: 7, sku: "SIR-M", product: "sirrus", name_en: "Sirrus", name_vi: "Sirrus", size: "M", finish: "Gloss", available: 1 };
  const posted: unknown[] = [];
  await mock(page, baseURL, (path, method, body, headers) => {
    if (path === "/stores") return { json: stores };
    if (path === "/test-rides/bikes") return { json: [{ ...bike, store_id: 1 }, { ...bike, variant_id: 8, size: "L", store_id: 2 }] };
    if (path === "/workshop/availability") return { json: { starts_at: [slot], service_revision: 1 } };
    if (path === "/bookings/assessment-session") return { status: 204 };
    if (path === "/bookings/test-rides" && method === "POST") {
      expect(headers["idempotency-key"]).toBeTruthy();
      posted.push(body);
      return { status: 201, json: visit("test-ride", { name: "Test Ride", visit: { name_en: "Sirrus", name_vi: "Sirrus", size: "L", finish: "Gloss" } }) };
    }
    if (path === "/bookings/visit") return { json: visit("test-ride", { name: "Test Ride", visit: { name_en: "Sirrus", name_vi: "Sirrus", size: "L", finish: "Gloss" } }) };
  });
  await page.goto("/test-ride?product=sirrus&store=hcmc");
  await expect(page.getByRole("heading", { name: "Book a test ride" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Store", exact: true })).toHaveValue("2");
  await expect(page.getByLabel("Bike and size")).toHaveValue("8");
  await page.getByLabel("Date", { exact: true }).fill("2099-06-01");
  await page.getByLabel("Time (Vietnam)").selectOption(slot);
  await page.getByLabel(/^Phone number or email/).fill("0901234567");
  await page.screenshot({ path: testInfo.outputPath("test-ride.png") });
  await page.getByRole("button", { name: "Confirm time" }).click();
  await expect(page).toHaveURL(/\/workshop\/bookings\/visit$/);
  await expect(page.getByText("Sirrus · L · Gloss")).toBeVisible();
  expect(posted).toEqual([{ store_id: 2, starts_at: slot, service_revision: 1, variant_id: 8, contact: "0901234567" }]);
});

test("books the free first-year service from the order page", async ({ page, baseURL }, testInfo) => {
  const order = { id: "order", state: "kept", revision: 1, currency: "VND", total_minor: 0, fee_minor: 0, discount_minor: 0, trade_in_minor: 2_000_000, appointment: null, pickup_store_id: null, pickup_earliest_at: null, can_book: false,
    lines: [], units: [], shipments: [], transfers: [], refunds: [], workshop: [], aftercare: null, workshop_management: false };
  const posted: unknown[] = [];
  await mock(page, baseURL, (path, method, body) => {
    if (path === "/orders/order") return { json: order };
    if (path === "/stores") return { json: stores };
    if (path === "/orders/order/first-service" && method === "GET") return { json: [{ unit_id: "unit", name: "Sirrus", size: "M", received_at: "2099-01-01T00:00:00Z", until: "2100-01-01T00:00:00Z", booking_id: null, booking_state: null, can_book: true }] };
    if (path === "/workshop/availability") return { json: { starts_at: [slot], service_revision: 1 } };
    if (path === "/bookings/assessment-session") return { status: 204 };
    if (path === "/orders/order/first-service" && method === "POST") { posted.push(body); return { status: 201, json: visit("first-year-service", {}) }; }
    if (path === "/bookings/visit") return { json: visit("first-year-service", { name: "First-Year Service", visit: { name: "Sirrus", size: "M" } }) };
  });
  await page.goto("/orders/order");
  await expect(page.getByText(/Sirrus · M · Free until/)).toBeVisible();
  await expect(page.locator('dt:text-is("Trade-in credit") + dd')).toHaveText("₫2,000,000");
  await page.getByRole("button", { name: "Book free service" }).click();
  await page.getByRole("combobox", { name: "Store", exact: true }).selectOption("2");
  await page.getByLabel("Date", { exact: true }).fill("2099-06-01");
  await page.getByLabel("Time (Vietnam)").selectOption(slot);
  await page.screenshot({ path: testInfo.outputPath("first-service.png") });
  await page.getByRole("button", { name: "Confirm time" }).click();
  await expect(page).toHaveURL(/\/workshop\/bookings\/visit$/);
  await expect(page.getByText(/A missed visit uses it/)).toBeVisible();
  expect(posted).toEqual([{ store_id: 2, starts_at: slot, service_revision: 1, unit_id: "unit" }]);
});

test("asks for a trade-in quote with a photo and sees the quoted credit", async ({ page, baseURL }, testInfo) => {
  const rows: object[] = [];
  const asked: unknown[] = [];
  await mock(page, baseURL, (path, method, body, headers) => {
    if (path === "/me") return { json: { email: "buyer@example.test", role: "customer" } };
    if (path === "/me/orders") return { json: [] };
    if (path === "/stores") return { json: stores };
    if (path === "/me/trade-ins") return { json: rows };
    if (path === "/trade-in-photos") { expect((body as Buffer).length).toBeGreaterThan(100); return { status: 201, json: { id: "photo" } }; }
    if (path === "/trade-ins" && method === "POST") {
      expect(headers["idempotency-key"]).toBeTruthy();
      asked.push(body);
      rows.push({ id: "t1", store_id: 1, bike: "Old Trek", condition: "Scratched", status: "quoted", credit_vnd: 2_000_000, note: null, order_id: null, requested_at: slot, updated_at: slot, revision: 2, photo_ids: ["photo"], usable: true });
      return { status: 201, json: rows[0] };
    }
  });
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Trade in your bike" })).toBeVisible();
  await page.getByLabel("Old bike (brand, model, year)").fill("Old Trek");
  await page.getByLabel("Condition").fill("Scratched");
  await page.getByLabel("Photos of the old bike").setInputFiles("e2e/sirrus.jpg");
  await page.getByRole("button", { name: "Ask for a quote" }).click();
  await expect(page.getByText("Request sent.", { exact: false })).toBeVisible();
  await expect(page.getByText(/Old Trek · Quoted · ₫2,000,000/)).toBeVisible();
  await expect(page.getByText("Bring the old bike when you come to collect the new one.", { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("trade-in.png"), fullPage: true });
  expect(asked).toEqual([{ store_id: 1, bike: "Old Trek", condition: "Scratched", photo_ids: ["photo"] }]);
});

test("store staff quote a trade-in credit", async ({ page, baseURL }, testInfo) => {
  const row = { id: "t1", store_id: 1, bike: "Old Trek", condition: "Scratched", status: "requested", credit_vnd: null, note: null, order_id: null, requested_at: slot, updated_at: slot, revision: 1, photo_ids: ["photo"], usable: false, customer_email: "buyer@example.test" };
  const decided: unknown[] = [];
  await mock(page, baseURL, (path, _method, body) => {
    if (path === "/me") return { json: { role: "staff", email: "staff@example.test" } };
    if (path === "/admin/trade-ins") return { json: decided.length ? [] : [row] };
    if (path === "/admin/trade-ins/t1/quote") { decided.push(body); return { json: { ...row, status: "quoted", credit_vnd: 2_000_000, revision: 2 } }; }
  });
  await page.goto("/admin/trade-ins");
  await expect(page.getByText("buyer@example.test")).toBeVisible();
  await expect(page.getByRole("img", { name: "Photo 1" })).toHaveAttribute("src", "/api/admin/trade-ins/t1/photos/photo");
  await page.getByLabel("Credit (VND)").fill("2000000");
  await page.screenshot({ path: testInfo.outputPath("trade-in-desk.png") });
  await page.getByRole("button", { name: "Send quote" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  expect(decided).toEqual([{ revision: 1, credit_vnd: 2_000_000, note: null }]);
});
