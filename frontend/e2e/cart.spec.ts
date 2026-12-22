import { expect, test } from "@playwright/test";

test("switching accounts refreshes equal-revision carts before adding", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("tori-locale", "en"));
  let identity = "first";
  let quantity = 1;
  const cart = () => ({
    checkout_id: identity, revision: 2, usd_rate: null, services: [],
    lines: identity === "guest" ? [] : [{
      sku: "TORI-FIZIK-KUDO-MIPS-1", product_slug: "fizik-kudo-mips", name_vi: "Fizik Kudo MIPS", name_en: "Fizik Kudo MIPS",
      options: { size: "M", finish: "Bronze" }, quantity: identity === "first" ? 2 : quantity, unit_vnd: 7500000, unit_usd_minor: null,
      includes_bike: false, stock: [{ store_id: 1, available: 10 }],
    }],
  });
  await page.route("**/api/cart", (route) => route.fulfill({ json: cart() }));
  await page.route("**/api/logout", (route) => { identity = "guest"; return route.fulfill({ status: 204 }); });
  await page.route("**/api/auth/login", (route) => { identity = "second"; return route.fulfill({ json: {} }); });
  await page.route("**/api/me", (route) => route.fulfill({ json: { email: "test@example.test", role: "customer" } }));
  await page.route("**/api/me/orders", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/cart/lines/*", async (route) => {
    const body = route.request().postDataJSON();
    expect(body).toMatchObject({ checkout_id: "second", revision: 2, quantity: 2 });
    quantity = body.quantity;
    await route.fulfill({ json: cart() });
  });
  await page.goto("/account");
  await page.getByRole("button", { name: "Cart", exact: true }).click();
  await expect(page.getByRole("link", { name: "Fizik Kudo MIPS" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Cart (2)", exact: true })).toBeVisible();
  await page.evaluate(() => sessionStorage.setItem("tori-checkout", "{}"));
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Cart (0)", exact: true })).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem("tori-checkout"))).toBeNull();
  await page.getByLabel("Email address").fill("test@example.test");
  await page.getByLabel("Password", { exact: true }).fill("password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: "Cart (1)", exact: true }).click();
  await page.getByRole("link", { name: "Fizik Kudo MIPS" }).click();
  await page.getByRole("button", { name: "Add to cart (unfitted)" }).click();
  await expect(page.getByRole("button", { name: "Cart (2)", exact: true })).toBeVisible();
});

for (const colorScheme of ["light", "dark"] as const) {
  test(`edits a persisted gear cart by keyboard in ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.goto("/gear/fizik-kudo-mips");
    const add = page.getByRole("button", { name: "Thêm vào giỏ (không lắp đặt)" });
    await add.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText("Đã thêm vào giỏ hàng.")).toBeVisible();
    const tray = page.getByRole("button", { name: "Giỏ hàng (1)", exact: true });
    await tray.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Giỏ hàng" });
    await expect(dialog.getByRole("link", { name: "Fizik Kudo MIPS" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(tray).toBeFocused();
    await page.keyboard.press("Enter");
    await dialog.getByRole("link", { name: "Xem giỏ hàng" }).click();
    await expect(page).toHaveURL(/\/cart$/);
    await expect(dialog).toBeHidden();

    const increase = page.getByRole("button", { name: "Tăng số lượng: Fizik Kudo MIPS" });
    for (const quantity of [2, 3, 4]) {
      await increase.click();
      await expect(page.getByRole("button", { name: `Giỏ hàng (${quantity})`, exact: true })).toBeVisible();
    }
    await expect(increase).toBeDisabled();
    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(width).toBeLessThanOrEqual(page.viewportSize()!.width);

    await page.getByRole("link", { name: "Fizik Kudo MIPS" }).click();
    await add.click();
    await expect(page.getByRole("alert")).toHaveText("Tồn kho đã thay đổi. Hãy xem lại số lượng.");
    await page.goBack();
    await page.reload();
    await expect(page.getByRole("button", { name: "Giỏ hàng (4)", exact: true })).toBeVisible();
    await expect(increase).toBeDisabled();
    await page.getByRole("button", { name: "Giảm số lượng: Fizik Kudo MIPS" }).click();
    await expect(page.getByRole("button", { name: "Giỏ hàng (3)", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Xóa: Fizik Kudo MIPS" }).click();
    await expect(page.getByText("Giỏ hàng đang trống.")).toBeVisible();
    await page.reload();
    await expect(page.getByText("Giỏ hàng đang trống.")).toBeVisible();
  });
}

test("refuses a stale edit in another tab and refreshes without silently retrying", async ({ page, context }) => {
  await page.goto("/gear/fizik-kudo-mips");
  await page.getByRole("button", { name: "Thêm vào giỏ (không lắp đặt)" }).click();
  await expect(page.getByRole("button", { name: "Giỏ hàng (1)", exact: true })).toBeVisible();
  await page.goto("/cart");
  const increase = page.getByRole("button", { name: "Tăng số lượng: Fizik Kudo MIPS" });
  await expect(increase).toBeEnabled();

  const other = await context.newPage();
  await other.goto("/cart");
  await other.getByRole("button", { name: "Tăng số lượng: Fizik Kudo MIPS" }).click();
  await expect(other.getByRole("button", { name: "Giỏ hàng (2)", exact: true })).toBeVisible();
  await other.close();

  await increase.click();
  await expect(page.getByRole("alert")).toHaveText("Giỏ hàng đã thay đổi. Hãy xem lại rồi thử lại.");
  await expect(page.getByRole("button", { name: "Giỏ hàng (2)", exact: true })).toBeVisible();
  await increase.click();
  await expect(page.getByRole("button", { name: "Giỏ hàng (3)", exact: true })).toBeVisible();
});
