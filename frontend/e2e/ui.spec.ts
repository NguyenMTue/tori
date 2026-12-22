import { expect, test as base } from "@playwright/test";
import { createServer } from "vite";

/** Opens the shop's own components on a page of their own, with the real theme. */
const test = base.extend({
  baseURL: async ({}, use) => {
    const server = await createServer({
      plugins: [{ name: "ui-fixture", transformIndexHtml: { order: "pre", handler: (html) => html.replace("/src/main.tsx", "/e2e/ui.fixture.tsx") } }],
      server: { host: "127.0.0.1", port: 0 },
    });
    try {
      await server.listen();
      await use(server.resolvedUrls!.local[0]);
    } finally {
      await server.close();
    }
  },
});

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  // The first visit compiles the page.
  await page.getByRole("button", { name: "Lưu" }).waitFor({ timeout: 25_000 });
});

test("a disabled or loading button sends nothing and says why", async ({ page }) => {
  const blocked = page.getByRole("button", { name: "Đặt lịch" });
  await expect(blocked).toBeDisabled();
  await page.getByRole("textbox", { name: "Tên" }).press("Tab");
  await expect(blocked).toBeFocused();
  await expect(page.getByRole("tooltip")).toHaveText("Chưa chọn cửa hàng");

  await page.getByRole("textbox", { name: "Tên" }).press("Enter");
  await blocked.click({ force: true });
  await page.getByRole("button", { name: "Đang gửi" }).click({ force: true });
  await expect(page.locator("output")).toBeEmpty();

  const loading = page.getByRole("button", { name: "Đang gửi" });
  await expect(loading).toHaveAttribute("aria-busy", "true");
  // Only a busy button announces itself; an idle one adds no empty status message.
  await expect(page.getByRole("form", { name: "blocked" }).getByRole("status")).toHaveCount(1);
  await expect(page.getByRole("form", { name: "open" }).getByRole("status")).toHaveCount(0);
});

test("a field shows and announces its error, and a group sends each box", async ({ page }) => {
  const form = page.getByRole("form", { name: "open" });
  for (const [field, error] of [
    [form.getByRole("textbox", { name: "Email" }), "Email chưa đúng"],
    [form.getByRole("textbox", { name: "Ghi chú" }), "Quá dài"],
    [form.getByRole("combobox", { name: "Cỡ" }), "Hãy chọn cỡ"],
  ] as const) {
    await expect(field).toHaveAttribute("aria-invalid", "true");
    await expect(field).toHaveAccessibleDescription(error);
    await expect(form.getByText(error)).toBeVisible();
  }
  await form.getByRole("checkbox", { name: "Thứ 3" }).check();
  await form.getByRole("checkbox", { name: "Thứ 2" }).uncheck();
  await form.getByRole("textbox", { name: "Email" }).fill("a@b.vn");
  await form.getByRole("button", { name: "Gửi" }).click();
  await expect(page.locator("output")).toHaveText("email=a%40b.vn&note=&size=M&day=3&day=4");
});

test("dialog, tabs and toast work by keyboard and have names", async ({ page }) => {
  const trigger = page.getByRole("button", { name: "Xóa ảnh" });
  await trigger.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Xóa ảnh này?" });
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
  await trigger.press("Enter");
  await dialog.getByRole("button", { name: "Giữ lại" }).press("Enter");
  await expect(dialog).toHaveCount(0);

  await expect(page.getByRole("tabpanel")).toHaveText("Hai đơn mới");
  await page.getByRole("tab", { name: "Mới" }).press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("tab", { name: "Xong" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tabpanel")).toHaveText("Chưa có đơn xong");

  await page.getByRole("button", { name: "Lưu" }).click();
  await expect(page.getByText("Đã lưu").first()).toBeVisible();
});
