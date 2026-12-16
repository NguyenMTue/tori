import { expect, test } from "@playwright/test";

for (const dark of [false, true]) {
  test(`free assessment and exact-version repair consent (${dark ? "dark" : "light"})`, async ({ page, baseURL }, testInfo) => {
    await page.emulateMedia({ colorScheme: dark ? "dark" : "light", reducedMotion: "reduce" });
    await page.addInitScript(() => { localStorage.setItem("tori-locale", "en"); });
    const slot = "2099-06-01T08:00:00+07:00";
    const booking = { id: "assessment", state: "booked", service_code: "repair-assessment", revision: 1, store_id: 1, starts_at: slot, ends_at: "2099-06-01T08:30:00+07:00" };
    const line = { kind: "labour", description: "Brake adjustment", amount_vnd: 175000, minutes: 30 };
    const quote = { version: 3, reason: "Adjusted scope after inspection", starts_at: "2099-06-01T09:00:00+07:00", minutes_remaining: 30, lines: [line], added: [line], removed: [], total_vnd: 175000, old_total_vnd: 150000, delta_vnd: 25000, previous_accepted_version: 1, decision: null, complete: true };
    const checkoutRequests: string[] = [];
    await page.route("**/*", (route) => new URL(route.request().url()).origin === baseURL ? route.fallback() : route.abort());
    await page.route("**/api/**", async (route) => {
      const path = new URL(route.request().url()).pathname;
      if (path === "/api/services") return route.fulfill({ json: { stores: [{ id: 1, name_vi: "Tori Hà Nội", name_en: "Tori Hanoi" }], services: [{ code: "repair-assessment", name_en: "Repair Assessment", name_vi: "Kiểm tra trước khi sửa", assessment: true, price_vnd: 0, minutes: 30 }] } });
      if (path === "/api/workshop/availability") return route.fulfill({ json: { starts_at: [slot], service_revision: 1 } });
      if (path === "/api/bookings/assessment-session") return route.fulfill({ status: 204 });
      if (path === "/api/bookings/assessments") {
        expect(route.request().headers()["idempotency-key"]).toBeTruthy();
        expect(route.request().postDataJSON()).toEqual({ store_id: 1, starts_at: slot, service_revision: 1 });
        return route.fulfill({ status: 201, json: booking });
      }
      if (path === "/api/bookings/assessment") return route.fulfill({ json: booking });
      if (path.endsWith("/quote")) return route.fulfill({ json: quote });
      if (path.endsWith("/consent")) {
        expect(route.request().postDataJSON()).toEqual({ version: 3, decision: "accepted" });
        return route.fulfill({ json: { ...quote, decision: "accepted", work_state: "booked" } });
      }
      if (/\/api\/(cart|orders)/.test(path)) checkoutRequests.push(path);
      return route.fulfill({ status: 404 });
    });
    await page.goto("/workshop");
    await expect(page.getByRole("heading", { name: "Workshop", exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => innerWidth));
    await page.screenshot({ path: testInfo.outputPath("workshop.png") });
    const choose = page.getByRole("button", { name: "Choose Repair Assessment" });
    await choose.focus();
    await page.keyboard.press("Enter");
    await page.getByLabel("Date", { exact: true }).fill("2099-06-01");
    await page.getByLabel("Time (Vietnam)").selectOption(slot);
    await page.getByRole("button", { name: "Confirm time" }).click();
    await expect(page).toHaveURL(/\/workshop\/bookings\/assessment$/);
    await expect(page.getByText("Pay at the store")).toBeVisible();
    await expect(page.getByText(/Price change/)).toBeVisible();
    await page.getByRole("button", { name: "Approve version 3" }).click();
    await expect(page.getByText("You approved this exact version.")).toBeVisible();
    expect(checkoutRequests).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => innerWidth));
    await page.screenshot({ path: testInfo.outputPath("consent.png") });
  });
}

test("store staff creates a new repair quote version", async ({ page, baseURL }) => {
  await page.addInitScript(() => { localStorage.setItem("tori-locale", "en"); });
  const line = { kind: "labour", description: "Adjust rear brake", amount_vnd: 150000, minutes: 15 };
  await page.route("**/*", (route) => new URL(route.request().url()).origin === baseURL ? route.fallback() : route.abort());
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/me") return route.fulfill({ json: { role: "staff", email: "staff@example.test" } });
    if (path === "/api/admin/workshop/assessments") return route.fulfill({ json: [{ id: "assessment", starts_at: "2099-06-01T08:00:00+07:00", state: "completed" }] });
    if (path.endsWith("/quote")) return route.fulfill({ status: 404, json: { detail: { code: "repair_quote_not_found" } } });
    if (path.endsWith("/quotes")) {
      expect(route.request().postDataJSON()).toEqual({ previous_version: 0, reason: "Inspection complete", starts_at: "2099-06-01T09:00:00+07:00", lines: [line] });
      return route.fulfill({ status: 201, json: { version: 1, reason: "Inspection complete", starts_at: "2099-06-01T09:00:00+07:00", minutes_remaining: 15, total_vnd: 150000, previous_accepted_version: null, lines: [line], added: [line], removed: [], complete: true, decision: null } });
    }
    return route.fulfill({ status: 404 });
  });
  await page.goto("/admin/workshop/assessments");
  await page.getByRole("button", { name: /Completed/ }).click();
  await page.getByLabel("Reason for scope or changes").fill("Inspection complete");
  await page.getByLabel("Proposed repair start (Vietnam)").fill("2099-06-01T09:00");
  await page.getByRole("button", { name: "Add labour" }).click();
  await page.getByLabel("Description").fill(line.description);
  await page.getByLabel("Line total (VND)").fill("150000");
  await page.getByRole("button", { name: "Send new version" }).click();
  await expect(page.getByText("Awaiting a decision for this version.")).toBeVisible();
  await expect(page.getByText(/Adjust rear brake/)).toBeVisible();
});
