import { expect, test } from "@playwright/test";

for (const locale of ["vi", "en"] as const) {
  for (const theme of ["light", "dark"] as const) {
    test(`shopping assistant ${locale} ${theme}`, async ({ page }, info) => {
      const vi = locale === "vi";
      await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
      await page.addInitScript((lang) => localStorage.setItem("tori-locale", lang), locale);
      await page.goto("/bikes");
      await page.getByRole("button", { name: vi ? "Trò chuyện với Tori" : "Chat with Tori" }).press("Enter");
      await page.getByLabel(vi ? /Ngân sách/ : /Maximum budget/).fill("14790000");
      await page.getByRole("button", { name: vi ? "Tìm xe" : "Find a bike" }).press("Enter");
      await page.locator("article").filter({ hasText: "TORI-GIANT-ESCAPE-DISC-2-3" }).getByRole("button", { name: vi ? "Xem lại trước khi thêm" : "Review before adding" }).press("Enter");
      const confirm = page.getByRole("button", { name: vi ? "Xác nhận thêm vào giỏ" : "Confirm add to cart" });
      await expect(confirm).toBeVisible();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const cart = async () => page.evaluate(async () => (await (await fetch("/api/cart")).json()).lines);
      expect(await cart()).toEqual([]);
      await page.locator(".cart-trigger").press("Enter");
      await expect(page.getByText(vi ? "Giỏ hàng đang trống." : "Your cart is empty.")).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(page.locator(".cart-trigger")).toHaveAccessibleName(vi ? "Giỏ hàng (0)" : "Cart (0)");
      await page.screenshot({ path: info.outputPath("review.png"), fullPage: true });
      await confirm.press("Enter");
      await expect(page.getByRole("status")).toHaveText(vi ? "Đã thêm vào giỏ" : "Added to cart");
      expect(await cart()).toMatchObject([{ sku: "TORI-GIANT-ESCAPE-DISC-2-3", quantity: 1 }]);
      await expect(page.locator(".cart-trigger")).toHaveAccessibleName(vi ? "Giỏ hàng (1)" : "Cart (1)");
      const order = "9b046c47-d238-456c-b8bc-bb92fbadd425";
      await page.route("**/api/chat", (route) => route.fulfill({ json: { status: "kept", eta: "2027-01-11" } }));
      await page.locator(".assistant summary").press("Enter");
      await page.locator('[name="order"]').fill(order);
      await page.locator('[name="order"]').press("Enter");
      await expect(page.locator("details [role=status]")).toContainText("2027");
      const consent = page.getByRole("checkbox");
      await expect(consent).not.toBeChecked();
      await consent.press("Space");
      await page.route("**/api/support/threads", (route) => route.fulfill({ json: { role: "customer", order_id: null, threads: [], open: true, next_open: null } }));
      await page.locator('a[href="/support"]').click();
      await expect(page).toHaveURL(/\/support$/);
      const handoff = await page.evaluate(() => history.state.usr);
      expect(handoff.shoppingChat).toHaveLength(3);
      expect(JSON.stringify(handoff)).toContain("TORI-GIANT-ESCAPE-DISC-2-3");
      expect(JSON.stringify(handoff)).toContain("TORI-GIANT-ESCAPE-DISC-2-4");
      expect(JSON.stringify(handoff)).not.toMatch(/9b046c47|2027|kept/);
      await expect(page.getByRole("textbox", { name: vi ? "Tin nhắn" : "Message" })).toHaveValue(handoff.shoppingChat.join("\n"));
    });
  }
}
