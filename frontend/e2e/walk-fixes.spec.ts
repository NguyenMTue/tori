import { expect, test } from "@playwright/test";

const english = () => localStorage.setItem("tori-locale", "en");

test("the size finder opens at the bike's own chart and keeps the chosen colour", async ({ page }) => {
  await page.goto("/bikes/giant-defy-advanced-2");
  const colours = page.locator(".finishes input");
  await expect(colours.nth(1)).toBeAttached();
  const other = page.locator(".finishes input:not(:checked)").first();
  const colour = await other.getAttribute("value");
  await page.locator(".finishes label").filter({ has: page.locator(`input[value="${colour}"]`) }).click();
  const chosen = page.locator(`.finishes input[value="${colour}"]`);
  await expect(chosen).toBeChecked();
  const size = await page.locator(".rim-sizes input:checked").getAttribute("value");
  await page.getByRole("link", { name: "Tìm cỡ", exact: true }).click();
  await expect(page.getByLabel("Mẫu tham khảo")).toHaveValue("road");
  await page.goBack();
  await expect(chosen).toBeChecked();
  await expect(page.locator(".rim-sizes input:checked")).toHaveValue(size!);

  await page.goto("/bikes/giant-talon-1");
  await page.getByRole("link", { name: "Tìm cỡ", exact: true }).click();
  await expect(page.getByLabel("Mẫu tham khảo")).toHaveValue("mountain");
  await page.goto("/bikes/trek-fx-2-gen-4");
  await expect(page.locator(".size-hint")).toBeVisible();
  await expect(page.getByRole("link", { name: "Tìm cỡ", exact: true })).toHaveCount(0);
});
