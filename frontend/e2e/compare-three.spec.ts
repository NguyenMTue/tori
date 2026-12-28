import { expect, test } from "@playwright/test";

const pair = "/compare?bike=trek-fx-2-gen-4&bike=giant-escape-disc-2";
const three = /\/(?:models\/|draco\/|(?:assets|src)\/(?:model-scene|three(?:[.-])|GLTFLoader))/;

test("3D is opt-in and both bikes use the selected keyboard angle", async ({ page }) => {
  test.setTimeout(90_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const requests: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (three.test(path)) requests.push(path);
  });
  await page.goto(pair);
  const section = page.getByRole("region", { name: "Hai xe, cùng góc nhìn" });
  const toggle = section.getByRole("button", { name: "Góc nhìn 3D" });
  await expect(toggle).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(requests).toEqual([]);
  await expect(section.getByRole("img")).toHaveCount(2);
  await expect(section.getByRole("link")).toHaveCount(2);
  await toggle.focus();
  await page.keyboard.press("Enter");
  const quarter = section.getByRole("button", { name: "Góc chéo" });
  await expect(quarter).toBeVisible({ timeout: 50_000 });
  const scenes = section.locator("[data-triangles]");
  await expect(scenes).toHaveCount(2);
  for (const scene of await scenes.all()) {
    const triangles = Number(await scene.getAttribute("data-triangles"));
    expect(triangles).toBeGreaterThan(1000);
    expect(triangles).toBeLessThanOrEqual(60_000);
  }
  await expect.poll(() => requests.filter((path) => path.endsWith(".glb")).length).toBe(2);
  await quarter.focus();
  await page.keyboard.press("Space");
  await expect(quarter).toHaveAttribute("aria-pressed", "true");
  await expect(section.locator('[data-orbit="45deg 75deg auto"]')).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(toggle).toBeFocused();
  await expect(section.getByRole("img")).toHaveCount(2);
  await expect(scenes).toHaveCount(0);
  await expect(page.getByRole("table", { name: "So sánh xe đạp." })).toBeVisible();
});

test("an unavailable model falls back to both photos and keeps the table", async ({ page }) => {
  await page.route("**/models/trek-fx-2-gen-4.glb", (route) => route.abort());
  await page.goto(pair);
  const section = page.getByRole("region", { name: "Hai xe, cùng góc nhìn" });
  await section.getByRole("button", { name: "Góc nhìn 3D" }).click();
  await expect(section.getByRole("status")).toContainText("Không tải được 3D");
  await expect(section.getByRole("img")).toHaveCount(2);
  await expect(page.getByRole("table", { name: "So sánh xe đạp." })).toBeVisible();
  await page.goto(`${pair}&bike=giant-defy-advanced-2`);
  await expect(page.getByRole("table", { name: "So sánh xe đạp." })).toBeVisible();
  await expect(section).toHaveCount(0);
});
