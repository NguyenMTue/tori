import { expect, test } from "@playwright/test";

test("reviews pickup then retries a lost zero-payment response without duplicating the sale", async ({ page, isMobile }) => {
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: isMobile ? "dark" : "light" });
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
  await page.getByRole("textbox", { name: "Mã 1" }).fill("E2E-FREE");
  const review = page.getByRole("button", { name: "Kiểm tra đơn", exact: true });
  await review.click();
  await page.getByRole("combobox", { name: "Giờ nhận hàng" }).selectOption({ index: 1 });
  await review.click();
  await expect(page.getByRole("heading", { name: "Kiểm tra đơn" })).toBeFocused();
  await expect(page.getByText("Tổng thanh toán", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);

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
  expect(attempts).toEqual([attempts[0], attempts[0]]);
  const order = await page.request.get(`/api/orders/${firstOrder}`);
  expect(await order.json()).toMatchObject({ id: firstOrder, state: "kept", total_minor: 0 });
  const after = await page.request.get("/api/products/e2e-checkout");
  expect((await after.json()).variants[0].available).toBe(stock - 1);
});
