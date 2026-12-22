import { expect, test } from "@playwright/test";

const kudoPoster = "https://cdn.hstatic.net/products/1000092436/fhe000001003d_1_fizik-kudo-bronze-helmet_bf4f6a9458b44490be35ff97d022953c_master.jpeg";

for (const colorScheme of ["light", "dark"] as const) {
  test(`filters gear and opens a persisted SKU in ${colorScheme} mode`, async ({ page }) => {
    await page.route(kudoPoster, (route) => route.fulfill({
      contentType: "image/svg+xml",
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>',
    }));
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.goto("/riding-gear");
    await expect(page.getByRole("heading", { name: "Đồ đi xe", exact: true })).toBeVisible();
    await page.getByRole("combobox", { name: "Loại sản phẩm" }).selectOption("helmet");
    await page.getByRole("textbox", { name: "Cỡ", exact: true }).fill("L");
    const maximum = page.getByRole("textbox", { name: "Giá tối đa (VND)" });
    await maximum.fill("7499999");
    await expect(page.getByRole("status")).toHaveText("Không có sản phẩm phù hợp.");
    await maximum.fill("7500000");
    const inStock = page.getByRole("checkbox", { name: "Chỉ hiện hàng có sẵn" });
    await inStock.click();
    await expect(inStock).toBeChecked();
    await expect(page).toHaveURL(/in_stock=true/);

    const helmet = page.getByRole("link", { name: /Fizik Kudo MIPS/ });
    await expect(helmet).toContainText("Còn 12 sản phẩm");
    await helmet.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Fizik Kudo MIPS", level: 1 })).toBeVisible();
    const large = page.getByRole("button", { name: "L · Bronze", exact: true });
    await large.focus();
    await page.keyboard.press("Space");
    await expect(large).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("status")).toHaveText("Còn 4 sản phẩm");
    await expect(page.getByText(/7\.500\.000\s*₫/)).toBeVisible();
    const poster = page.getByRole("img", { name: "Fizik Kudo MIPS" });
    await expect(poster).toBeVisible();
    await expect(poster).toHaveAttribute("src", kudoPoster);
    await expect.poll(() => poster.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);

    await page.getByRole("combobox", { name: "Ngôn ngữ" }).selectOption("en");
    await expect(page.getByRole("button", { name: "L · Bronze", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("status")).toHaveText("4 in stock");
    await expect(page.getByText("USD pricing is unavailable.")).toBeVisible();
  });
}

test("keeps price unknown and excludes bikes from gear detail", async ({ page }) => {
  await page.goto("/parts-tools");
  await page.getByRole("link", { name: /Shimano PD-R550/ }).click();
  await expect(page.getByRole("heading", { name: "Shimano PD-R550" })).toBeVisible();
  await expect(page.getByText("Giá chưa xác minh")).toBeVisible();
  await page.goto("/gear/giant-escape-disc-2");
  await expect(page.getByRole("heading", { name: "Không tìm thấy sản phẩm." })).toBeVisible();
});

test("shows the missing photo message for gear without verified photos", async ({ page }) => {
  await page.goto("/gear/giant-race-day-short-sleeve-jersey");
  await expect(page.getByRole("heading", { name: "Giant Race Day Short Sleeve Jersey" })).toBeVisible();
  await expect(page.getByText("Chưa có ảnh sản phẩm")).toBeVisible();
});
