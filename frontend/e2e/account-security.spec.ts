import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

const devices = [
  { id: "7c4f3f0e-0d43-4f0c-9d0c-0e9f7a3c1111", browser: "Edge", system: "Windows", created_at: "2026-12-22T02:00:00Z", last_used_at: "2026-12-23T03:10:00Z", current: true },
  { id: "7c4f3f0e-0d43-4f0c-9d0c-0e9f7a3c2222", browser: "Safari", system: "iPhone", created_at: "2026-12-20T02:00:00Z", last_used_at: "2026-12-21T13:30:00Z", current: false },
  { id: "7c4f3f0e-0d43-4f0c-9d0c-0e9f7a3c3333", browser: null, system: null, created_at: "2026-12-19T02:00:00Z", last_used_at: "2026-12-19T02:00:00Z", current: false },
];

async function open(page: Page, locale: "vi" | "en", hasPassword = true, role = "customer") {
  await page.addInitScript((value) => localStorage.setItem("tori-locale", value), locale);
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await page.route("**/api/me", (route) => route.fulfill({ json: { email: "test@example.test", role } }));
  await page.route("**/api/me/orders", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/me/password", (route) => route.request().method() === "GET" ? route.fulfill({ json: { set: hasPassword } }) : route.fallback());
  await page.route("**/api/me/sessions", (route) => route.request().method() === "GET" ? route.fulfill({ json: devices }) : route.fallback());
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
  await page.getByRole("link", { name: "Security and data" }).click();
  await page.getByLabel("Current password").fill("not this one");
  await page.getByLabel(/^New password/).fill("a brand new password");
  await page.getByLabel(/^New password/).press("Enter");
  await expect(page.getByRole("alert")).toHaveText("The current password is not right.");
  await page.getByLabel("Current password").fill("the old password");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByRole("region", { name: "Password" }).getByRole("status")).toContainText("Password changed.");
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

test("one device or all others are signed out, never this one", async ({ page }) => {
  await open(page, "en");
  const ended: string[] = [];
  await page.route(/\/api\/me\/sessions/, (route) => {
    if (route.request().method() !== "DELETE") return route.fallback();
    ended.push(new URL(route.request().url()).pathname);
    return route.fulfill({ status: 204 });
  });
  await page.goto("/account/security");
  const rows = page.getByRole("region", { name: "Signed-in devices" }).getByRole("listitem");
  await expect(rows).toHaveCount(3);
  await expect(rows.first()).toContainText("Edge on WindowsThis device");
  await expect(rows.first().getByRole("button")).toHaveCount(0);
  await rows.filter({ hasText: "Safari on iPhone" }).getByRole("button", { name: /^Sign out/ }).press("Enter");
  await expect(page.getByRole("status")).toHaveText("That device was signed out.");
  await expect(rows).toHaveCount(2);
  await page.getByRole("button", { name: "Sign out all other devices" }).click();
  await expect(rows).toHaveCount(1);
  expect(ended).toEqual([`/api/me/sessions/${devices[1].id}`, "/api/me/sessions"]);
});

test("data is downloaded as a file and the limit is explained", async ({ page }) => {
  await open(page, "en");
  let asked = 0;
  await page.route("**/api/me/export", (route) => {
    expect(route.request().method()).toBe("POST");
    asked += 1;
    return route.fulfill(asked === 1 ? { json: { profile: { email: "test@example.test" } } } : { status: 429 });
  });
  await page.goto("/account/security");
  const file = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download data" }).click();
  expect((await file).suggestedFilename()).toBe("tori-data.json");
  expect(JSON.parse(await readFile(await (await file).path(), "utf8"))).toEqual({ profile: { email: "test@example.test" } });
  await expect(page.getByRole("status")).toContainText("File downloaded.");
  await page.getByRole("button", { name: "Download data" }).click();
  await expect(page.getByRole("alert")).toContainText("Try again in 30 minutes.");
});

test("staff manage their password and devices but have no customer data here", async ({ page }) => {
  await open(page, "en", true, "staff");
  await page.goto("/account/security");
  await expect(page.getByLabel("Current password")).toBeVisible();
  await expect(page.getByText("This device")).toBeVisible();
  await expect(page.getByRole("button", { name: "Download data" })).toHaveCount(0);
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
      await expect(page.getByText(/^Edge (trên|on) Windows$/)).toBeVisible();
      await expect(page.getByRole("button", { name: /^(Tải dữ liệu|Download data)$/ })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const file = `security-${info.project.name}-${locale}-${theme}.png`;
      await page.screenshot({ path: directory ? join(directory, file) : info.outputPath(file), fullPage: true });
    }
  }
});
