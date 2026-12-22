import { expect, test } from "@playwright/test";

for (const locale of ["vi", "en"] as const) {
  for (const theme of ["light", "dark"] as const) {
    test(`shopping assistant ${locale} ${theme}`, async ({ page }, info) => {
      const vi = locale === "vi";
      await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
      await page.addInitScript((lang) => localStorage.setItem("tori-locale", lang), locale);
      await page.goto("/bikes");
      await page.getByRole("button", { name: vi ? "Trò chuyện với Tori" : "Chat with Tori" }).press("Enter");
      await page.getByLabel(vi ? /Ngân sách/ : /Maximum budget/).fill("14790000");
      await page.getByRole("button", { name: vi ? "Tìm xe" : "Find a bike", exact: true }).press("Enter");
      await page.locator("article").filter({ hasText: "TORI-GIANT-ESCAPE-DISC-2-3" }).getByRole("button", { name: vi ? "Xem lại trước khi thêm" : "Review before adding" }).press("Enter");
      const confirm = page.getByRole("button", { name: vi ? "Xác nhận thêm vào giỏ" : "Confirm add to cart" });
      await expect(confirm).toBeVisible();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const cart = async () => page.evaluate(async () => (await (await fetch("/api/cart")).json()).lines);
      expect(await cart()).toEqual([]);
      await page.locator(".cart-trigger").press("Enter");
      await expect(page.getByText(vi ? "Giỏ hàng đang trống." : "Your cart is empty.")).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(page.locator(".cart-trigger")).toHaveAccessibleName(vi ? "Giỏ hàng (0)" : "Cart (0)");
      await page.screenshot({ path: info.outputPath("review.png"), fullPage: true });
      await confirm.press("Enter");
      await expect(page.getByRole("status")).toHaveText(vi ? "Đã thêm vào giỏ" : "Added to cart");
      expect(await cart()).toMatchObject([{ sku: "TORI-GIANT-ESCAPE-DISC-2-3", quantity: 1 }]);
      await expect(page.locator(".cart-trigger")).toHaveAccessibleName(vi ? "Giỏ hàng (1)" : "Cart (1)");
      const order = "9b046c47-d238-456c-b8bc-bb92fbadd425";
      await page.route("**/api/chat", (route) => route.fulfill({ json: { status: "kept", eta: "2027-01-11" } }));
      await page.locator(".assistant summary").press("Enter");
      await page.locator('[name="order"]').fill(order);
      await page.locator('[name="order"]').press("Enter");
      await expect(page.locator("details [role=status]")).toContainText("2027");
      const consent = page.getByRole("checkbox");
      await expect(consent).not.toBeChecked();
      await consent.press("Space");
      await page.route("**/api/support/threads", (route) => route.fulfill({ json: { role: "customer", order_id: null, threads: [], open: true, next_open: null } }));
      await page.locator('a[href="/support"]').click();
      await expect(page).toHaveURL(/\/support$/);
      const handoff = await page.evaluate(() => history.state.usr);
      expect(handoff.shoppingChat).toHaveLength(3);
      expect(JSON.stringify(handoff)).toContain("TORI-GIANT-ESCAPE-DISC-2-3");
      expect(JSON.stringify(handoff)).toContain("TORI-GIANT-ESCAPE-DISC-2-4");
      expect(JSON.stringify(handoff)).not.toMatch(/9b046c47|2027|kept/);
      await expect(page.getByRole("textbox", { name: vi ? "Tin nhắn" : "Message" })).toHaveValue(handoff.shoppingChat.join("\n"));
    });
  }
}

