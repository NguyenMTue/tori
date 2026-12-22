import { expect, test } from "@playwright/test";

for (const theme of ["light", "dark"] as const) {
  test(`CSV preview, row errors and atomic apply in ${theme}`, async ({ page }, info) => {
    const vi = theme === "light";
    await page.addInitScript((locale) => localStorage.setItem("tori-locale", locale), vi ? "vi" : "en");
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await page.route("**/api/me", (route) => route.fulfill({ json: { email: "admin@example.test", role: "admin" } }));
    await page.route("**/api/admin/desk-stores", (route) => route.fulfill({ json: [{ id: 1, name_vi: "Hà Nội", name_en: "Hanoi" }] }));
    await page.route((url) => url.pathname === "/api/admin/csv/export/stock", (route) => route.fulfill({
      contentType: "text/csv; charset=utf-8", headers: { "Content-Disposition": "attachment; filename=tori-stock.csv" },
      body: "\ufeffstore,sku,lot,on_hand,revision\r\nhanoi,sku-test,unverified,1,1\r\n",
    }));
    const fingerprint = "e".repeat(64);
    const changes = [{ row: 2, sku: "sku-test", store: "hanoi", lot: "unverified", before: "1", after: "5" }];
    await page.route("**/api/admin/csv/import/stock/preview", async (route) => {
      const content = route.request().postData();
      if (content?.includes("bad")) await route.fulfill({ json: { rows: 1, changes: [], errors: [{ row: 2, code: "invalid_number" }], fingerprint: null } });
      else await route.fulfill({ json: { rows: 1, changes, errors: [], fingerprint } });
    });
    await page.route("**/api/admin/csv/import/stock/apply", async (route) => {
      expect(route.request().headers()["x-tori-preview"]).toBe(fingerprint);
      expect(route.request().postData()).toContain("unverified,5,1");
      await route.fulfill({ json: { rows: 1, changes, errors: [], fingerprint } });
    });
    await page.goto("/admin/csv");
    await expect(page.getByRole("heading", { name: vi ? "Dữ liệu CSV" : "CSV data" })).toBeVisible();
    const download = page.waitForEvent("download");
    await page.getByRole("link", { name: vi ? "Tải CSV: Tồn kho" : "Download CSV: Stock" }).press("Enter");
    expect((await download).suggestedFilename()).toBe("tori-stock.csv");
    const upload = page.getByLabel(vi ? "Tệp CSV" : "CSV file");
    const preview = page.getByRole("button", { name: vi ? "Xem trước" : "Preview" });
    const apply = page.getByRole("button", { name: vi ? "Lưu toàn bộ thay đổi" : "Apply all changes" });
    const uploadStock = (count: string) => upload.setInputFiles({ name: "stock.csv", mimeType: "text/csv", buffer: Buffer.from(`store,sku,lot,on_hand,revision\nhanoi,sku-test,unverified,${count},1\n`) });
    await uploadStock("bad");
    await preview.press("Enter");
    await expect(page.getByText(vi ? /Dòng 2: Số lượng/ : /Row 2: Invalid count/)).toBeVisible();
    await expect(apply).toHaveCount(0);
    await uploadStock("5");
    await preview.press("Enter");
    await expect(apply).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (process.env.TORI_SCREEN_DIR) await page.screenshot({ path: `${process.env.TORI_SCREEN_DIR}/csv-${info.project.name}-${vi ? "vi" : "en"}.png`, fullPage: true });
    await apply.press("Enter");
    await expect(page.getByText(vi ? "Đã lưu 1 thay đổi." : "Saved 1 changes.")).toBeVisible();
  });
}
