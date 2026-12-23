import { randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

// The policy the site will be served with. The map has to work under it.
const policy = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval' https://js.stripe.com https://*.js.stripe.com; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' blob: https://api.stripe.com; frame-src https://js.stripe.com https://*.js.stripe.com https://hooks.stripe.com; form-action 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'";
const line = [[106.69435, 10.7707], [106.6921, 10.7742], [106.6885, 10.7801], [106.6803, 10.7873], [106.6771, 10.7952]];
const path = "/orders/trip-browser-fixture";

type Trip = Record<string, unknown>;
function ride(over: Trip = {}): Trip {
  return {
    id: "trip", attempt: 1, pace: "demo", state: "moving", step: "on_way", fraction: .4, rate: 1 / 120, remaining_seconds: 72, position: line[2], speed: 1, failed_at: null, failed_reason: null, revision: 1,
    steps: [{ step: "left", at: "2027-01-12T02:00:00Z" }, { step: "on_way", at: "2027-01-12T02:00:10Z" }, { step: "near", at: null }, { step: "arrived", at: null }], ...over,
  };
}

/** An order page whose parcel the test moves by hand; everything else comes from the real build. */
async function openOrder(page: Page, first: { status?: string; place?: string | null; trip: Trip | null }) {
  const now = { status: "shipped", place: "Phường Phú Nhuận" as string | null, delivered_at: null as string | null, ...first };
  await page.route(`**/api${path}`, (route) => route.fulfill({ json: {
    id: "trip-browser-fixture", state: "kept", revision: 1, currency: "VND", total_minor: 480_000, fee_minor: 30_000, discount_minor: 0, appointment: null, pickup_store_id: null, can_book: false,
    lines: [{ id: "line", name: "Wahoo RPM Cadence Sensor", quantity: 1, size: null, finish: null }], units: [],
    shipments: [{ id: "parcel", status: now.status, promised_on: "2027-01-12", tracking: "TORI-1" }], workshop: [], transfers: [], refunds: [],
    aftercare: { cancel_pickup: false, cancel_shipment_ids: [], return_units: [], return_claims: [] },
  } }));
  await page.route(`**/api${path}/trips`, (route) => route.fulfill({ json: {
    server_time: "2027-01-12T02:00:48Z",
    deliveries: [{ shipment_id: "parcel", store_id: 1, status: now.status, promised_on: "2027-01-12", delivered_at: now.delivered_at, place: now.place, trip: now.trip }],
  } }));
  await page.route(`**/api${path}/trips/trip/road`, (route) => route.fulfill({ json: { store: "hcmc", bounds: [106.52, 10.62, 106.9, 10.96], line } }));
  await page.goto(path);
  return now;
}

const card = (page: Page) => page.getByRole("region", { name: "Giao hàng mô phỏng", exact: true });
const width = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

test("draws the city from our own host, under the strict policy, and rides along in 3D", async ({ page, baseURL }) => {
  const outside: string[] = [];
  const refused: string[] = [];
  page.on("request", (request) => { if (!/^(data|blob):/.test(request.url()) && !request.url().startsWith(baseURL!)) outside.push(request.url()); });
  page.on("console", (message) => { if (/Content Security Policy/i.test(message.text())) refused.push(message.text()); });
  await page.route((url) => url.pathname === path || url.pathname.endsWith(".js"), async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, headers: { ...response.headers(), "content-security-policy": policy } });
  });
  const tiles = page.waitForResponse((response) => response.url().endsWith(".pmtiles") && response.status() === 206);
  await openOrder(page, { trip: ride() });
  await tiles;
  await expect(card(page).locator(".trip-map[data-ready]")).toBeVisible({ timeout: 20_000 });
  await expect(card(page).getByRole("link", { name: "© OpenStreetMap" })).toBeVisible();
  await expect(card(page)).toContainText("không phải địa chỉ của bạn");
  const rider = card(page).getByRole("img", { name: "Chim Tori đang giao hàng" });
  const before = await rider.boundingBox();
  await expect.poll(async () => JSON.stringify(await rider.boundingBox())).not.toBe(JSON.stringify(before));
  const tilt = card(page).getByRole("button", { name: "Xem 3D" });
  await tilt.focus();
  await page.keyboard.press("Enter");
  await expect(card(page).getByRole("button", { name: "Xem từ trên xuống" })).toBeFocused();
  // The view rides with the bird, so the bird stays in the middle.
  const frame = (await card(page).locator(".trip-map").boundingBox())!;
  await expect.poll(async () => { const at = (await rider.boundingBox())!; return Math.abs(at.x + at.width / 2 - frame.x - frame.width / 2); }).toBeLessThan(6);
  expect(outside).toEqual([]);
  expect(refused).toEqual([]);
  expect(await width(page)).toBeLessThanOrEqual(0);
});