for (const locale of ["vi", "en"] as const) {
  test(`Tori AI streams, stops, and presents server cards in ${locale}`, async ({ page }) => {
    const vi = locale === "vi";
    await page.emulateMedia({ colorScheme: vi ? "dark" : "light", reducedMotion: "reduce" });
    await page.addInitScript((language) => {
      localStorage.setItem("tori-locale", language);
      const original = window.fetch.bind(window);
      let count = 0;
      window.fetch = (resource, init) => {
        if (resource !== "/api/chat/stream") return original(resource, init);
        count += 1;
        const event = (name: string, data: unknown) => new TextEncoder().encode(`event: ${name}\r\ndata: ${JSON.stringify(data)}\r\n\r\n`);
        const stream = new ReadableStream({ start(controller) {
          const sentence = language === "vi" ? "Đây là gợi ý đã kiểm tra." : "Here is a checked suggestion.";
          const bytes = event("text", sentence);
          const middle = Math.floor(bytes.length / 2);
          controller.enqueue(bytes.slice(0, middle));
          controller.enqueue(bytes.slice(middle));
          if (count === 1) {
            init?.signal?.addEventListener("abort", () => {
              document.documentElement.dataset.aiAborted = "true";
              controller.error(new DOMException("Stopped", "AbortError"));
            }, { once: true });
            return;
          }
          const product = { slug: "camelbak-podium-620", name: "CamelBak Podium", kind: "accessory", category: "bottle", poster_path: null, from_price_vnd: 249000, available: 3 };
          controller.enqueue(event("cards", { items: [product], comparison: false }));
          controller.enqueue(event("proposal", { id: "fake-proposal", sku: "PODIUM-620", options: { finish: "black" }, unit_vnd: 249000, quantity: 1, previous_quantity: 0, expires_at: "2027-01-01T10:30:00Z" }));
          controller.enqueue(event("notice", { code: "handover" }));
          controller.enqueue(event("done", { mode: "handover", product_ids: [product.slug] }));
          controller.close();
        }});
        return Promise.resolve(new Response(stream, { headers: { "content-type": "text/event-stream" } }));
      };
    }, locale);
    let confirmations = 0;
    await page.route("**/api/chat/proposals/fake-proposal/confirm", (route) => {
      expect(route.request().postDataJSON()).toEqual({ confirmed: true });
      confirmations += 1;
      return route.fulfill({ json: { revision: 2 } });
    });
    await page.goto("/gear/camelbak-podium-620");
    await page.getByRole("link", { name: vi ? "Hỏi AI Tori về sản phẩm này" : "Ask Tori AI about this product" }).press("Enter");
    const panel = page.getByRole("region", { name: vi ? "Trò chuyện với AI Tori" : "Chat with Tori AI" });
    await expect(panel.getByRole("button", { name: /Podium/i }).first()).toBeVisible();
    const input = panel.getByRole("textbox", { name: vi ? "Câu hỏi cho AI" : "Question for AI" });
    await input.fill(vi ? "Hỏi về bình nước" : "Ask about a bottle");
    await input.press("Enter");
    await expect(panel.getByText(vi ? "Đây là gợi ý đã kiểm tra." : "Here is a checked suggestion.", { exact: true })).toBeVisible();
    await panel.getByRole("button", { name: vi ? "Dừng trả lời" : "Stop answer" }).press("Enter");
    await expect(page.locator("html")).toHaveAttribute("data-ai-aborted", "true");
    await expect(panel.locator("[aria-live=polite]")).toContainText(vi ? "Đã dừng" : "Answer stopped");
    await expect(input).toBeFocused();
    await input.fill(vi ? "Thêm bình vào giỏ" : "Propose adding the bottle");
    await input.press("Enter");
    await expect(panel.getByRole("link", { name: "CamelBak Podium" })).toHaveAttribute("href", "/gear/camelbak-podium-620");
    await expect(panel.locator("[aria-live=polite]")).toContainText(vi ? "AI đã trả lời" : "AI replied");
    const confirm = panel.getByRole("button", { name: vi ? "Xác nhận thêm vào giỏ" : "Confirm add to cart" });
    await expect(confirm).toBeEnabled();
    expect(confirmations).toBe(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await confirm.press("Enter");
    await expect(panel.getByRole("status")).toHaveText(vi ? "Đã thêm vào giỏ." : "Added to cart.");
    expect(confirmations).toBe(1);
    const summary = panel.getByRole("checkbox");
    await expect(summary).not.toBeChecked();
    await summary.press("Space");
    await panel.getByRole("link", { name: vi ? /Trò chuyện với nhân viên/ : /Talk to staff/ }).press("Enter");
    const handoff = await page.evaluate(() => history.state.usr.shoppingChat);
    expect(handoff).toHaveLength(2);
    expect(handoff.join(" ")).toContain("CamelBak Podium");
    expect(handoff.join(" ")).not.toMatch(/vào giỏ|Propose adding/);
  });
}

test("no-model chat falls back to the current bike filter", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("tori-locale", "en"));
  await page.goto("/assistant");
  await page.getByLabel(/Maximum budget/).fill("14790000");
  const question = page.getByRole("textbox", { name: "Question for AI" });
  await question.fill("Show me a bike");
  await question.press("Enter");
  const panel = page.getByRole("region", { name: "Chat with Tori AI" });
  await expect(panel.locator("[aria-live=polite]")).toContainText("Try the bike filter or ask staff");
  await expect(panel.getByRole("link", { name: /Giant Escape Disc 2/ })).toBeVisible();
  await expect(panel.getByRole("link", { name: /Talk to staff/ })).toHaveAttribute("href", "/support");
});
