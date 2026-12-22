import { expect, test } from "@playwright/test";

for (const theme of ["light", "dark"] as const) {
  test(`reward rule versions are editable with the keyboard in ${theme}`, async ({ page }, info) => {
    const locale = theme === "light" ? "vi" : "en";
    await page.addInitScript((language) => localStorage.setItem("tori-locale", language), locale);
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await page.route("**/api/me", (route) => route.fulfill({ json: { email: "admin@example.test", role: "admin" } }));
    await page.route("**/api/admin/reward-rules", async (route) => {
      if (route.request().method() === "GET") return route.fulfill({ json: [] });
      const update = route.request().postDataJSON();
      expect(update).toEqual({ revision: 0, earn_vnd: 500000, redeem_vnd: 10000, expires_days: 30 });
      await route.fulfill({ status: 201, json: { ...update, revision: 1 } });
    });
    await page.goto("/admin/rewards");
    const fields = page.getByRole("spinbutton");
    await expect(page.getByText(locale === "vi" ? "Đang tắt" : "Disabled", { exact: true })).toBeVisible();
    await expect(fields.nth(0)).toHaveValue("");
    await fields.nth(0).focus();
    await page.keyboard.type("500000");
    await page.keyboard.press("Tab");
    await page.keyboard.type("10000");
    await page.keyboard.press("Tab");
    await page.keyboard.type("30");
    await page.keyboard.press("Tab");
    const publish = page.getByRole("button", { name: locale === "vi" ? "Lưu phiên bản mới" : "Publish new version" });
    await expect(publish).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByText(locale === "vi" ? "Đã lưu phiên bản mới." : "New version saved.")).toBeVisible();
    await expect(page.getByRole("heading", { name: locale === "vi" ? "Lịch sử phiên bản" : "Version history" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (process.env.TORI_SCREEN_DIR) await page.screenshot({ path: `${process.env.TORI_SCREEN_DIR}/rewards-${info.project.name}-${theme}.png`, fullPage: true });
  });
}
