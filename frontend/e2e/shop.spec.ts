import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page, baseURL }) => {
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    return url.origin === baseURL ? route.fallback() : route.abort();
  });
});

test("finds a bike from home, filters the catalogue and compares two bikes", async ({ page, isMobile }) => {
  await page.goto("/");
  if (isMobile) {
    await page.getByRole("button", { name: "Mở menu" }).click();
    await page.getByRole("menuitem", { name: "Xe đạp", exact: true }).click();
  } else {
    await page.getByRole("link", { name: "Xe đạp", exact: true }).click();
  }
  await expect(page.getByRole("heading", { name: "Khám phá xe đạp." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Phố Mây" })).toBeVisible();
  await page.getByRole("button", { name: "Đường trường", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Gió Sớm" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Phố Mây" })).toHaveCount(0);
  await page.getByRole("link", { name: /Gió Sớm/ }).click();
  await expect(page.getByRole("heading", { name: "Gió Sớm", level: 1 })).toBeVisible();
  await page.goBack();
  await page.getByRole("link", { name: "So sánh", exact: true }).click();
  await page.getByRole("combobox", { name: "Xe 2" }).selectOption({ label: "Phố Mây" });
  await expect(page.getByRole("columnheader", { name: "Gió Sớm" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Phố Mây" })).toBeVisible();
  await expect(page.getByRole("row", { name: /Giá.*23.*6/ })).toBeVisible();
});

test("gets a fit result and switches from Vietnamese VND to English USD", async ({ page, isMobile }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Tìm cỡ xe", exact: true }).click();
  await page.getByRole("spinbutton", { name: "Chiều cao (cm)" }).fill("170");
  await page.getByRole("button", { name: "Tra cỡ xe" }).click();
  await expect(page.getByRole("heading", { name: "Kết quả theo chiều cao" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Bảng chiều cao của hãng/ })).toBeVisible();
  if (isMobile) {
    await page.getByRole("button", { name: "Mở menu" }).click();
    await page.getByRole("menuitem", { name: "Xe đạp", exact: true }).click();
  } else {
    await page.getByRole("link", { name: "Xe đạp", exact: true }).click();
  }
  await expect(page.getByText(/6\.500\.000\s*₫/)).toBeVisible();
  await page.getByRole("combobox", { name: "Ngôn ngữ" }).selectOption({ label: "English · USD" });
  await expect(page.getByRole("heading", { name: "Shop bikes." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Cloud Lane" })).toBeVisible();
  await expect(page.getByText("USD pricing is unavailable.").first()).toBeVisible();
});

test("opens riding gear with the keyboard under reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const action = page.getByRole("link", { name: "Xem đồ đi xe", exact: true });
  await expect(action).toHaveAttribute("href", "/riding-gear");
  for (let tab = 0; tab < 30; tab++) {
    await page.keyboard.press("Tab");
    if (await action.evaluate((link) => link === document.activeElement)) break;
  }
  await expect(action).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Đồ đi xe", exact: true, level: 1 })).toBeVisible();
});

test("keeps the still available if the 3D model fails", async ({ page }) => {
  await page.route("**/pilot/*.glb", (route) => route.abort());
  await page.goto("/bikes/demo-road");
  const still = page.getByRole("img", { name: "Gió Sớm" });
  await expect(still).toBeVisible();
  await page.getByRole("button", { name: "Mở mô hình 3D" }).click();
  await expect(page.getByText("Không tải được mô hình 3D. Bạn vẫn có thể xem ảnh xe.")).toBeVisible();
  await expect(still).toBeVisible();
});

test("shows the admin sign-in to a logged-out visitor", async ({ page }) => {
  await page.goto("/admin/products");
  await expect(page.getByRole("heading", { name: "Đăng nhập quản trị" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Đăng nhập" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sản phẩm", exact: true })).toHaveCount(0);
  await expect(page.getByText("Gió Sớm")).toHaveCount(0);
});

test("keeps every public page within the viewport and free of browser errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  const pages = [
    ["/", "Lắp theo ý bạn."],
    ["/bikes", "Khám phá xe đạp."],
    ["/bikes/demo-road", "Gió Sớm"],
    ["/bikes/demo-city", "Phố Mây"],
    ["/bikes/demo-mountain", "Dốc Nắng"],
    ["/bikes/demo-gravel", "Đường Đá"],
    ["/bikes/demo-hybrid", "Sông Xanh"],
    ["/bikes/demo-folding", "Cánh Nhỏ"],
    ["/compare?bike=demo-road&bike=demo-city", "So sánh xe đạp."],
    ["/fit", "Tìm cỡ xe."],
    ["/riding-gear", "Đồ đi xe"],
    ["/parts-tools", "Phụ tùng & dụng cụ"],
    ["/workshop", "Xưởng"],
    ["/stores", "Cửa hàng"],
    ["/missing", "Không tìm thấy trang."],
  ];
  for (const [path, name] of pages) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name, exact: true, level: 1 })).toBeVisible();
    const fits = await page.evaluate(async () => {
      await document.fonts.ready;
      return document.documentElement.scrollWidth <= innerWidth;
    });
    expect(fits, path).toBe(true);
  }
  expect(errors).toEqual([]);
});
