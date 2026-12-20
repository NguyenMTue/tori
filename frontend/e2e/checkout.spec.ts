import { expect, test, type Page } from "@playwright/test";
import { build } from "vite";

async function reviewPickup(page: Page, free = false) {
  const before = await page.request.get("/api/products/e2e-checkout");
  const stock = (await before.json()).variants[0].available;
  await page.goto("/gear/e2e-checkout");
  await page.getByRole("button", { name: "Thêm vào giỏ (không lắp đặt)" }).click();
  await expect(page.getByText("Đã thêm vào giỏ hàng.")).toBeVisible();
  await page.goto("/cart");
  await page.getByRole("link", { name: "Tiếp tục thanh toán" }).click();
  await expect(page.getByRole("heading", { name: "Thanh toán", exact: true })).toBeVisible();
  const name = page.getByRole("textbox", { name: "Họ và tên" });
  await name.fill("   ");
  await page.getByRole("textbox", { name: "Email" }).fill("buyer@example.test");
  await page.getByRole("textbox", { name: "Điện thoại" }).fill("0900000000");
  const next = page.getByRole("button", { name: "Tiếp tục", exact: true });
  await next.click();
  await expect(page.getByRole("alert")).toHaveText("Hãy kiểm tra lại các thông tin đã nhập.");
  await name.fill(" Browser Buyer ");
  await next.click();
  await selectPickup(page, free);
  return stock;
}

