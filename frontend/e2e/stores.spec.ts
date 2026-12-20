import { expect, test } from "@playwright/test";

for (const colorScheme of ["light", "dark"] as const) {
  test.describe(colorScheme, () => {
    test.use({ colorScheme, reducedMotion: "reduce" });

    test("reads scoped stock by keyboard and polls until the stream reconnects", async ({ page }) => {
      const stream = "**/api/stock/events?*";
      const snapshot = "**/api/stock?*";
      const item = page.getByRole("listitem").filter({ hasText: "DEMO-CITY-M" });
      await page.route(stream, (route) => route.abort());
      await page.goto("/stores?sku=DEMO-CITY-M");
      await expect(item).toBeVisible();
      const hanoi = page.getByRole("button", { name: "Hà Nội", exact: true });
      await hanoi.focus();
      await page.keyboard.press("Enter");
      await expect(hanoi).toHaveAttribute("aria-pressed", "true");
      await expect(item).toBeVisible();
      await expect(page.getByRole("link", { name: "Đặt lịch xưởng" })).toHaveAttribute("href", "/workshop");
      await expect(page.getByRole("link", { name: "Chọn lịch nhận khi thanh toán" })).toHaveAttribute("href", "/checkout");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);

      await page.route(snapshot, (route) => route.abort());
      await expect(page.getByRole("status")).toContainText("Tồn kho chưa xác nhận", { timeout: 10000 });
      await expect(item).toHaveCount(0);

      await page.unroute(stream);
      await expect(page.getByRole("status")).toContainText("Tồn kho đã xác nhận", { timeout: 10000 });
      await expect(item).toBeVisible();
    });
  });
}