test("says every step in words and never delivers by itself", async ({ page }) => {
  const now = await openOrder(page, { status: "preparing", trip: null });
  await expect(card(page).getByRole("heading")).toHaveText("Cửa hàng đang chuẩn bị");
  await expect(card(page).getByRole("listitem").filter({ hasText: "Đang chuẩn bị" })).toHaveAttribute("aria-current", "step");
  Object.assign(now, { status: "shipped", trip: ride() });
  await expect(card(page).getByRole("heading")).toHaveText(/Đang tới, còn khoảng 80 giây/, { timeout: 15_000 });
  await expect(card(page)).toContainText("Dự kiến tới lúc 09:02");
  await expect(card(page).getByRole("listitem").filter({ hasText: "Đã rời cửa hàng" })).toContainText("09:00");
  now.trip = ride({ state: "arrived", step: "arrived", fraction: 1, rate: 0, remaining_seconds: 0, position: line[4] });
  await expect(card(page).getByRole("heading")).toHaveText("Đã tới nơi", { timeout: 10_000 });
  await expect(card(page)).toContainText("Nhân viên xác nhận sau khi bạn nhận hàng");
  Object.assign(now, { status: "delivered", delivered_at: "2027-01-12T02:03:00Z", trip: ride({ state: "delivered", step: "arrived", fraction: 1, rate: 0, remaining_seconds: 0, position: line[4] }) });
  await expect(card(page).getByRole("heading")).toHaveText("Đã giao", { timeout: 10_000 });
  await expect(card(page).getByRole("status").first()).toHaveText("Đã giao");
});

test("shows the drawn road when the map cannot open", async ({ page }) => {
  await page.addInitScript(() => {
    const real = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, ...rest: unknown[]) {
      return /webgl/.test(kind) ? null : (real as (...all: unknown[]) => unknown).call(this, kind, ...rest);
    } as typeof real;
  });
  await openOrder(page, { trip: ride() });
  await expect(card(page).getByRole("img", { name: /Hình vẽ chim Tori/ })).toBeVisible({ timeout: 20_000 });
  await expect(card(page)).toContainText("Không mở được bản đồ");
  await expect(card(page).getByRole("heading")).toContainText("Đang tới");
  await expect(card(page).getByRole("button", { name: "Xem 3D" })).toHaveCount(0);
});

test("shows the drawn road when the map file is missing or the parcel leaves the city", async ({ page }) => {
  await page.route("**/*.pmtiles", (route) => route.fulfill({ status: 404 }));
  const now = await openOrder(page, { trip: ride() });
  await expect(card(page)).toContainText("Không mở được bản đồ", { timeout: 20_000 });
  Object.assign(now, { place: null, trip: ride({ position: null }) });
  await page.reload();
  await expect(card(page)).toContainText("Bản đồ chỉ có cho nội thành");
  await expect(card(page).getByRole("button", { name: "Xem bản đồ" })).toHaveCount(0);
});

test("keeps still for reduced motion until asked", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  let opened = false;
  page.on("request", (request) => { opened ||= request.url().endsWith(".pmtiles"); });
  await openOrder(page, { trip: ride() });
  await expect(card(page).getByRole("img", { name: /Hình vẽ chim Tori/ })).toBeVisible();
  const bird = card(page).locator(".trip-bird");
  await expect(bird).not.toHaveAttribute("data-moving");
  expect(opened).toBe(false);
  await card(page).getByRole("button", { name: "Xem bản đồ" }).click();
  await expect(card(page).locator(".trip-map[data-ready]")).toBeVisible({ timeout: 20_000 });
  const rider = card(page).getByRole("img", { name: "Chim Tori đang giao hàng" });
  const place = await rider.boundingBox();
  await page.waitForTimeout(1500);
  expect(await rider.boundingBox()).toEqual(place);
  await card(page).getByRole("button", { name: "Cho chuyển động" }).click();
  await expect.poll(async () => JSON.stringify(await rider.boundingBox())).not.toBe(JSON.stringify(place));
});

