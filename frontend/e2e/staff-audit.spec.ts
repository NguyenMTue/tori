import { expect, test } from "@playwright/test";
import { join } from "node:path";

for (const [locale, known] of [["vi", "Sửa sản phẩm"], ["en", "Edit product"]] as const) test(`change log shows the raw name of an unknown action (${locale})`, async ({ page }) => {
  await page.addInitScript((value) => { localStorage.setItem("tori-locale", value); }, locale);
  await page.route("**/api/me", (route) => route.fulfill({ json: { email: "admin@example.test", role: "admin" } }));
  const entry = { actor_id: "fc9aa5b0-6da9-4daf-8a83-56dace17bf45", actor_email: "staff@example.test", occurred_at: "2026-12-22T06:00:00Z", subject_id: null, store_id: null };
  await page.route((url) => url.pathname === "/api/admin/audit", (route) => route.fulfill({ json: { next_before: null, entries: [
    { ...entry, id: 2, action: "future.action" },
    { ...entry, id: 1, action: "product.edit" },
  ] } }));
  await page.goto("/admin/audit");
  const rows = page.getByRole("listitem").filter({ hasText: "staff@example.test" });
  await expect(rows.nth(0).getByText("future.action", { exact: true })).toBeVisible();
  await expect(rows.nth(1).getByText(known, { exact: true })).toBeVisible();
});

test("change log filters and pages with the keyboard", async ({ page }, info) => {
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  const actor = "fc9aa5b0-6da9-4daf-8a83-56dace17bf45";
  await page.route("**/api/me", (route) => route.fulfill({ json: { email: "admin@example.test", role: "admin" } }));
  await page.route((url) => url.pathname === "/api/admin/audit", (route) => {
    const params = new URL(route.request().url()).searchParams;
    if (!params.has("action")) return route.fulfill({ json: { entries: [], next_before: null } });
    expect(params.get("actor_id")).toBe(actor);
    expect(params.get("action")).toBe("product.edit");
    expect(params.get("since")).toBe("2026-12-21T17:00:00.000Z");
    const older = params.has("before");
    return route.fulfill({ json: {
      entries: [{ id: older ? 1 : 2, actor_id: actor, actor_email: "admin@example.test", action: "product.edit", occurred_at: "2026-12-22T06:00:00Z", subject_id: older ? "10" : "20", store_id: null }],
      next_before: older ? null : 2,
    } });
  });
  await page.goto("/admin/audit");
  await page.getByLabel("Mã người thực hiện").fill(actor);
  await page.getByLabel("Hành động").selectOption("product.edit");
  await page.getByLabel("Từ ngày (giờ Việt Nam)").fill("2026-12-22");
  await page.getByRole("button", { name: "Lọc" }).press("Enter");
  await expect(page.getByText("Mã đối tượng: 20")).toBeVisible();
  await page.getByRole("button", { name: "Trang sau" }).press("Enter");
  await expect(page.getByText("Mã đối tượng: 10")).toBeVisible();
  await page.getByRole("button", { name: "Trang trước" }).press("Enter");
  await expect(page.getByText("Mã đối tượng: 20")).toBeVisible();
  const directory = process.env.TORI_ADMIN_SCREENSHOTS;
  for (const theme of ["light", "dark"]) {
    if (theme === "dark") await page.getByRole("button", { name: /Giao diện tối|Dark theme/ }).click();
    await expect(page.locator(".admin-shell")).toHaveAttribute("data-admin-theme", theme);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => innerWidth));
    const file = `audit-${info.project.name}-${theme}.png`;
    await page.screenshot({ path: directory ? join(directory, file) : info.outputPath(file), fullPage: true });
  }
});
