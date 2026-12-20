import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page, baseURL }) => {
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    return url.origin === baseURL ? route.fallback() : route.abort();
  });
});

test("labels converted cart prices as estimates before checkout", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("tori-locale", "en"));
  await page.route("**/api/cart", (route) => route.fulfill({ json: {
    checkout_id: "fixture", revision: 2, services: [], usd_rate: { source: "Fixture", effective_on: "2026-12-20" },
    lines: [{ sku: "item", quantity: 1, name_en: "Helmet", unit_vnd: 250000, unit_usd_minor: 1000, options: {}, stock: [{ store_id: 1, available: 1 }] }],
  } }));
  await page.goto("/cart");
  await expect(page.getByText(/USD prices are estimates.*Fixture.*2026-12-20/)).toBeVisible();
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
  const filtersTrigger = page.getByRole("button", { name: /^Bộ lọc/ });
  const filtersSheet = page.getByRole("dialog", { name: "Bộ lọc" });
  if (isMobile) {
    await filtersTrigger.click();
    await expect(filtersSheet).toBeVisible();
  }
  const filters = isMobile ? filtersSheet : page;
  await filters.getByRole("button", { name: "Đường trường", exact: true }).click();
  await filters.getByRole("checkbox", { name: "Còn hàng" }).check();
  if (isMobile) {
    await filters.getByRole("button", { name: "Xem xe" }).click();
    await expect(filtersSheet).toBeHidden();
    await expect(filtersTrigger).toHaveAccessibleName("Bộ lọc (2)");
    await expect(filtersTrigger).toBeFocused();
  }
  await expect(page.getByRole("heading", { name: "Gió Sớm" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Phố Mây" })).toHaveCount(0);
  await page.getByRole("link", { name: /Gió Sớm/ }).click();
  await expect(page.getByRole("heading", { name: "Gió Sớm", level: 1 })).toBeVisible();
  await page.goBack();
  await page.getByRole("link", { name: "So sánh", exact: true }).click();
  const secondBike = page.getByRole("combobox", { name: "Xe 2" });
  await expect(secondBike.getByRole("option", { name: "Gió Sớm" })).toBeDisabled();
  await secondBike.focus();
  await expect(secondBike).toBeFocused();
  await secondBike.selectOption({ label: "Phố Mây" });
  await expect(page).toHaveURL(/bike=demo-road&bike=demo-city/);
  await expect(page.getByRole("columnheader", { name: "Gió Sớm" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Phố Mây" })).toBeVisible();
  await expect(page.getByRole("row", { name: /Giá.*23.*6/ })).toBeVisible();
});

test("gets a fit result and switches from Vietnamese VND to English USD", async ({ page, isMobile }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Tìm cỡ xe", exact: true }).click();
  const model = page.getByRole("combobox", { name: "Mẫu tham khảo" });
  await model.focus();
  await page.keyboard.press("ArrowDown");
  await expect(model).toHaveValue("city");
  const height = page.getByRole("spinbutton", { name: "Chiều cao (cm)" });
  await page.keyboard.press("Tab");
  await expect(height).toBeFocused();
  await height.fill("170");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Tra cỡ xe" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Kết quả theo chiều cao" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Bảng chiều cao của hãng.*Escape/ })).toBeVisible();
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

test("returns from a reviewed single-poster 3D model to its still by keyboard", async ({ page }) => {
  await page.route("**/api/bikes/demo-road?*", async (route) => {
    const response = await route.fetch();
    const bike = await response.json();
    const media = {
      id: 1, version: "v1", glb_path: "/pilot/road.glb",
      poster_path: "/pilot/road-poster.webp", angle_paths: [], reference_size: null,
    };
    await route.fulfill({ response, json: {
      ...bike, demo: false, media,
      variants: bike.variants.map((variant: object) => ({ ...variant, media })),
    } });
  });
  let releaseModel: () => void = () => {};
  const modelReady = new Promise<void>((resolve) => { releaseModel = resolve; });
  await page.route("**/pilot/road.glb", async (route) => {
    await modelReady;
    await route.continue();
  });
  await page.goto("/bikes/demo-road");
  const still = page.getByRole("img", { name: "Gió Sớm", exact: true });
  const open = page.getByRole("button", { name: "Mở mô hình 3D" });
  const back = page.getByRole("button", { name: "Quay lại ảnh xe" });
  await expect(still).toBeVisible();
  await expect(page.getByRole("button", { name: "Góc chính" })).toHaveCount(0);
  await open.focus();
  await page.keyboard.press("Enter");
  try {
    await expect(page.getByText("Đang tải mô hình…")).toBeVisible();
    await expect(back).toBeFocused();
  } finally {
    releaseModel();
  }
  await expect(page.getByRole("button", { name: "Xoay 45°" })).toBeVisible({ timeout: 12_000 });
  await expect(back).toBeFocused();
  await page.keyboard.press("Space");
  await expect(open).toBeFocused();
  await expect(page.locator("model-viewer")).toHaveCount(0);
  await expect(still).toBeVisible();
});

test("shows the admin sign-in to a logged-out visitor", async ({ page }) => {
  await page.goto("/admin/products");
  await expect(page.getByRole("heading", { name: "Đăng nhập quản trị" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Đăng nhập" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sản phẩm", exact: true })).toHaveCount(0);
  await expect(page.getByText("Gió Sớm")).toHaveCount(0);
});

const publicPageGroups = {
  "home and catalogue": [
    ["/", "Lắp theo ý bạn."],
    ["/bikes", "Khám phá xe đạp."],
    ["/missing", "Không tìm thấy trang."],
  ],
  "road, city and mountain bikes": [
    ["/bikes/demo-road", "Gió Sớm"],
    ["/bikes/demo-city", "Phố Mây"],
    ["/bikes/demo-mountain", "Dốc Nắng"],
  ],
  "gravel, hybrid and folding bikes": [
    ["/bikes/demo-gravel", "Đường Đá"],
    ["/bikes/demo-hybrid", "Sông Xanh"],
    ["/bikes/demo-folding", "Cánh Nhỏ"],
  ],
  "comparison, fit and riding gear": [
    ["/compare?bike=demo-road&bike=demo-city", "So sánh xe đạp."],
    ["/fit", "Tìm cỡ xe."],
    ["/riding-gear", "Đồ đi xe"],
  ],
  "parts, workshop and stores": [
    ["/parts-tools", "Phụ tùng & dụng cụ"],
    ["/workshop", "Xưởng xe"],
    ["/stores", "Cửa hàng"],
  ],
};

for (const [group, pages] of Object.entries(publicPageGroups)) {
  test(`keeps public pages within the viewport and free of browser errors in ${group}`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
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
}

for (const theme of ["light", "dark"] as const) {
  test(`keeps the bike list and detail keyboard-accessible in ${theme}`, async ({ page, viewport, isMobile }) => {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    const screenshotDir = process.env.TORI_PAIR_SCREENSHOTS;
    async function checkLayout(name: string) {
      expect(await page.evaluate(async () => {
        await document.fonts.ready;
        return document.documentElement.scrollWidth <= innerWidth;
      })).toBe(true);
      if (screenshotDir) {
        await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
        await page.screenshot({ path: `${screenshotDir}/${name}-${viewport?.width}-${theme}.png`, animations: "disabled" });
      }
    }

    await page.goto("/bikes");
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await expect(page.getByRole("heading", { name: "Phố Mây" })).toBeVisible();
    await checkLayout("list");
    const filtersTrigger = page.getByRole("button", { name: /^Bộ lọc/ });
    if (isMobile) {
      await filtersTrigger.focus();
      await page.keyboard.press("Enter");
      await expect(page.getByRole("dialog", { name: "Bộ lọc" })).toBeVisible();
    }
    const road = page.getByRole("button", { name: "Đường trường", exact: true });
    await road.focus();
    await page.keyboard.press("Space");
    await expect(road).toHaveAttribute("aria-pressed", "true");
    const all = page.getByRole("button", { name: "Tất cả", exact: true });
    await all.focus();
    await page.keyboard.press("Space");
    await expect(all).toHaveAttribute("aria-pressed", "true");
    if (isMobile) {
      await page.keyboard.press("Escape");
      await expect(filtersTrigger).toBeFocused();
    }
    await expect(page.getByRole("heading", { name: "Phố Mây" })).toBeVisible();

    const bike = page.getByRole("link", { name: /Gió Sớm/ });
    await bike.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Gió Sớm", level: 1 })).toBeVisible();
    await expect(page.getByRole("img", { name: "Gió Sớm" })).toBeVisible();
    await checkLayout("detail");
    const mainView = page.getByRole("button", { name: "Góc chính" });
    const sideView = page.getByRole("button", { name: "Góc ngang" });
    await mainView.focus();
    await page.keyboard.press("ArrowRight");
    await expect(sideView).toBeFocused();
    await page.keyboard.press("Space");
    await expect(sideView).toHaveAttribute("aria-pressed", "true");
    await mainView.focus();
    await page.keyboard.press("Space");
    await expect(mainView).toHaveAttribute("aria-pressed", "true");
    const buy = page.getByRole("button", { name: "Thêm vào giỏ", exact: true });
    await buy.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText("Đã thêm vào giỏ hàng.")).toBeVisible();
    await expect(page.getByRole("img", { name: "Gió Sớm" })).toBeVisible();
  });
}