async function selectPickup(page: Page, free: boolean) {
  await expect(page.getByRole("heading", { name: "Nhận hàng" })).toBeFocused();
  await expect(page.getByText("Mã giảm giá chỉ áp dụng cho sản phẩm, không áp dụng cho dịch vụ xưởng.")).toBeVisible();
  await page.getByRole("combobox", { name: "Cửa hàng", exact: true }).selectOption({ label: "Thành phố Hồ Chí Minh" });
  if (free) await page.getByRole("textbox", { name: "Mã 1" }).fill("E2E-FREE");
  const review = page.getByRole("button", { name: "Kiểm tra đơn", exact: true });
  await review.click();
  await page.getByRole("combobox", { name: "Giờ nhận hàng" }).selectOption({ index: 1 });
  await review.click();
  await expect(page.getByRole("heading", { name: "Kiểm tra đơn" })).toBeFocused();
  await expect(page.getByText("Tổng thanh toán", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
}

test("reviews pickup then retries a lost zero-payment response without duplicating the sale", async ({ page, isMobile, browser }) => {
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: isMobile ? "dark" : "light" });
  const stock = await reviewPickup(page, true);
  const attempts: string[] = [];
  let firstOrder = "";
  await page.route("**/api/orders", async (route) => {
    attempts.push(route.request().headers()["idempotency-key"]);
    if (attempts.length === 1) {
      const response = await route.fetch({ postData: { ...route.request().postDataJSON(), name: "" } });
      expect(response.status()).toBe(422);
      return route.fulfill({ response });
    }
    expect(route.request().postDataJSON().name).toBe("Corrected Buyer");
    if (attempts.length > 2) return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    firstOrder = (await response.json()).order_id;
    await route.abort();
  });
  const place = page.getByRole("button", { name: "Đặt đơn không cần thanh toán" });
  await place.click();
  await expect(page.getByRole("heading", { name: "Liên hệ" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText("Hãy kiểm tra lại các thông tin đã nhập.");
  await page.getByRole("textbox", { name: "Họ và tên" }).fill(" Corrected Buyer ");
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  await selectPickup(page, true);
  await place.click();
  await expect(page.getByRole("alert")).toHaveText("Không thể hoàn tất yêu cầu. Hãy thử lại.");
  await expect(page.getByRole("button", { name: "Quay lại", exact: true })).toBeDisabled();
  await place.click();
  await expect(page.getByRole("heading", { name: "Đơn hàng đã được xác nhận" })).toBeVisible();
  await expect(page.getByText(firstOrder, { exact: true })).toBeVisible();
  await expect(page).toHaveURL(`/orders/${firstOrder}/result`);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Đơn hàng đã được xác nhận" })).toBeVisible();
  await page.getByRole("link", { name: "Xem chi tiết đơn hàng" }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(`/orders/${firstOrder}`);
  await expect(page.getByRole("heading", { name: "Chi tiết đơn hàng" })).toBeFocused();
  await expect(page.getByText(/Đã đặt lịch/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
  const stranger = await browser.newPage();
  try {
    const url = page.url();
    const orderURL = new URL(`/api/orders/${firstOrder}`, url).href;
    expect((await stranger.request.get(orderURL)).status()).toBe(401);
    expect((await stranger.request.get(new URL("/api/cart", url).href)).ok()).toBe(true);
    expect((await stranger.request.get(orderURL)).status()).toBe(404);
    await stranger.goto(url);
    await expect(stranger.getByText(/Không thể mở đơn hàng/)).toBeVisible();
    await expect(stranger.getByText(firstOrder, { exact: true })).toHaveCount(0);
  } finally {
    await stranger.close();
  }
  expect(attempts).toHaveLength(3);
  expect(attempts[0]).not.toBe(attempts[1]);
  expect(attempts[1]).toBe(attempts[2]);
  const order = await page.request.get(`/api/orders/${firstOrder}`);
  expect(await order.json()).toMatchObject({ id: firstOrder, state: "kept", total_minor: 0 });
  const after = await page.request.get("/api/products/e2e-checkout");
  expect((await after.json()).variants[0].available).toBe(stock - 1);
});

test("resumes a payment session and retries a card decline without marking orders paid in the browser", async ({ page, isMobile }) => {
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: isMobile ? "dark" : "light" });
  const stock = await reviewPickup(page);
  const placement = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/orders" && response.request().method() === "POST");
  await page.getByRole("button", { name: "Tiếp tục thanh toán bằng thẻ" }).click();
  const { order_id: id } = await (await placement).json();
  const orderPath = `/orders/${id}`;
  await expect(page.getByRole("heading", { name: "Xác nhận thanh toán bằng thẻ" })).toBeFocused();
  await page.getByRole("button", { name: "Mở phiên thanh toán" }).click();
  await expect(page.getByRole("status")).toHaveText(/Chưa thể mở thanh toán/);
  await page.goto(`${orderPath}?status=paid`);
  await expect(page.getByRole("status").getByText("Đơn hàng đang chờ xác nhận")).toBeVisible();
  const pending = await page.request.get(`/api${orderPath}`);
  expect(await pending.json()).toMatchObject({ state: "pending", appointment: { state: "held" } });

  const fixture = await build({ define: { "process.env.NODE_ENV": '"production"' }, build: { write: false, lib: { entry: "e2e/payment-confirmation.fixture.tsx", name: "PaymentFixture", formats: ["iife"] } } });
  const emitted = Array.isArray(fixture) ? fixture[0] : fixture;
  if (!emitted || !("output" in emitted)) throw new Error("Expected one payment fixture bundle");
  const bundle = emitted.output.find((item) => item.type === "chunk");
  if (!bundle) throw new Error("Missing payment fixture bundle");
  await page.route("**/payment-test-fixture.js", (route) => route.fulfill({ contentType: "text/javascript", body: bundle.code }));
  await page.route(`**/checkout?payment=${id}`, (route) => route.fulfill({ contentType: "text/html", body: '<meta name="viewport" content="width=device-width, initial-scale=1"><div id="root"></div><script src="/payment-test-fixture.js"></script>' }));
  let sessionChecks = 0;
  await page.route(`**/api${orderPath}/session`, (route) => route.fulfill({ json: ++sessionChecks === 1 ? { state: "checking", client_secret: null } : { state: "open", client_secret: id } }));
  let confirmations = 0;
  await page.route(`**/api/e2e${orderPath}/capture`, async (route) => {
    if (++confirmations === 1) return route.fulfill({ status: 402 });
    const capture = await route.fetch();
    expect(await capture.json()).toEqual({ state: "kept" });
    await route.abort();
  });
  await page.goto(`/checkout?payment=${id}`);
  await page.getByRole("button", { name: "Mở phiên thanh toán" }).click();
  await expect(page.getByRole("status")).toHaveText(/Chưa thể mở thanh toán/);
  await page.getByRole("button", { name: "Kiểm tra lại phiên thanh toán" }).click();
  const confirm = page.getByRole("button", { name: "Confirm test card" });
  await confirm.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toHaveText("Test card declined. Try again.");
  expect((await (await page.request.get(`/api${orderPath}`)).json()).state).toBe("pending");
  await confirm.click();
  await expect(page).toHaveURL(`${orderPath}/result`);
  await expect(page.getByRole("heading", { name: "Đơn hàng đã được xác nhận" })).toBeVisible();
  expect((await (await page.request.get(`/api${orderPath}`)).json()).appointment.state).toBe("booked");
  expect((await (await page.request.get("/api/products/e2e-checkout")).json()).variants[0].available).toBe(stock - 1);
});
