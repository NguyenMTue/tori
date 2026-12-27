import { expect, test } from "@playwright/test";
// @ts-expect-error The project has no Node types.
import { readFileSync } from "node:fs";

test("a sample ride shows its facts, its map and a GPX file of the same length", async ({ page }, info) => {
  const scripts: string[] = [];
  page.on("request", (request) => scripts.push(request.url()));
  await page.goto("/stores");
  await page.getByRole("link", { name: "Cung đường đạp thử" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Cung đường đạp thử" })).toBeVisible();
  await expect(page).toHaveTitle("Cung đường đạp thử | Tori");
  const card = page.getByRole("article", { name: "Qua cầu Ba Son sang Thủ Thiêm" });
  const said = Number((await card.getByText(/^[\d,]+ km$/).innerText()).replace(" km", "").replace(",", "."));

  const [download] = await Promise.all([page.waitForEvent("download"), card.getByRole("link", { name: "Tải tệp GPX" }).click()]);
  expect(download.suggestedFilename()).toBe("tori-thu-thiem.gpx");
  const file = readFileSync((await download.path())!, "utf8") as string;
  const track = await page.evaluate((text) => {
    const xml = new DOMParser().parseFromString(text, "application/xml");
    const root = xml.documentElement;
    return {
      broken: xml.getElementsByTagName("parsererror").length, version: root.getAttribute("version"), creator: root.getAttribute("creator"), space: root.namespaceURI,
      name: xml.querySelector("metadata > name")?.textContent,
      points: [...xml.querySelectorAll("trk > trkseg > trkpt")].map((point) => [Number(point.getAttribute("lat")), Number(point.getAttribute("lon"))]),
    };
  }, file);
  expect(track).toMatchObject({ broken: 0, version: "1.1", creator: "Tori", space: "http://www.topografix.com/GPX/1/1", name: "Qua cầu Ba Son sang Thủ Thiêm" });
  const metres = track.points.slice(1).reduce((sum, [lat, lng], index) => {
    const [before, west] = track.points[index];
    return sum + Math.hypot((lng - west) * Math.cos(before * Math.PI / 180), lat - before) * 111_195;
  }, 0);
  expect(Math.abs(metres / 1000 - said)).toBeLessThanOrEqual(.05);

  // The map's code and tiles wait until a map is asked for.
  expect(scripts.filter((url) => /\/trip-map-|\.pmtiles/.test(url))).toEqual([]);
  await card.getByRole("button", { name: "Xem bản đồ" }).click();
  await expect(card.locator(".trip-map[data-ready]")).toBeVisible({ timeout: 20_000 });
  await expect(card.getByLabel(/Bản đồ cung đường/).first()).toBeAttached();
  await page.waitForTimeout(1500);
  await card.screenshot({ path: info.outputPath("card.png") });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath("page.png"), fullPage: true });

  await card.getByRole("link", { name: "Đặt lịch thử xe tại đây" }).click();
  await expect(page).toHaveURL(/\/test-ride\?store=hcmc$/);
});

test("without the map the facts and the download stay", async ({ page }) => {
  await page.route(/\.pmtiles$/, (route) => route.abort());
  await page.goto("/routes");
  const card = page.getByRole("article").first();
  await card.getByRole("button", { name: "Xem bản đồ" }).click();
  await expect(card.getByRole("alert")).toBeVisible({ timeout: 20_000 });
  await expect(card.getByText(/^[\d,]+ km$/)).toBeVisible();
  await expect(card.getByText("Tải tệp GPX")).toBeVisible();
});
