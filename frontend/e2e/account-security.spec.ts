import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";

async function open(page: Page, locale: "vi" | "en", hasPassword = true) {
  await page.addInitScript((value) => localStorage.setItem("tori-locale", value), locale);
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await page.route("**/api/me", (route) => route.fulfill({ json: { email: "test@example.test", role: "customer" } }));
  await page.route("**/api/me/orders", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/me/password", (route) => route.request().method() === "GET" ? route.fulfill({ json: { set: hasPassword } }) : route.fallback());
}

test("the current password is asked before a new one is saved", async ({ page }) => {
  await open(page, "en");
  const sent: unknown[] = [];
  await page.route("**/api/me/password", (route) => {
    if (route.request().method() === "GET") return route.fallback();
    sent.push(route.request().postDataJSON());
    return route.fulfill(sent.length === 1 ? { status: 400, json: { detail: { code: "wrong_password" } } } : { status: 204 });
  });
  await page.goto("/account");
  await page.getByRole("link", { name: "Security" }).click();
  await page.getByLabel("Current password").fill("not this one");
  await page.getByLabel(/^New password/).fill("a brand new password");
  await page.getByLabel(/^New password/).press("Enter");
  await expect(page.getByRole("alert")).toHaveText("The current password is not right.");
  await page.getByLabel("Current password").fill("the old password");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByRole("status")).toContainText("Password changed.");
  await expect(page.getByLabel("Current password")).toHaveValue("");
  expect(sent).toEqual(["not this one", "the old password"].map((current_password) => ({ current_password, password: "a brand new password" })));
});

test("an account without a password only gets a mailed link", async ({ page }) => {
  await open(page, "vi", false);
  await page.route("**/api/me/password/link", (route) => route.fulfill({ status: 204 }));
  await page.goto("/account/security");
  await page.getByRole("button", { name: "Gửi liên kết đặt mật khẩu" }).click();
  await expect(page.getByRole("status")).toContainText("Đã gửi liên kết.");
  await expect(page.locator("input[type=password]")).toHaveCount(0);
});

test("the security page fits in both languages and themes", async ({ page }, info) => {
  const directory = process.env.TORI_ACCOUNT_SCREENSHOTS;
  for (const locale of ["vi", "en"] as const) {
    await open(page, locale);
    await page.goto("/account/security");
    for (const theme of ["light", "dark"]) {
      const dark = page.getByRole("switch", { name: locale === "vi" ? "Giao diện tối" : "Dark theme" });
      if (await dark.isChecked() !== (theme === "dark")) await dark.click();
      await expect(page.getByLabel(locale === "vi" ? "Mật khẩu hiện tại" : "Current password")).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const file = `security-${info.project.name}-${locale}-${theme}.png`;
      await page.screenshot({ path: directory ? join(directory, file) : info.outputPath(file), fullPage: true });
    }
  }
});
