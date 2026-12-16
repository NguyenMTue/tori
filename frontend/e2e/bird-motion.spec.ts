import { expect, test } from "@playwright/test";
import { idlePath, poses } from "../src/bird-art";
import { birdPoints } from "../src/bird-points";

test("matches all bird morph points to the SVG outlines", async ({ page }) => {
  expect(poses[0][1]).toBe(idlePath);
  const sampled = await page.evaluate((outlines) => {
    const probe = document.createElementNS("http://www.w3.org/2000/svg", "path");
    return outlines.map((outline) => {
      probe.setAttribute("d", outline);
      const length = probe.getTotalLength();
      const points = Array.from({ length: 256 }, (_, index) => probe.getPointAtLength(length * index / 256));
      let top = 0;
      let area = 0;
      for (const [index, point] of points.entries()) {
        if (point.y < points[top].y - .4 ||
            (Math.abs(point.y - points[top].y) < .4 && Math.abs(point.x - 49) < Math.abs(points[top].x - 49))) top = index;
        const next = points[(index + 1) % points.length];
        area += point.x * next.y - next.x * point.y;
      }
      const step = area > 0 ? 4 : -4;
      return Array.from({ length: 64 }, (_, index) => {
        const point = points[(top + index * step + points.length) % points.length];
        return [Number(point.x.toFixed(1)), Number(point.y.toFixed(1))];
      });
    });
  }, poses.map((pose) => pose[1]));
  expect(birdPoints).toEqual(sampled);
});
