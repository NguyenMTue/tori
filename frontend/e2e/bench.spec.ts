import { expect, test } from "@playwright/test";

for (const colorScheme of ["light", "dark"] as const) {
  test.describe(colorScheme, () => {
    test.use({ colorScheme });

    test("mounts from a point and the item bar with immediate fit and totals", async ({ page, isMobile }) => {
      await page.goto("/");
      await expect(page.getByRole("heading", { name: "Lắp theo ý bạn." })).toBeVisible();
      if (isMobile) {
        expect((await page.locator(".site-header").boundingBox())?.height).toBeLessThanOrEqual(60);
        await expect(page.locator(".bench-canvas canvas")).toHaveCount(0);
      }
      const bell = page.getByRole("button", { name: "Ghi đông", exact: true });
      await bell.focus();
      await page.keyboard.press("Enter");
      await expect(bell).toHaveAttribute("aria-pressed", "true");
      await expect(page.getByTestId("bench-verdict")).toContainText("Vừa");
      const total = await page.getByTestId("bench-total").innerText();
      await page.getByRole("button", { name: "Bình và gọng", exact: true }).click();
      await expect(page.getByTestId("bench-total")).not.toHaveText(total);
      await page.getByRole("button", { name: "Chuông kẹp 31,8 mm", exact: true }).click();
      await expect(page.getByTestId("bench-verdict")).toContainText("Không vừa");
      await expect(page.getByTestId("bench-verdict")).toContainText("22,2 mm");
      await page.getByRole("button", { name: "Đèn ngàm nhanh", exact: true }).click();
      await expect(page.getByTestId("bench-verdict")).toContainText("Chưa rõ");
      await page.getByRole("button", { name: "Vào giỏ" }).click();
      await expect(page.getByRole("dialog")).toContainText("Bình và gọng");
      await expect(page.getByRole("dialog")).toContainText("Chuông đồng");
    });

    test("preserves the bench with reduced motion and unavailable WebGL", async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.addInitScript(() => {
        const getContext = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function (type: string, ...args: unknown[]) {
          return type.startsWith("webgl") ? null : Reflect.apply(getContext, this, [type, ...args]);
        } as typeof getContext;
      });
      await page.goto("/");
      await expect(page.getByRole("img", { name: "Xe Tori City" })).toBeVisible();
      await expect(page.locator(".bench-canvas canvas")).toHaveCount(0);
      await page.getByRole("button", { name: "Mở 3D" }).click();
      await expect(page.getByText("3D không khả dụng.")).toBeVisible();
      await page.getByRole("button", { name: "Đầu xe", exact: true }).click();
      await expect(page.getByTestId("bench-verdict")).toContainText("Vừa");
      await expect(page.getByRole("img", { name: "Xe Tori City" })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(await page.evaluate(() => innerWidth));
    });
  });
}
