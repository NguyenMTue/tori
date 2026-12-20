import { expect, test } from "@playwright/test";

for (const colorScheme of ["light", "dark"] as const) {
  test(`filters gear and opens a persisted SKU in ${colorScheme} mode`, async ({ page }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.goto("/riding-gear");
    await expect(page.getByRole("heading", { name: "Đồ đi xe", exact: true })).toBeVisible();
    await page.getByRole("combobox", { name: "Loại sản phẩm" }).selectOption("helmet");
    await page.getByRole("textbox", { name: "Cỡ", exact: true }).fill("L");
    const maximum = page.getByRole("textbox", { name: "Giá tối đa (VND)" });
    await maximum.fill("749999");
    await expect(page.getByRole("status")).toHaveText("Không có sản phẩm phù hợp.");
    await maximum.fill("750000");
    const inStock = page.getByRole("checkbox", { name: "Chỉ hiện hàng có sẵn" });
    await inStock.click();
    await expect(inStock).toBeChecked();
    await expect(page).toHaveURL(/in_stock=true/);

    const helmet = page.getByRole("link", { name: /Test Helmet/ });
    await expect(helmet).toContainText("Còn 4 sản phẩm");
    await helmet.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Test Helmet", level: 1 })).toBeVisible();
    const large = page.getByRole("button", { name: "L", exact: true });
    await large.focus();
    await page.keyboard.press("Space");
    await expect(large).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("status")).toHaveText("Còn 4 sản phẩm");
    await expect(page.getByText(/750\.000\s*₫/)).toBeVisible();
    await expect(page.getByText("Chưa có ảnh sản phẩm")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);

    await page.getByRole("combobox", { name: "Ngôn ngữ" }).selectOption("en");
    await expect(page.getByRole("button", { name: "L", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("status")).toHaveText("4 in stock");
    await expect(page.getByText("USD pricing is unavailable.")).toBeVisible();
  });
}

test("keeps price unknown and excludes bikes from gear detail", async ({ page }) => {
  await page.goto("/parts-tools");
  await page.getByRole("link", { name: /Test Tool/ }).click();
  await expect(page.getByRole("heading", { name: "Test Tool" })).toBeVisible();
  await expect(page.getByText("Giá chưa xác minh")).toBeVisible();
  await page.goto("/gear/demo-city");
  await expect(page.getByRole("heading", { name: "Không tìm thấy sản phẩm." })).toBeVisible();
});
