import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { gpx, kilometres, rides, rideRoad } from "./rides.ts";
import { distance } from "./trip-road.ts";

const routes = JSON.parse(readFileSync(new URL("../../backend/data/delivery-routes.json", import.meta.url), "utf8"));
const store = routes.hcmc.store;

test("every ride is a loop at the store, inside the map, without jumps", () => {
  expect(rides.length).toBeGreaterThanOrEqual(3);
  for (const ride of rides) {
    const { line, bounds } = rideRoad(ride);
    expect(bounds).toEqual(routes.hcmc.bounds);
    expect(line[0]).toEqual(line[line.length - 1]);
    expect(distance(line[0], store)).toBeLessThan(60);
    for (const [lng, lat] of line) expect(lng > bounds[0] && lng < bounds[2] && lat > bounds[1] && lat < bounds[3]).toBe(true);
    // The longest straight piece in the tiles is a bridge.
    for (let at = 1; at < line.length; at++) expect(distance(line[at - 1], line[at])).toBeLessThan(1100);
    expect(kilometres(ride)).toBeGreaterThan(3);
    expect(kilometres(ride)).toBeLessThan(30);
  }
});

test("the GPX track has the points of the map and safe names", () => {
  const [ride] = rides;
  const file = gpx({ ...ride, name: { vi: `Sông & "cầu" <1>`, en: "x" } }, "vi");
  expect(file).toContain(`<name>Sông &amp; &quot;cầu&quot; &lt;1&gt;</name>`);
  const points = [...file.matchAll(/<trkpt lat="([\d.]+)" lon="([\d.]+)"\/>/g)].map(([, lat, lng]) => [Number(lng), Number(lat)]);
  expect(points).toEqual(rideRoad(ride).line);
});