test("keeps the names of both ends clear of the bird", async ({ page }) => {
  type Box = { x: number; y: number; width: number; height: number };
  const apart = (a: Box, b: Box) => a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;
  const now = await openOrder(page, { trip: ride({ state: "paused", step: "left", fraction: 0, rate: 0, position: line[0] }) });
  const rider = card(page).getByRole("img", { name: "Chim Tori đang giao hàng" });
  await expect(card(page).locator(".trip-map[data-ready]")).toBeVisible({ timeout: 20_000 });
  expect(apart((await rider.boundingBox())!, (await card(page).getByRole("img", { name: "Cửa hàng Tori" }).boundingBox())!)).toBe(true);
  now.trip = ride({ state: "arrived", step: "arrived", fraction: 1, rate: 0, remaining_seconds: 0, position: line[4] });
  await page.reload();
  await expect(card(page).locator(".trip-map[data-ready]")).toBeVisible({ timeout: 20_000 });
  await expect(card(page).getByRole("heading")).toHaveText("Đã tới nơi");
  expect(apart((await rider.boundingBox())!, (await card(page).getByRole("img", { name: /Phú Nhuận/ }).boundingBox())!)).toBe(true);
});

test("staff send a real order on its way and the buyer follows it", async ({ page, browser, baseURL, isMobile }) => {
  test.setTimeout(90_000);
  const headers = { Origin: baseURL! };
  const cart = await (await page.request.get("/api/cart")).json();
  const { checkout_id, revision } = await (await page.request.put("/api/cart/lines/TORI-WAHOO-RPM-CADENCE-SENSOR-1", { headers, data: { checkout_id: cart.checkout_id, revision: cart.revision, quantity: 1 } })).json();
  const quote = await page.request.post("/api/quotes", { headers, data: { checkout_id, revision, locale: "vi", delivery_locality: "ho-chi-minh", delivery_address: "1 Đường Thử, Phường Phú Nhuận, Thành phố Hồ Chí Minh" } });
  expect(quote.status(), await quote.text()).toBe(201);
  const placed = await page.request.post("/api/orders", { headers: { ...headers, "Idempotency-Key": randomUUID() }, data: { checkout_id, revision, quote_id: (await quote.json()).quote_id, name: "Trip Buyer", email: "trip-buyer@example.test", phone: "0900000000" } });
  const order = `/orders/${(await placed.json()).order_id}`;
  await page.request.post(`/api/e2e${order}/capture`, { headers });
  const context = await browser.newContext({ baseURL, viewport: page.viewportSize(), isMobile });
  try {
    const desk = await context.newPage();
    await desk.request.post("/api/auth/login", { headers, data: { email: "aftercare-staff@example.test", password: "aftercare-fixture" } });
    await desk.goto(`/admin${order}`);
    await desk.getByRole("button", { name: "Bắt đầu giao (mô phỏng)" }).click();
    await expect(card(desk).getByRole("heading")).toContainText(/Vừa rời cửa hàng|Đang tới/);
    expect(await width(desk)).toBeLessThanOrEqual(0);
    await page.goto(order);
    await expect(card(page).locator(".trip-map[data-ready]")).toBeVisible({ timeout: 20_000 });
    // Staff stop, hurry and skip with the keyboard; the buyer's page follows.
    const controls = desk.getByRole("group", { name: "Điều khiển mô phỏng" });
    await controls.getByRole("button", { name: "Tạm dừng" }).focus();
    await desk.keyboard.press("Enter");
    await expect(card(desk).getByRole("heading")).toHaveText("Đang tạm dừng");
    await expect(card(page).getByRole("heading")).toHaveText("Đang tạm dừng", { timeout: 15_000 });
    await controls.getByRole("button", { name: "Đi tiếp" }).click();
    await controls.getByRole("combobox", { name: "Tốc độ đi" }).selectOption("30");
    await expect(card(desk).getByRole("heading")).toHaveText("Đã tới nơi", { timeout: 20_000 });
    await expect(controls).toHaveCount(0);
    // Nobody was home: the reason reaches the buyer, and a new start is attempt 2.
    await desk.getByRole("textbox", { name: "Lý do giao hụt" }).fill("Không có người nhận");
    await desk.getByRole("button", { name: "Ghi nhận giao hụt" }).click();
    await expect(card(page).getByRole("heading")).toHaveText("Lần giao này chưa thành công", { timeout: 15_000 });
    await expect(card(page)).toContainText("Không có người nhận");
    await desk.getByRole("button", { name: "Giao lại (mô phỏng)" }).click();
    await expect(card(desk)).toContainText("Lần giao thứ 2");
    await controls.getByRole("button", { name: "Sang bước tiếp theo" }).click();
    await expect(card(desk).getByRole("heading")).toContainText("Đang tới");
    // The exact address stays on the server.
    expect(await (await page.request.get(`/api${order}/trips`)).text()).not.toContain("Đường Thử");
    await desk.getByRole("button", { name: "Xác nhận đã giao" }).click();
    await expect(card(page).getByRole("heading")).toHaveText("Đã giao", { timeout: 15_000 });
  } finally {
    await context.close();
  }
});
