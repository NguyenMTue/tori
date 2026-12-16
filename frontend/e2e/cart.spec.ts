import { expect, test } from "@playwright/test";

for (const colorScheme of ["light", "dark"] as const) {
  test(`edits a persisted gear cart by keyboard in ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.goto("/gear/e2e-helmet");
    const add = page.getByRole("button", { name: "Thêm vào giỏ (không lắp đặt)" });
    await add.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText("Đã thêm vào giỏ hàng.")).toBeVisible();
    const tray = page.getByRole("button", { name: "Giỏ hàng (1)", exact: true });
    await tray.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Giỏ hàng" });
    await expect(dialog.getByRole("link", { name: "Test Helmet" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(tray).toBeFocused();
    await page.keyboard.press("Enter");
    await dialog.getByRole("link", { name: "Xem giỏ hàng" }).click();
    await expect(page).toHaveURL(/\/cart$/);
    await expect(dialog).toBeHidden();

    const increase = page.getByRole("button", { name: "Tăng số lượng: Test Helmet" });
    for (const quantity of [2, 3, 4]) {
      await increase.click();
      await expect(page.getByRole("button", { name: `Giỏ hàng (${quantity})`, exact: true })).toBeVisible();
    }
    await expect(increase).toBeDisabled();
    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(width).toBeLessThanOrEqual(page.viewportSize()!.width);

    await page.getByRole("link", { name: "Test Helmet" }).click();
    await add.click();
    await expect(page.getByRole("alert")).toHaveText("Tồn kho đã thay đổi. Hãy xem lại số lượng.");
    await page.goBack();
    await page.reload();
    await expect(page.getByRole("button", { name: "Giỏ hàng (4)", exact: true })).toBeVisible();
    await expect(increase).toBeDisabled();
    await page.getByRole("button", { name: "Giảm số lượng: Test Helmet" }).click();
    await expect(page.getByRole("button", { name: "Giỏ hàng (3)", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Xóa: Test Helmet" }).click();
    await expect(page.getByText("Giỏ hàng đang trống.")).toBeVisible();
    await page.reload();
    await expect(page.getByText("Giỏ hàng đang trống.")).toBeVisible();
  });
}

test("refuses a stale edit in another tab and refreshes without silently retrying", async ({ page, context }) => {
  await page.goto("/gear/e2e-helmet");
  await page.getByRole("button", { name: "Thêm vào giỏ (không lắp đặt)" }).click();
  await expect(page.getByRole("button", { name: "Giỏ hàng (1)", exact: true })).toBeVisible();
  await page.goto("/cart");
  const increase = page.getByRole("button", { name: "Tăng số lượng: Test Helmet" });
  await expect(increase).toBeEnabled();

  const other = await context.newPage();
  await other.goto("/cart");
  await other.getByRole("button", { name: "Tăng số lượng: Test Helmet" }).click();
  await expect(other.getByRole("button", { name: "Giỏ hàng (2)", exact: true })).toBeVisible();
  await other.close();

  await increase.click();
  await expect(page.getByRole("alert")).toHaveText("Giỏ hàng đã thay đổi. Hãy xem lại rồi thử lại.");
  await expect(page.getByRole("button", { name: "Giỏ hàng (2)", exact: true })).toBeVisible();
  await increase.click();
  await expect(page.getByRole("button", { name: "Giỏ hàng (3)", exact: true })).toBeVisible();
});
