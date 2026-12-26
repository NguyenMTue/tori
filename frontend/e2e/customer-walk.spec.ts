import { expect, test, type Page } from "@playwright/test";

async function addToCart(page: Page, sku: string) {
  const { checkout_id, revision } = await (await page.request.get("/api/cart")).json();
  const line = await page.request.put(`/api/cart/lines/${sku}`, {
    headers: { Origin: new URL(page.url()).origin }, data: { checkout_id, revision, quantity: 1 },
  });
  expect(line.ok(), await line.text()).toBe(true);
}

test("the review of an order names the size and colour of each bike", async ({ page }) => {
  await page.goto("/");
  await addToCart(page, "TORI-TREK-MARLIN-6-GEN-3-4");
  await page.goto("/checkout");
  await page.getByRole("textbox", { name: "Họ và tên" }).fill("Walk Buyer");
  await page.getByRole("textbox", { name: "Email" }).fill("walk-buyer@example.test");
  await page.getByRole("textbox", { name: "Điện thoại" }).fill("0900000088");
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  await page.getByRole("combobox", { name: "Cửa hàng", exact: true }).selectOption({ label: "Thành phố Hồ Chí Minh" });
  await page.getByRole("button", { name: "Kiểm tra đơn", exact: true }).click();
  await page.getByRole("combobox", { name: "Giờ nhận hàng" }).selectOption({ index: 1 });
  await page.getByRole("button", { name: "Kiểm tra đơn", exact: true }).click();
  await expect(page.locator(".checkout-review .cart-lines li")).toHaveText(/^Trek Marlin 6 Gen 3 · 1 × .* · Cỡ S, Lava$/);
});
