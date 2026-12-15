import { expect, test } from "@playwright/test";
test.use({ launchOptions: { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] } });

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
      await expect(bell).toBeVisible();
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

    test("keeps the phone locale and menu inside the viewport", async ({ page, isMobile }) => {
      await page.goto("/");
      if (!isMobile) await expect(page.locator(".bird-toggle")).toBeVisible();
      await page.setViewportSize({ width: 360, height: 844 });
      await page.evaluate(() => document.fonts.ready);
      const locale = page.locator(".site-header select");
      for (const language of ["vi", "en"]) {
        await locale.selectOption(language);
        const menu = page.getByRole("button", { name: language === "vi" ? "Mở menu" : "Open menu" });
        const localeSpace = await locale.evaluate((select: HTMLSelectElement) => {
          const context = document.createElement("canvas").getContext("2d")!;
          const style = getComputedStyle(select);
          context.font = style.font;
          const textWidth = context.measureText(select.selectedOptions[0].text).width;
          return select.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - textWidth;
        });
        expect(localeSpace).toBeGreaterThanOrEqual(16);
        for (let width = 360; width <= 430; width++) {
          await page.setViewportSize({ width, height: 844 });
          const box = await menu.boundingBox();
          expect(box, `menu at ${width}px`).not.toBeNull();
          expect(box!.x).toBeGreaterThanOrEqual(0);
          expect(box!.y).toBeGreaterThanOrEqual(0);
          expect(box!.x + box!.width).toBeLessThanOrEqual(width);
          expect(box!.y + box!.height).toBeLessThanOrEqual(60);
        }
        await expect(page.locator(".site-header .bird-toggle")).toBeHidden();
        await page.setViewportSize({ width: 360, height: 844 });
        await menu.click();
        await expect(page.getByRole("menuitem")).toHaveCount(5);
        const popup = await page.getByRole("menu").boundingBox();
        expect(popup!.x).toBeGreaterThanOrEqual(0);
        expect(popup!.x + popup!.width).toBeLessThanOrEqual(360);
        await page.keyboard.press("Escape");
      }
    });

    test("keeps the headline clear during live accessory reveals", async ({ page }) => {
      let releaseFonts: () => void = () => {};
      const fontsReady = new Promise<void>((resolve) => { releaseFonts = resolve; });
      await page.route("**/manrope-*.woff2", async (route) => {
        await fontsReady;
        await route.continue();
      });
      try {
        await page.goto("/", { waitUntil: "domcontentloaded" });
        await expect(page.getByRole("heading", { name: "Lắp theo ý bạn." })).toHaveCSS("opacity", "0");
      } finally {
        releaseFonts();
      }
      await expect(page.getByRole("heading", { name: "Lắp theo ý bạn." })).toHaveCSS("opacity", "1");
      // Software rendering may exceed the automatic startup budget.
      const open = page.getByRole("button", { name: "Mở 3D" });
      const rotate = page.getByRole("button", { name: "Xoay xe 30°" });
      await expect(open.or(rotate)).toBeVisible();
      if (await open.isVisible()) await open.click();
      await expect(rotate).toBeVisible({ timeout: 12_000 });
      await expect(page.locator('.bench-stage[data-mode="live"] .bench-canvas')).toHaveAttribute("data-opening", "false");
      for (const language of ["vi", "en"]) {
        await page.locator(".site-header select").selectOption(language);
        await expect(page.locator("#bench-heading")).toHaveCSS("opacity", "1");
        const clearance = await page.evaluate(async () => {
          const heading = document.querySelector("#bench-heading")!;
          const points = Array.from(document.querySelectorAll<HTMLButtonElement>(".bench-point button"));
          const items = Array.from(document.querySelectorAll<HTMLButtonElement>(".bench-items button[aria-pressed]"));
          const minGap = () => {
            const bottom = heading.getBoundingClientRect().bottom;
            return Math.min(...points.map((point) => point.getBoundingClientRect().top - bottom));
          };
          let gap = minGap();
          for (const item of items) {
            item.click();
            await new Promise<void>((resolve) => {
              const start = performance.now();
              const frame = () => {
                gap = Math.min(gap, minGap());
                if (performance.now() - start < 1300) requestAnimationFrame(frame);
                else resolve();
              };
              requestAnimationFrame(frame);
            });
            item.click();
          }
          return gap;
        });
        expect(clearance, language).toBeGreaterThanOrEqual(8);
      }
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
      for (const language of ["vi", "en"]) {
        await page.locator(".site-header select").selectOption(language);
        await expect(page.locator("#bench-heading")).toHaveCSS("opacity", "1");
        const gap = await page.evaluate(() => {
          const bottom = document.querySelector("#bench-heading")!.getBoundingClientRect().bottom;
          return Math.min(...Array.from(document.querySelectorAll(".bench-point button"),
            (point) => point.getBoundingClientRect().top - bottom));
        });
        expect(gap, language).toBeGreaterThanOrEqual(8);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(await page.evaluate(() => innerWidth));
    });
  });
}
