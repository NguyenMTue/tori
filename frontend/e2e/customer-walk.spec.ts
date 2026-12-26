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

for (const colorScheme of ["light", "dark"] as const) {
  test(`a switch that is off can be seen, ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto("/compare?bike=trek-marlin-6-gen-3&bike=giant-talon-1");
    const track = page.locator("main .astryx-switch").first();
    await expect(track).toBeVisible();
    // Edge of the track against the page, 3:1 as WCAG 1.4.11 asks.
    const contrast = await track.evaluate((element) => {
      const light = (color: string) => {
        const [r, g, b] = color.match(/[\d.]+/g)!.slice(0, 3).map((part) => Number(part) / 255).map((part) => part <= .04045 ? part / 12.92 : ((part + .055) / 1.055) ** 2.4);
        return .2126 * r + .7152 * g + .0722 * b + .05;
      };
      const edge = getComputedStyle(element).boxShadow.match(/rgba?\([^)]*\)/)?.[0];
      if (!edge) return 0;
      const pair = [light(edge), light(getComputedStyle(document.body).backgroundColor)].sort((a, b) => a - b);
      return pair[1] / pair[0];
    });
    expect(contrast).toBeGreaterThanOrEqual(3);
  });
}
