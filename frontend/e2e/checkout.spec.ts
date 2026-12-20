import { expect, test, type Page } from "@playwright/test";

async function reviewPickup(page: Page, free = false) {
  const before = await page.request.get("/api/products/e2e-checkout");
  const stock = (await before.json()).variants[0].available;
  await page.goto("/gear/e2e-checkout");
  await page.getByRole("button", { name: "Thêm vào giỏ (không lắp đặt)" }).click();
  await expect(page.getByText("Đã thêm vào giỏ hàng.")).toBeVisible();
  await page.goto("/cart");
  await page.getByRole("link", { name: "Tiếp tục thanh toán" }).click();
  await expect(page.getByRole("heading", { name: "Thanh toán", exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "Họ và tên" }).fill("Browser Buyer");
  await page.getByRole("textbox", { name: "Email" }).fill("buyer@example.test");
  await page.getByRole("textbox", { name: "Điện thoại" }).fill("0900000000");
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Nhận hàng" })).toBeFocused();
  await page.getByRole("combobox", { name: "Cửa hàng", exact: true }).selectOption({ label: "Thành phố Hồ Chí Minh" });
  if (free) await page.getByRole("textbox", { name: "Mã 1" }).fill("E2E-FREE");
  const review = page.getByRole("button", { name: "Kiểm tra đơn", exact: true });
  await review.click();
  await page.getByRole("combobox", { name: "Giờ nhận hàng" }).selectOption({ index: 1 });
  await review.click();
  await expect(page.getByRole("heading", { name: "Kiểm tra đơn" })).toBeFocused();
  await expect(page.getByText("Tổng thanh toán", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
  return stock;
}

test("reviews pickup then retries a lost zero-payment response without duplicating the sale", async ({ page, isMobile, browser }) => {
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: isMobile ? "dark" : "light" });
  const stock = await reviewPickup(page, true);
  const attempts: string[] = [];
  let firstOrder = "";
  await page.route("**/api/orders", async (route) => {
    attempts.push(route.request().headers()["idempotency-key"]);
    if (attempts.length > 1) return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    firstOrder = (await response.json()).order_id;
    await route.abort();
  });
  const place = page.getByRole("button", { name: "Đặt đơn không cần thanh toán" });
  await place.click();
  await expect(page.getByRole("alert")).toHaveText("Không thể hoàn tất yêu cầu. Hãy thử lại.");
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
  expect(attempts).toEqual([attempts[0], attempts[0]]);
  const order = await page.request.get(`/api/orders/${firstOrder}`);
  expect(await order.json()).toMatchObject({ id: firstOrder, state: "kept", total_minor: 0 });
  const after = await page.request.get("/api/products/e2e-checkout");
  expect((await after.json()).variants[0].available).toBe(stock - 1);
});

test("uses persisted capture status instead of the payment return query", async ({ page, isMobile, baseURL }) => {
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: isMobile ? "dark" : "light" });
  const stock = await reviewPickup(page);
  const placement = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/orders" && response.request().method() === "POST");
  await page.getByRole("button", { name: "Tiếp tục thanh toán bằng thẻ" }).click();
  const { order_id: id } = await (await placement).json();
  const orderPath = `/orders/${id}`;
  await expect(page.getByRole("heading", { name: "Đơn hàng đang chờ xác nhận" })).toBeVisible();
  await page.goto(`${orderPath}?status=paid`);
  await expect(page.getByRole("status").getByText("Đơn hàng đang chờ xác nhận")).toBeVisible();
  const pending = await page.request.get(`/api${orderPath}`);
  expect(await pending.json()).toMatchObject({ state: "pending", appointment: { state: "held" } });
  for (let attempt = 0; attempt < 2; attempt += 1) {
    const captured = await page.request.post(`/api/e2e${orderPath}/capture`, { headers: { Origin: baseURL! } });
    expect(await captured.json()).toEqual({ state: "kept" });
  }
  await page.getByRole("button", { name: "Cập nhật trạng thái" }).click();
  await expect(page.getByRole("status").getByText("Đơn hàng đã được xác nhận")).toBeVisible();
  await expect(page.getByText(/Đã đặt lịch/)).toBeVisible();
  expect((await (await page.request.get("/api/products/e2e-checkout")).json()).variants[0].available).toBe(stock - 1);
});

test("cancels a captured pickup order and safely retries a lost response", async ({ page, baseURL }) => {
  const stock = await reviewPickup(page);
  const placement = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/orders" && response.request().method() === "POST");
  await page.getByRole("button", { name: "Tiếp tục thanh toán bằng thẻ" }).click();
  const { order_id: id } = await (await placement).json();
  const path = `/orders/${id}`;
  expect((await page.request.post(`/api/e2e${path}/capture`, { headers: { Origin: baseURL! } })).ok()).toBe(true);
  await page.goto(path);
  const cancel = page.getByRole("button", { name: "Hủy toàn bộ hàng nhận tại cửa hàng" });
  await expect(cancel).toBeDisabled();
  const attempts: { key: string; body: unknown }[] = [];
  await page.route(`**/api${path}/cancel`, async (route) => {
    attempts.push({ key: route.request().headers()["idempotency-key"], body: route.request().postDataJSON() });
    if (attempts.length > 1) return route.continue();
    expect((await route.fetch()).ok()).toBe(true);
    await route.abort();
  });
  await page.getByRole("checkbox", { name: "Tôi muốn hủy các món hàng này" }).check();
  await cancel.click();
  await page.getByRole("button", { name: "Gửi lại cùng yêu cầu" }).click();
  await expect(page.getByText("Đã hủy hàng nhận tại cửa hàng", { exact: true })).toBeVisible();
  await expect(page.getByText(/Chờ hoàn tiền — chưa hoàn/)).toBeVisible();
  expect(attempts).toHaveLength(2);
  expect(attempts[0].key).toBeTruthy();
  expect(attempts[1]).toEqual(attempts[0]);
  expect(attempts[0].body).toMatchObject({ shipment_ids: [] });
  const detail = await (await page.request.get(`/api${path}`)).json();
  expect(detail.refunds).toEqual([{ amount_minor: detail.total_minor, status: "due", includes_delivery_fee: false }]);
  expect((await (await page.request.get("/api/products/e2e-checkout")).json()).variants[0].available).toBe(stock);
});
