import { expect, test } from "@playwright/test";
import { chatServer, done } from "./chat-stream";

test("shop tools stay lazy and use only the approved actions", async ({ page, isMobile }) => {
  const { hear } = await chatServer(page);
  let capabilityChecks = 0;
  await page.route("**/api/chat/capabilities", (route) => {
    capabilityChecks++;
    return route.fulfill({ json: { shop_tools: true } });
  });
  await page.goto("/bikes/giant-escape-disc-2");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  expect(capabilityChecks).toBe(0);
  await page.getByRole("button", { name: "Trò chuyện với Tori" }).click();
  const panel = page.getByRole("dialog");
  await expect(panel.getByText("Tìm chiếc xe hợp với bạn.")).toBeVisible();
  const question = panel.getByRole("textbox", { name: "Câu hỏi cho AI" });
  await question.fill("Lọc xe còn hàng giúp mình.");
  await question.press("Enter");
  const id = "c90633ea-9191-4724-b03b-0dd8d4dcb7fb:0:";
  await hear("action", { id: id + "0", name: "open_bike", args: { bike: "https://other.test" } });
  await hear("action", { id: id + "1", name: "open_bike", args: { bike: "not-in-the-catalogue" } });
  await hear("action", { id: id + "2", name: "pay", args: {} });
  await hear("action", { id: id + "3", name: "filter_bikes", args: { in_stock: true } });
  await hear("action", { id: id + "3", name: "filter_bikes", args: { max_price_vnd: 20_000_000 } });
  await hear("text", "Mình đã lọc xe còn hàng.");
  await hear("done", done);
  await expect(page).toHaveURL(/\/bikes\?in_stock=true$/);
  await expect(panel.getByRole("list", { name: "Thao tác trong cửa hàng" }).getByRole("listitem")).toHaveCount(1);
  if (isMobile) await expect(panel).toHaveAttribute("data-shop-peek", "true");
  await panel.getByRole("button", { name: "Hoàn tác" }).click();
  await expect(page).toHaveURL(/\/bikes\/giant-escape-disc-2$/);
  await expect(panel.getByText("Đã hoàn tác", { exact: true })).toBeVisible();
});

test("the legacy dock stays available when the shop tools are off", async ({ page }) => {
  await page.route("**/api/chat/capabilities", (route) => route.fulfill({ json: { shop_tools: false } }));
  await page.goto("/bikes");
  await page.getByRole("button", { name: "Trò chuyện với Tori" }).press("Enter");
  const panel = page.getByRole("dialog");
  await expect(panel.getByRole("textbox", { name: "Câu hỏi cho AI" })).toBeFocused();
  await expect(panel.getByRole("button", { name: "Thêm ảnh xe" })).toHaveCount(0);
});
